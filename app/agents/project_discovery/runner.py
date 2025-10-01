"""
Project Discovery Runner - Two-Agent Orchestration

Orchestrates the discovery and extraction agents for live fingerprint discovery.
Handles the complete flow: conversation → extraction → fingerprint update → project linking.
"""

from app.agents.project_discovery.discovery_agent import run_discovery_conversation
from app.agents.project_discovery.extraction_agent import extract_fingerprint_fields, filter_high_quality_updates
from app.agents.project_discovery.suggestion_manager import DiscoverySuggestionManager
from app.agents.chat_engine.chat_utilities.memory_manager import MemoryManager
from app.convex_toolkit.api.project_fingerprint import (
    get_fingerprint_by_project,
    create_fingerprint,
    update_discovery_progress,
    fingerprint_exists
)
from app.convex_toolkit.api.projects import link_fingerprint_to_project
from app.models.project_discovery_models import (
    ProjectDiscoveryRequest,
    ProjectDiscoveryResponse, 
    DiscoveryAgentContext,
    ExtractionAgentContext,
    ProjectFingerprint
)
from typing import Dict, Any, List, Optional
from agno.utils.log import logger
import uuid


async def run_project_discovery(
    request: ProjectDiscoveryRequest,
    project_id: str,
    *,
    suggest_only: bool = False
) -> ProjectDiscoveryResponse:
    """
    Main runner for project discovery with live fingerprint updates.
    
    Flow:
    1. Get/create project fingerprint
    2. Run discovery conversation with context
    3. Extract field updates from conversation
    4. Update fingerprint with new insights
    5. Link fingerprint to project (if not already linked)
    6. Return response with suggestions
    
    Args:
        request: The discovery request from frontend
        project_id: The project ID (real Convex project)
        
    Returns:
        Complete discovery response
    """
    try:
        logger.info(f"[run_project_discovery] Starting discovery for user {request.user_id}, project {project_id}")
        
        # Ensure session ID exists
        session_id = request.session_id or str(uuid.uuid4())
        
        # Step 1: Get or create project fingerprint
        fingerprint_data = await _ensure_project_fingerprint(
            project_id=project_id,
            user_id=request.user_id,
            project_name=request.project_name,
            project_description=request.project_description
        )
        
        # Step 2: Prepare discovery context
        discovery_context = DiscoveryAgentContext(
            user_id=request.user_id,
            session_id=session_id,
            project_name=request.project_name,
            project_description=request.project_description,
            current_fingerprint=fingerprint_data,
            is_first_message=request.is_first_message or False,
            conversation_history=_extract_conversation_history(request)
        )
        
        # Step 3: Run discovery conversation
        ai_response = await run_discovery_conversation(
            user_id=request.user_id,
            session_id=session_id,
            user_message=request.query,
            context=discovery_context
        )
        
        # Step 4: Extract fingerprint fields from the conversation
        conversation_history = discovery_context.conversation_history.copy()
        conversation_history.extend([
            {"role": "user", "content": request.query},
            {"role": "assistant", "content": ai_response}
        ])
        
        extraction_context = ExtractionAgentContext(
            user_id=request.user_id,
            project_id=project_id,
            project_name=request.project_name,
            current_fingerprint=fingerprint_data,
            conversation_history=conversation_history,
            latest_exchange={
                "user": request.query,
                "assistant": ai_response
            }
        )
        
        field_updates = await extract_fingerprint_fields(
            user_id=request.user_id,
            context=extraction_context
        )
        
        # Step 5: Filter high-quality updates
        high_quality_updates = filter_high_quality_updates(field_updates)

        # Suggest-only branch: skip any Convex mutations/links and return suggestions
        # This branch exists to support a read-only preview of extracted updates,
        # allowing the frontend to show suggested changes without persisting them.
        if suggest_only:
            logger.info("[run_project_discovery] Suggest-only mode: executing extraction and skipping Convex updates")
            suggestions = await _generate_follow_up_suggestions(
                fingerprint_data, 
                field_updates, 
                request.user_id, 
                session_id, 
                conversation_history
            )

            response = ProjectDiscoveryResponse(
                response=ai_response,
                status="success",
                session_id=session_id,
                user_message=request.query,
                suggestions=suggestions,
                metadata={
                    "suggest_only": True,
                    "project_id": project_id,
                    "total_extractions": len(field_updates),
                    "field_updates_suggested": len(high_quality_updates),
                    # Return the suggested updates so the route can package them
                    "field_updates": [
                        {
                            "field": fu.field,
                            "value": fu.value,
                            "confidence": fu.confidence,
                            "reasoning": fu.reasoning,
                        }
                        for fu in high_quality_updates
                    ],
                }
            )

            logger.info("[run_project_discovery] Suggest-only mode completed (no Convex writes)")
            return response

        # Normal mode: apply updates and link fingerprint as before
        fingerprint_id = None
        if high_quality_updates:
            fingerprint_id = await _apply_fingerprint_updates(
                project_id=project_id,
                field_updates=high_quality_updates,
                conversation_message_id=session_id
            )
            logger.info(f"[run_project_discovery] Applied {len(high_quality_updates)} fingerprint updates")
        
        # Link fingerprint to project (if updates were made and not already linked)
        if fingerprint_id and high_quality_updates:
            await _ensure_fingerprint_linked_to_project(
                project_id=project_id,
                user_id=request.user_id,
                fingerprint_id=fingerprint_id
            )
        
        # Generate follow-up suggestions
        suggestions = await _generate_follow_up_suggestions(
            fingerprint_data, 
            field_updates, 
            request.user_id, 
            session_id, 
            conversation_history
        )
        
        # Return complete response
        response = ProjectDiscoveryResponse(
            response=ai_response,
            status="success",
            session_id=session_id,
            user_message=request.query,
            suggestions=suggestions,
            metadata={
                "field_updates_applied": len(high_quality_updates),
                "total_extractions": len(field_updates),
                "project_id": project_id,
                "fingerprint_linked": fingerprint_id is not None
            }
        )
        
        logger.info(f"[run_project_discovery] Discovery completed successfully")
        return response
        
    except Exception as e:
        logger.error(f"[run_project_discovery] Discovery failed: {str(e)}")
        
        # Return error response that matches frontend expectations
        return ProjectDiscoveryResponse(
            response="I encountered an issue while exploring your project. Let me help you in a different way - could you tell me more about what you're working on?",
            status="error",
            session_id=request.session_id or str(uuid.uuid4()),
            user_message=request.query,
            suggestions=[
                "What is this project about?",
                "What are your main goals?", 
                "How do you like to work on projects?"
            ],
            metadata={"error": str(e)}
        )


async def _ensure_project_fingerprint(
    project_id: str,
    user_id: str,
    project_name: str = None,
    project_description: str = None
) -> Optional[ProjectFingerprint]:
    """
    Get existing fingerprint or create new one.
    
    Args:
        project_id: The project ID
        user_id: The user ID
        project_name: Optional project name
        project_description: Optional project description
        
    Returns:
        ProjectFingerprint model or None
    """
    try:
        # Check if fingerprint exists
        if await fingerprint_exists(project_id):
            fingerprint = await get_fingerprint_by_project(project_id)
            if fingerprint:
                logger.info(f"[_ensure_project_fingerprint] Using existing fingerprint for project {project_id}")
                # Convert dict to Pydantic model
                return ProjectFingerprint(**fingerprint) if isinstance(fingerprint, dict) else fingerprint
        
        # Create new fingerprint
        logger.info(f"[_ensure_project_fingerprint] Creating new fingerprint for project {project_id}")
        result = await create_fingerprint(
            project_id=project_id,
            user_id=user_id,
            name=project_name or "Project Fingerprint",
            description=project_description
        )
        
        if result.get("success"):
            # Fetch the newly created fingerprint
            fingerprint = await get_fingerprint_by_project(project_id)
            if fingerprint:
                return ProjectFingerprint(**fingerprint) if isinstance(fingerprint, dict) else fingerprint
            return None
        else:
            logger.warning(f"[_ensure_project_fingerprint] Failed to create fingerprint: {result.get('error')}")
            return None
            
    except Exception as e:
        logger.error(f"[_ensure_project_fingerprint] Exception: {str(e)}")
        return None


def _extract_conversation_history(request: ProjectDiscoveryRequest) -> List[Dict[str, str]]:
    """
    Extract conversation history from request content context.
    
    Args:
        request: The discovery request
        
    Returns:
        List of conversation messages
    """
    # For now, return empty history - this could be enhanced to extract
    # from request.content_context if conversation history is stored there
    return []


async def _apply_fingerprint_updates(
    project_id: str,
    field_updates: List[Any],
    conversation_message_id: str
) -> Optional[str]:
    """
    Apply field updates to the project fingerprint.
    
    Args:
        project_id: The project ID
        field_updates: List of field updates to apply
        conversation_message_id: ID of the conversation message
        
    Returns:
        Fingerprint ID if successful, None otherwise
    """
    try:
        # Convert field updates to dictionary format
        fields_dict = {}
        confidence_scores = {}
        
        for update in field_updates:
            fields_dict[update.field] = update.value
            if update.confidence is not None:
                confidence_scores[update.field] = update.confidence
        
        # Apply the updates
        result = await update_discovery_progress(
            project_id=project_id,
            fields_update=fields_dict,
            trigger="conversation",
            confidence_scores=confidence_scores,
            conversation_message_id=conversation_message_id
        )
        
        if result.get("success"):
            # Get the fingerprint to return its ID
            fingerprint = await get_fingerprint_by_project(project_id)
            if fingerprint:
                return fingerprint.get('_id') if isinstance(fingerprint, dict) else fingerprint._id
        else:
            logger.warning(f"[_apply_fingerprint_updates] Update failed: {result.get('error')}")
            
        return None
            
    except Exception as e:
        logger.error(f"[_apply_fingerprint_updates] Exception: {str(e)}")
        return None


async def _ensure_fingerprint_linked_to_project(
    project_id: str,
    user_id: str,
    fingerprint_id: str
) -> None:
    """
    Ensure fingerprint is linked to project.
    
    Args:
        project_id: The project ID
        user_id: The user ID
        fingerprint_id: The fingerprint ID
    """
    try:
        logger.info(f"[_ensure_fingerprint_linked_to_project] Linking fingerprint {fingerprint_id} to project {project_id}")
        
        result = await link_fingerprint_to_project(
            project_id=project_id,
            user_id=user_id,
            fingerprint_id=fingerprint_id
        )
        
        if result.get("success"):
            logger.info(f"[_ensure_fingerprint_linked_to_project] Successfully linked fingerprint to project")
        else:
            logger.warning(f"[_ensure_fingerprint_linked_to_project] Failed to link: {result.get('error')}")
            
    except Exception as e:
        logger.error(f"[_ensure_fingerprint_linked_to_project] Exception: {str(e)}")


async def _generate_follow_up_suggestions(
    fingerprint_data: Optional[ProjectFingerprint],
    recent_updates: List[Any],
    user_id: str,
    session_id: str,
    conversation_history: List[Dict[str, str]] = None
) -> List[str]:
    """
    Generate intelligent follow-up suggestions based on fingerprint state and conversation.
    
    Args:
        fingerprint_data: Current fingerprint data
        recent_updates: Recently extracted field updates
        user_id: User ID for suggestion generation
        session_id: Session ID for suggestion generation
        conversation_history: Recent conversation history
        
    Returns:
        List of follow-up question suggestions
    """
    logger.info(f"[_generate_follow_up_suggestions] Generating suggestions for session {session_id}")
    logger.info(f"[_generate_follow_up_suggestions] Conversation history length: {len(conversation_history) if conversation_history else 0}")
    
    # Default suggestions if no specific context
    default_suggestions = [
        "How do you typically like to organize your work?",
        "What does success look like for this project?",
        "How do you prefer to collaborate with others?"
    ]
    
    # If no conversation history, return smart defaults
    if not conversation_history or len(conversation_history) < 2:
        logger.info("[_generate_follow_up_suggestions] No conversation history, using smart defaults")
        return _generate_contextual_defaults(fingerprint_data)
    
    try:
        # Use discovery-specific suggestion system with tailored prompts
        memory_manager = MemoryManager()
        suggestion_manager = DiscoverySuggestionManager(memory_manager)
        
        # Create a memory key for this discovery session
        memory_key = f"discovery_{session_id}"
        
        # Generate suggestions using the discovery-specific prompts
        # Try answer suggestions first (more natural for discovery conversations)
        logger.info("[_generate_follow_up_suggestions] Attempting answer suggestions...")
        suggestions = await suggestion_manager.get_discovery_answer_suggestions(
            key=memory_key,
            user_id=user_id,
            session_id=session_id,
            n=4,
            conversation_history=conversation_history[-6:] if conversation_history else None
        )
        
        # If we got good suggestions, return them
        if suggestions and len(suggestions) >= 2:
            logger.info(f"[_generate_follow_up_suggestions] Got {len(suggestions)} answer suggestions")
            return suggestions[:3]
        
        logger.warning(f"[_generate_follow_up_suggestions] Answer suggestions insufficient ({len(suggestions) if suggestions else 0}), trying questions...")
        
        # Fallback to question suggestions if answers didn't work well
        question_suggestions = await suggestion_manager.get_discovery_question_suggestions(
            key=memory_key,
            user_id=user_id,
            session_id=session_id,
            n=3,
            conversation_history=conversation_history[-6:] if conversation_history else None
        )
        
        if question_suggestions and len(question_suggestions) > 0:
            logger.info(f"[_generate_follow_up_suggestions] Got {len(question_suggestions)} question suggestions")
            return question_suggestions[:3]
        
        logger.warning("[_generate_follow_up_suggestions] All AI suggestions failed, using contextual defaults")
        # Final fallback to contextual defaults based on fingerprint gaps
        return _generate_contextual_defaults(fingerprint_data)
        
    except Exception as e:
        logger.error(f"[_generate_follow_up_suggestions] Exception generating suggestions: {str(e)}", exc_info=True)
        return default_suggestions


def _generate_contextual_defaults(fingerprint_data: Optional[ProjectFingerprint]) -> List[str]:
    """Generate contextual default suggestions based on fingerprint gaps."""
    suggestions = []
    
    try:
        # Analyze gaps in fingerprint to suggest relevant questions
        if not fingerprint_data:
            return [
                "What type of project are you working on?",
                "What are your main goals with this project?",
                "How do you like to approach new projects?"
            ]
        
        # Check for missing key areas and suggest questions using Pydantic model fields
        if not _has_field_data(fingerprint_data, ["domain", "complexity_level"]):
            suggestions.append("What industry or domain is this project in?")
            
        if not _has_field_data(fingerprint_data, ["collaboration_style", "decision_making"]):
            suggestions.append("How do you prefer to work with others on projects like this?")
            
        if not _has_field_data(fingerprint_data, ["energy_patterns", "natural_rhythm"]):
            suggestions.append("What's your ideal work schedule and planning approach?")
            
        if not _has_field_data(fingerprint_data, ["success_vision", "core_intention"]):
            suggestions.append("How will you know when this project is successful?")
        
        # Return suggestions or defaults
        return suggestions[:3] if suggestions else [
            "How do you typically like to organize your work?",
            "What does success look like for this project?",
            "How do you prefer to collaborate with others?"
        ]
        
    except Exception as e:
        logger.warning(f"[_generate_contextual_defaults] Exception: {str(e)}")
        return [
            "How do you typically like to organize your work?",
            "What does success look like for this project?",
            "How do you prefer to collaborate with others?"
        ]


def _has_field_data(fingerprint_data: Optional[ProjectFingerprint], fields: List[str]) -> bool:
    """
    Check if fingerprint has data for any of the specified fields.
    
    Args:
        fingerprint_data: The fingerprint data
        fields: List of field names to check
        
    Returns:
        True if any field has data
    """
    if not fingerprint_data:
        return False
        
    for field in fields:
        value = getattr(fingerprint_data, field, None)
        if value is not None:
            # Handle different value types
            if isinstance(value, str) and value.strip():
                return True
            elif isinstance(value, list) and len(value) > 0:
                return True
            elif isinstance(value, (int, float)) and value != 0:
                return True
            elif hasattr(value, '__dict__'):  # Complex objects
                return True
    return False