"""
Project Discovery Agent - Live Conversation Facilitator

Conducts natural, engaging conversations that gradually uncover deep insights 
about users' working styles, goals, and project characteristics.

This agent uses the unified agent execution pipeline for context enrichment,
telemetry, and consistent error handling.
"""

from app.agents.agent_factory import create_agent_invocation, AgentConfig, AgentInvocation
from app.models.agent_invocation_models import AgentInvocationConfig, ContextProfile
from app.models.project_discovery_models import ProjectFingerprint
from typing import Dict, Any, Optional, List
from agno.utils.log import logger


def create_discovery_invocation(
    user_id: str,
    session_id: str,
    project_id: str,
    project_name: Optional[str] = None,
    current_fingerprint: Optional[ProjectFingerprint] = None,
    conversation_history: List[Dict[str, str]] = None
) -> AgentInvocation:
    """
    Create discovery agent invocation with unified pipeline.
    
    Uses the unified agent execution pipeline for automatic context enrichment,
    telemetry tracking, and consistent error handling.
    
    Args:
        user_id: The user's ID
        session_id: The session ID for conversation continuity
        project_id: The project ID for context enrichment
        project_name: Optional project name for context
        current_fingerprint: Current fingerprint state for context
        conversation_history: Previous conversation messages
        
    Returns:
        Configured AgentInvocation instance ready for execution
    """
    try:
        logger.info(f"[create_discovery_invocation] Creating invocation for user {user_id}, project {project_id}")
        
        # Format fingerprint for context
        fingerprint_context = _format_fingerprint_for_context(current_fingerprint)
        
        # Format conversation history for context
        conversation_str = "\n".join([
            f"**{msg['role'].title()}:** {msg['content']}" 
            for msg in (conversation_history or [])
        ]) if conversation_history else "No previous conversation"
        
        # Create invocation with unified pipeline
        invocation = create_agent_invocation(
            user_id=user_id,
            session_id=session_id,
            invocation_config=AgentInvocationConfig(
                user_id=user_id,
                session_id=session_id,
                context_profile=ContextProfile(
                    include_user_info=True,
                    include_shards=True,
                    include_project_items=True,
                    manual_overrides={"project_id": project_id}
                ),
                telemetry_context={
                    "projectId": project_id,
                    "projectName": project_name,
                    "agentPurpose": "project_discovery"
                },
                post_actions=["AddToCrystalDam"]  # Add discovery conversations to crystal dam
            ),
            agent_config=AgentConfig(
                agent_type="project_discovery",
                provider="azure",
                additional_context={
                    "project_id": project_id,
                    "project_name": project_name,
                    "fingerprint_state": fingerprint_context,
                    "conversation_history": conversation_str
                }
            )
        )
        
        logger.info(f"[create_discovery_invocation] Invocation created successfully")
        return invocation
        
    except Exception as e:
        logger.error(f"[create_discovery_invocation] Failed to create invocation: {str(e)}")
        raise


def _format_fingerprint_for_context(fingerprint: Optional[ProjectFingerprint]) -> str:
    """
    Format current fingerprint state showing FILLED vs EMPTY fields clearly.
    
    This helps the discovery agent see what gaps remain and ask strategic questions.
    
    Args:
        fingerprint: Current fingerprint data
        
    Returns:
        Formatted string showing filled and empty fields by category
    """
    if not fingerprint:
        return """📋 FINGERPRINT STATUS: Fresh start - all fields empty!

**Your mission**: Ask questions to discover:
- Project basics (domain, type, timeline)
- How they work (style, rhythm, decision-making)
- What success looks like (goals, vision, impact)
- What they need (deliverables, support, feedback)"""
    
    # Group fields by strategic category - using actual Pydantic model fields
    categories = {
        "Project Basics": ["domain", "complexity_level", "collaboration_style", "time_horizon", "primary_pattern"],
        "Working Style": ["working_style", "decision_making", "energy_patterns", "natural_rhythm"],
        "Goals & Impact": ["core_intention", "success_vision", "value_creation", "personal_growth"],
        "Deliverables & Timeline": ["tangible_deliverables", "intangible_benefits", "measurement_approach", "flexibility_preference"],
        "Support Needs": ["cognitive_load_preference", "information_density", "motivation_style", "feedback_frequency"]
    }
    
    filled_count = 0
    empty_count = 0
    formatted_parts = []
    
    for category, fields in categories.items():
        filled_fields = []
        empty_fields = []
        
        for field in fields:
            value = getattr(fingerprint, field, None)
            
            # Check if field has meaningful data
            has_data = False
            if value is not None:
                if isinstance(value, str) and value.strip():
                    has_data = True
                elif isinstance(value, list) and len(value) > 0:
                    has_data = True
                elif isinstance(value, (int, float)) and value != 0:
                    has_data = True
                elif isinstance(value, dict) and len(value) > 0:
                    has_data = True
            
            if has_data:
                filled_count += 1
                # Show filled fields with their values (truncated for readability)
                if isinstance(value, list):
                    display_value = ', '.join(str(v) for v in value[:3])
                    if len(value) > 3:
                        display_value += "..."
                elif isinstance(value, str) and len(value) > 60:
                    display_value = value[:60] + "..."
                else:
                    display_value = str(value)
                filled_fields.append(f"  ✅ {field}: {display_value}")
            else:
                empty_count += 1
                empty_fields.append(f"  ⬜ {field}")
        
        # Format category with filled first, then empty
        if filled_fields or empty_fields:
            category_lines = [f"**{category}:**"]
            if filled_fields:
                category_lines.extend(filled_fields)
            if empty_fields:
                category_lines.extend(empty_fields)
            formatted_parts.append("\n".join(category_lines))
    
    # Add completion summary at top
    total_fields = filled_count + empty_count
    completion_pct = int((filled_count / total_fields * 100)) if total_fields > 0 else 0
    
    header = f"""📋 FINGERPRINT STATUS: {filled_count}/{total_fields} fields filled ({completion_pct}%)

🎯 **Target**: 75%+ completion (need {max(0, int(total_fields * 0.75) - filled_count)} more fields)
🎬 **Strategy**: Focus questions on EMPTY fields (⬜) below

"""
    
    if formatted_parts:
        return header + "\n\n".join(formatted_parts)
    else:
        return header + "No data captured yet - start asking questions!"
