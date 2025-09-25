"""
Project Fingerprint API Routes.

Handles HTTP endpoints for project fingerprint generation and management.
"""

import logging
from typing import Dict, Any, Optional, List
from datetime import datetime
from fastapi import APIRouter, HTTPException, Depends, Request
from pydantic import BaseModel, Field

from app.agents.project_fingerprint.runner import generate_project_fingerprint
from app.agents.project_discovery_orchestrator import project_discovery_orchestrator
from app.auth.api_keys.jwt_utils import validate_firebase_jwt
from app.convex_toolkit.api.project_fingerprint_convex import (
    create_fingerprint as convex_create_fingerprint,
    get_fingerprint as convex_get_fingerprint
)
from app.models.enhanced_discovery import (
    ProjectDiscoveryRequest,
    EnhancedProjectDiscoveryResponse,
    PartialFingerprintRequest,
    PartialFingerprintResponse,
    ConversationStatusResponse
)


logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/project-fingerprint", tags=["project-fingerprint"])


# Authentication dependency
async def verify_firebase_token(request: Request) -> str:
    """Extract and verify Firebase token from request."""
    auth_header = request.headers.get("Authorization", "")
    if not auth_header.startswith("Bearer "):
        raise HTTPException(
            status_code=401,
            detail="Missing or invalid Authorization header. Bearer token required."
        )
    
    token = auth_header.split(" ", 1)[1]
    
    # Use the validate_firebase_jwt function
    is_valid, user_id = await validate_firebase_jwt(token)
    
    if not is_valid or not user_id:
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired token"
        )
            
    return user_id


class ConversationMessage(BaseModel):
    """Represents a single message in a conversation."""
    role: str = Field(..., description="Role of the message sender (user, assistant, system)")
    content: str = Field(..., description="Content of the message")
    timestamp: Optional[float] = Field(None, description="Timestamp of the message")


class GenerateFingerprintRequest(BaseModel):
    """Request model for generating a project fingerprint."""
    project_id: str = Field(..., description="ID of the project")
    project_name: str = Field(..., description="Name of the project")
    project_description: Optional[str] = Field(None, description="Description of the project")
    conversation_transcript: List[ConversationMessage] = Field(..., description="Conversation transcript")
    user_context: Optional[Dict[str, Any]] = Field(None, description="Additional user context")


class GenerateFingerprintResponse(BaseModel):
    """Response model for fingerprint generation."""
    success: bool = Field(..., description="Whether the generation was successful")
    fingerprint_id: Optional[str] = Field(None, description="ID of the created fingerprint")
    fingerprint_data: Optional[Dict[str, Any]] = Field(None, description="Generated fingerprint data")
    error: Optional[str] = Field(None, description="Error message if generation failed")
    metadata: Optional[Dict[str, Any]] = Field(None, description="Generation metadata")


@router.post("/generate", response_model=GenerateFingerprintResponse)
async def generate_fingerprint(
    request: GenerateFingerprintRequest,
    user_id: str = Depends(verify_firebase_token)
):
    """
    Generate a project fingerprint from conversation transcript.
    
    This endpoint analyzes a conversation transcript from a project discovery session
    and generates a comprehensive project fingerprint that captures the user's
    working style, intentions, and project characteristics.
    """
    try:
        logger.info(f"Generating fingerprint for project {request.project_id} by user {user_id}")
        
        # Validate conversation transcript
        if not request.conversation_transcript:
            raise HTTPException(
                status_code=400, 
                detail="Conversation transcript cannot be empty"
            )
        
        # Convert conversation messages to the format expected by the agent
        conversation_data = [
            {
                "role": msg.role,
                "content": msg.content,
                "timestamp": msg.timestamp
            }
            for msg in request.conversation_transcript
        ]
        
        # Prepare user context
        user_context = {
            "user_id": user_id,
            "project_id": request.project_id,
            **(request.user_context or {})
        }
        
        # Generate the fingerprint
        result = await generate_project_fingerprint(
            conversation_transcript=conversation_data,
            project_name=request.project_name,
            project_description=request.project_description,
            user_context=user_context
        )
        
        if not result["success"]:
            logger.error(f"Fingerprint generation failed: {result.get('error')}")
            return GenerateFingerprintResponse(
                success=False,
                error=result.get("error", "Unknown error occurred"),
                metadata=result.get("metadata")
            )
        
        # Update the project with the fingerprint ID
        fingerprint_id = result.get("fingerprint_id")
        if fingerprint_id:
            await _update_project_with_fingerprint(request.project_id, user_id, fingerprint_id)
        
        # Return the generated fingerprint data
        logger.info(f"Successfully generated fingerprint for project {request.project_id} with ID {fingerprint_id}")
        
        return GenerateFingerprintResponse(
            success=True,
            fingerprint_id=fingerprint_id,
            fingerprint_data=result["fingerprint"],
            metadata=result.get("metadata")
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Unexpected error in fingerprint generation: {str(e)}")
        raise HTTPException(
            status_code=500,
            detail="Internal server error during fingerprint generation"
        )


async def _save_fingerprint_to_convex(
    project_id: str,
    user_id: str,
    fingerprint_data: Dict[str, Any]
) -> str:
    """
    Save the generated fingerprint to Convex database.
    
    Args:
        project_id: ID of the project
        user_id: ID of the user
        fingerprint_data: Generated fingerprint data
        
    Returns:
        ID of the created fingerprint record
    """
    try:
        # Prepare the data for Convex insertion
        convex_data = {
            "projectId": project_id,
            "userId": user_id,
            "name": fingerprint_data["name"],
            "description": fingerprint_data.get("description"),
            
            # AI-Discovered Project Nature
            "domain": fingerprint_data["domain"],
            "complexity_level": fingerprint_data["complexity_level"],
            "collaboration_style": fingerprint_data["collaboration_style"],
            "time_horizon": fingerprint_data["time_horizon"],
            
            # AI-Generated Project Archetype
            "primary_pattern": fingerprint_data["primary_pattern"],
            "working_style": fingerprint_data["working_style"],
            "decision_making": fingerprint_data["decision_making"],
            "energy_patterns": fingerprint_data["energy_patterns"],
            
            # Intentions
            "core_intention": fingerprint_data["core_intention"],
            "success_vision": fingerprint_data["success_vision"],
            "value_creation": fingerprint_data["value_creation"],
            "personal_growth": fingerprint_data["personal_growth"],
            
            # Dynamic Timeline
            "natural_rhythm": fingerprint_data["natural_rhythm"],
            "key_phases": fingerprint_data["key_phases"],
            "flexibility_preference": fingerprint_data["flexibility_preference"],
            
            # Output Desires
            "tangible_deliverables": fingerprint_data["tangible_deliverables"],
            "intangible_benefits": fingerprint_data["intangible_benefits"],
            "measurement_approach": fingerprint_data["measurement_approach"],
            "sharing_intention": fingerprint_data["sharing_intention"],
            
            # Interface Preferences
            "cognitive_load_preference": fingerprint_data["cognitive_load_preference"],
            "information_density": fingerprint_data["information_density"],
            "motivation_style": fingerprint_data["motivation_style"],
            "feedback_frequency": fingerprint_data["feedback_frequency"],
            
            # Evolution Intelligence
            "learning_sensitivity": fingerprint_data["learning_sensitivity"],
            "change_triggers": fingerprint_data["change_triggers"],
            "stability_zones": fingerprint_data["stability_zones"],
            "growth_edges": fingerprint_data["growth_edges"],
            
            # AI Agent Coordination
            "morning_persona": fingerprint_data["morning_persona"],
            "evening_persona": fingerprint_data["evening_persona"],
            "event_triggers": fingerprint_data["event_triggers"],
            
            # AI Prompt Generation
            "base_personality": fingerprint_data["base_personality"],
            "project_voice": fingerprint_data["project_voice"],
            "question_generation_style": fingerprint_data["question_generation_style"],
            "suggestion_approach": fingerprint_data["suggestion_approach"],
            "clarification_method": fingerprint_data["clarification_method"],
            
            # Dynamic Intelligence Fields
            "dynamic_dimensions": fingerprint_data["dynamic_dimensions"],
            
            # Contextual Awareness
            "user_constraints": fingerprint_data["user_constraints"],
            "external_dependencies": fingerprint_data["external_dependencies"],
            "support_systems": fingerprint_data["support_systems"],
            "potential_obstacles": fingerprint_data["potential_obstacles"],
            
            # Metadata
            "created_at": int(datetime.now().timestamp() * 1000),
            "last_evolution": int(datetime.now().timestamp() * 1000),
            "intelligence_version": "1.0.0",
            "status": "active"
        }
        
        # Call the real Convex mutation to create the fingerprint
        result = await convex_create_fingerprint(
            project_id=project_id,
            user_id=user_id,
            fingerprint_data=convex_data
        )
        
        if result.get("success"):
            fingerprint_id = result.get("fingerprint_id")
            logger.info(f"Successfully created fingerprint {fingerprint_id} in Convex")
            return fingerprint_id
        else:
            error_msg = result.get("error", "Unknown error from Convex")
            logger.error(f"Failed to create fingerprint in Convex: {error_msg}")
            raise Exception(f"Failed to save fingerprint to Convex: {error_msg}")
        
    except Exception as e:
        logger.error(f"Failed to save fingerprint to Convex: {str(e)}")
        raise Exception(f"Failed to save fingerprint: {str(e)}")


async def _update_project_with_fingerprint(
    project_id: str,
    user_id: str,
    fingerprint_id: str
) -> None:
    """
    Update the project with the generated fingerprint ID.
    
    Args:
        project_id: ID of the project
        user_id: ID of the user
        fingerprint_id: ID of the generated fingerprint
    """
    try:
        from app.convex_toolkit.api.projects import update_project_fingerprint_id
        
        logger.info(f"Updating project {project_id} with fingerprint ID {fingerprint_id}")
        
        # Update the project with the fingerprint ID
        result = await update_project_fingerprint_id(
            project_id=project_id,
            user_id=user_id,
            fingerprint_id=fingerprint_id
        )
        
        if result.get('success'):
            logger.info(f"Successfully updated project {project_id} with fingerprint ID {fingerprint_id}")
        else:
            logger.error(f"Failed to update project {project_id} with fingerprint ID: {result.get('error')}")
            
    except Exception as e:
        logger.error(f"Exception updating project with fingerprint: {str(e)}")
        # Don't raise the exception as the fingerprint was still created successfully


@router.get("/{fingerprint_id}")
async def get_fingerprint(
    fingerprint_id: str,
    user_id: str = Depends(verify_firebase_token)
):
    """
    Retrieve a project fingerprint by ID.
    """
    try:
        # Call the real Convex query to get the fingerprint
        result = await convex_get_fingerprint(
            fingerprint_id=fingerprint_id,
            user_id=user_id
        )
        
        if not result.get("success"):
            error_msg = result.get("error", "Unknown error from Convex")
            raise HTTPException(
                status_code=404,
                detail=error_msg
            )
        
        fingerprint = result.get("fingerprint")
        if not fingerprint:
            raise HTTPException(
                status_code=404,
                detail="Fingerprint not found"
            )
        
        logger.info(f"Successfully retrieved fingerprint: {fingerprint_id}")
        
        return {
            "success": True,
            "fingerprint": fingerprint
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to retrieve fingerprint: {str(e)}")
        raise HTTPException(
            status_code=500,
            detail="Failed to retrieve fingerprint"
        )


@router.post("/discovery-chat", response_model=EnhancedProjectDiscoveryResponse)
async def enhanced_discovery_chat(
    request: ProjectDiscoveryRequest,
    user_id: str = Depends(verify_firebase_token)
):
    """
    Enhanced project discovery chat endpoint with field-based confidence tracking.
    
    Processes user messages and returns AI responses with detailed field completion
    tracking, confidence scoring, and intelligent suggestions.
    """
    try:
        logger.info(f"Enhanced discovery request for user {user_id}, project {request.project_id}")
        
        # Use the enhanced orchestrator with field-based tracking
        result = await project_discovery_orchestrator.process_message(
            user_message=request.message,
            user_id=user_id,
            project_id=request.project_id,
            conversation_history=[],  # Will be retrieved from conversation state
            project_name="",  # Will be extracted from conversation
            project_description=None,
            user_context=request.user_context,
            force_fingerprint_generation=request.force_fingerprint_generation
        )
        
        if result.get('success'):
            # Extract field completion information
            fingerprint_state = result.get('fingerprint_state', {})
            field_completion = result.get('field_completion')
            
            logger.info(f"Discovery completed with confidence: {fingerprint_state.get('confidence_score', 0):.3f}")
            if field_completion:
                summary = field_completion.get('summary', {})
                logger.info(f"Field completion: {summary.get('complete_fields', 0)}/{summary.get('total_fields', 0)} fields complete")
        
        return EnhancedProjectDiscoveryResponse(
            success=result.get('success', False),
            response=result.get('response', ''),
            suggestions=result.get('suggestions', []),
            fingerprint_state=fingerprint_state,
            field_completion=field_completion,
            conversation_state=result.get('conversation_state', {}),
            metadata=result.get('metadata', {}),
            error=result.get('error')
        )
        
    except Exception as e:
        logger.error(f"Enhanced discovery chat failed: {str(e)}")
        return EnhancedProjectDiscoveryResponse(
            success=False,
            error=str(e)
        )


@router.post("/partial-fingerprint", response_model=PartialFingerprintResponse)
async def partial_fingerprint_generation(
    request: PartialFingerprintRequest,
    user_id: str = Depends(verify_firebase_token)
):
    """
    Generate partial fingerprint from accumulated conversation data.
    
    Allows users to generate fingerprints at any confidence level with detailed
    field completion information.
    """
    try:
        logger.info(f"Partial fingerprint generation for user {user_id}, project {request.project_id}")
        
        # Get conversation status to check current state
        conversation_status = await project_discovery_orchestrator.get_conversation_status(user_id, request.project_id)
        
        if not conversation_status.get('exists'):
            return PartialFingerprintResponse(
                success=False,
                confidence=0.0,
                field_based_confidence=0.0,
                completed_fields=0,
                total_fields=0,
                message="No conversation found for this project",
                error="Conversation not found"
            )
        
        # Force fingerprint generation using the existing orchestrator
        result = await project_discovery_orchestrator.process_message(
            user_message="Generate fingerprint now",
            user_id=user_id,
            project_id=request.project_id,
            conversation_history=[],  # Will be retrieved from conversation state
            project_name=conversation_status.get('project_name', ''),
            project_description=None,
            user_context=request.user_context,
            force_fingerprint_generation=True
        )
        
        if result.get('success'):
            fingerprint_state = result.get('fingerprint_state', {})
            field_completion = result.get('field_completion')
            
            # Extract fingerprint data if available
            fingerprint_data = None
            fingerprint_id = None
            if fingerprint_state.get('current_fingerprint'):
                fingerprint_data = fingerprint_state['current_fingerprint'].get('fingerprint')
                fingerprint_id = fingerprint_state['current_fingerprint'].get('fingerprint_id')
            
            return PartialFingerprintResponse(
                success=True,
                confidence=fingerprint_state.get('confidence_score', 0.0),
                field_based_confidence=fingerprint_state.get('field_based_confidence', 0.0),
                completed_fields=field_completion.get('summary', {}).get('complete_fields', 0) if field_completion else 0,
                total_fields=field_completion.get('summary', {}).get('total_fields', 0) if field_completion else 0,
                field_completion=field_completion,
                fingerprint_data=fingerprint_data,
                fingerprint_id=fingerprint_id,
                message=f"Partial fingerprint generated with {fingerprint_state.get('confidence_score', 0):.1%} confidence"
            )
        else:
            return PartialFingerprintResponse(
                success=False,
                confidence=0.0,
                field_based_confidence=0.0,
                completed_fields=0,
                total_fields=0,
                message="Failed to generate fingerprint",
                error=result.get('error', 'Unknown error')
            )
        
    except Exception as e:
        logger.error(f"Partial fingerprint generation failed: {e}")
        return PartialFingerprintResponse(
            success=False,
            confidence=0.0,
            field_based_confidence=0.0,
            completed_fields=0,
            total_fields=0,
            message="Internal error during fingerprint generation",
            error=str(e)
        )


@router.get("/conversation-status/{project_id}", response_model=ConversationStatusResponse)
async def get_conversation_status(
    project_id: str,
    user_id: str = Depends(verify_firebase_token)
):
    """
    Get the current status of a project discovery conversation.
    
    Returns detailed information about field completion, confidence scores,
    and conversation progress.
    """
    try:
        logger.info(f"Getting conversation status for user {user_id}, project {project_id}")
        
        # Get conversation status from orchestrator
        status = await project_discovery_orchestrator.get_conversation_status(user_id, project_id)
        
        if not status.get('exists'):
            return ConversationStatusResponse(
                exists=False,
                status="not_found"
            )
        
        # Extract field completion information if available
        field_completion = None
        if status.get('conversation_state'):
            conversation_state = status['conversation_state']
            if conversation_state.get('field_completion_tracking') and conversation_state.get('field_states'):
                # Create field completion summary from conversation state
                field_states = conversation_state.get('field_states', {})
                field_mapper = project_discovery_orchestrator.field_mapper
                field_summary = field_mapper.get_field_completion_summary(field_states)
                
                field_completion = {
                    'summary': field_summary,
                    'states': field_states
                }
        
        return ConversationStatusResponse(
            exists=True,
            status=status.get('status', 'active'),
            fingerprint_complete=status.get('fingerprint_complete', False),
            confidence_score=status.get('confidence_score', 0.0),
            field_based_confidence=status.get('field_based_confidence', 0.0),
            field_completion=field_completion,
            missing_areas=status.get('missing_areas', []),
            missing_fields=status.get('missing_fields', []),
            next_priority_field=status.get('next_priority_field'),
            conversation_segments=status.get('conversation_segments', 0),
            confidence_history=status.get('confidence_history', []),
            last_updated=status.get('last_updated'),
            project_name=status.get('project_name', ''),
            error=status.get('error')
        )
        
    except Exception as e:
        logger.error(f"Failed to get conversation status: {str(e)}")
        return ConversationStatusResponse(
            exists=False,
            status="error",
            error=str(e)
        )
