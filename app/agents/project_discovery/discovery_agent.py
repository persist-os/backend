"""
Project Discovery Agent - Live Conversation Facilitator

Conducts natural, engaging conversations that gradually uncover deep insights 
about users' working styles, goals, and project characteristics.

This agent receives the same rich context as chat conversations (user info,
crystals, and relevant content) to provide personalized discovery experiences.
"""

from app.agents.agent_factory import create_agent
from app.models.project_discovery_models import DiscoveryAgentContext, ProjectFingerprint
from app.agents.shared.context_enrichment_service import context_enrichment_service
from typing import Dict, Any, Optional
from agno.utils.log import logger


def create_discovery_agent(user_id: str, session_id: str) -> Any:
    """
    Create a discovery agent configured for live project discovery conversations.
    
    Args:
        user_id: The user's ID
        session_id: The session ID for conversation continuity
        
    Returns:
        Configured discovery agent instance
    """
    try:
        logger.info(f"[create_discovery_agent] Creating discovery agent for user {user_id}, session {session_id}")
        
        discovery_agent = create_agent(
            user_id=user_id,
            session_id=session_id,
            agent_type="project_discovery",
            response_model=None,  # Natural text response
            parse_response=False
        )
        
        logger.info(f"[create_discovery_agent] Discovery agent created successfully")
        return discovery_agent
        
    except Exception as e:
        logger.error(f"[create_discovery_agent] Failed to create discovery agent: {str(e)}")
        raise


async def run_discovery_conversation(
    user_id: str,
    session_id: str,
    user_message: str,
    context: DiscoveryAgentContext
) -> str:
    """
    Run a discovery conversation turn with full context enrichment.
    
    Fetches user info and crystals (like chat does) to provide personalized 
    discovery conversations that understand the user's history and context.
    Vector search is disabled by default to keep responses fast.
    
    Args:
        user_id: The user's ID
        session_id: The session ID
        user_message: The user's latest message
        context: Full discovery context including fingerprint state
        
    Returns:
        AI assistant response
    """
    try:
        logger.info(f"[run_discovery_conversation] Starting conversation turn for user {user_id}")
        
        # Format conversation history for context
        conversation_history_str = "\n".join([
            f"**{msg['role'].title()}:** {msg['content']}" 
            for msg in context.conversation_history
        ]) if context.conversation_history else "No previous conversation"
        
        # Format current fingerprint state
        fingerprint_str = _format_fingerprint_for_context(context.current_fingerprint)
        
        # Enrich context with user info and crystals (fast, no vector search by default)
        enrichment_result = None
        try:
            logger.info(f"[run_discovery_conversation] Enriching context with user info and crystals")
            enrichment_result = await context_enrichment_service.enrich_context(
                user_id=user_id,
                user_message=user_message,
                use_vector_search=False,  # Disabled for speed - discovery focuses on conversation
                vector_search_limit=0,
                include_user_info=True
            )
            
            metadata = enrichment_result.get("enrichment_metadata", {})
            logger.info(
                f"[run_discovery_conversation] Context enriched - "
                f"user_info: {metadata.get('user_info_fetched', False)}, "
                f"crystals: {metadata.get('crystal_count', 0)}, "
                f"shards: {metadata.get('shard_count', 0)}"
            )
        except Exception as enrich_error:
            logger.warning(f"[run_discovery_conversation] Context enrichment failed (non-fatal): {str(enrich_error)}")
            import traceback
            traceback.print_exc()
            # Continue without enrichment rather than failing the whole conversation
            enrichment_result = None
        
        # Create the discovery agent
        agent = create_discovery_agent(user_id, session_id)
        
        # Build enriched prompt with ALL context (matching chat flow)
        enriched_prompt_parts = []
        
        # Add user info and crystals (like chat does)
        if enrichment_result and enrichment_result.get("user_info_formatted"):
            enriched_prompt_parts.append(enrichment_result["user_info_formatted"])
        
        # Vector search disabled by default for discovery (keeps it fast and focused)
        # Could be enabled in the future if needed for specific discovery scenarios
        
        # Add project-specific context
        project_context = f"""=== PROJECT DISCOVERY CONTEXT ===
**Project:** {context.project_name or "Unnamed Project"}
**First message:** {context.is_first_message}

## CURRENT FINGERPRINT STATE
{fingerprint_str}

## CONVERSATION HISTORY
{conversation_history_str}"""
        
        enriched_prompt_parts.append(project_context)
        
        # Add user message
        enriched_prompt_parts.append(f"=== USER MESSAGE ===\n{user_message}")
        
        # Add instructions
        enriched_prompt_parts.append("""---

Respond to the user's message while building understanding of their project and working style.
Use the context provided (user info, crystals, relevant content) to personalize your questions and responses.""")
        
        enriched_prompt = "\n\n".join(enriched_prompt_parts)

        response = agent.run(
            input=enriched_prompt,
            stream=False,
            add_to_memory=False
        )
        
        # Extract response content properly
        if hasattr(response, 'get_content_as_string'):
            response_content = response.get_content_as_string()
        elif hasattr(response, 'content'):
            response_content = str(response.content)
        else:
            response_content = str(response)
        
        logger.info(f"[run_discovery_conversation] Discovery conversation completed successfully")
        return response_content
        
    except Exception as e:
        logger.error(f"[run_discovery_conversation] Failed to run discovery conversation: {str(e)}")
        import traceback
        traceback.print_exc()
        # Return a graceful fallback response
        return "I'd love to learn more about your project! Could you tell me what you're working on and what you're hoping to achieve?"


def _format_fingerprint_for_context(fingerprint: Optional[ProjectFingerprint]) -> str:
    """
    Format current fingerprint state for agent context.
    
    Args:
        fingerprint: Current fingerprint data
        
    Returns:
        Formatted string representation of fingerprint state
    """
    if not fingerprint:
        return "No fingerprint data yet - this is a fresh start!"
    
    # Group fields by category for better context - using actual Pydantic model fields
    categories = {
        "Project Nature": ["domain", "complexity_level", "collaboration_style", "time_horizon", "primary_pattern"],
        "Working Style": ["working_style", "decision_making", "energy_patterns", "natural_rhythm"],
        "Intentions": ["core_intention", "success_vision", "value_creation", "personal_growth"],
        "Interface Preferences": ["cognitive_load_preference", "information_density", "motivation_style", "feedback_frequency"],
        "AI Coordination": ["base_personality", "project_voice", "question_generation_style"]
    }
    
    formatted_parts = []
    
    for category, fields in categories.items():
        category_data = []
        for field in fields:
            value = getattr(fingerprint, field, None)
            if value is not None:
                if isinstance(value, list):
                    category_data.append(f"  - {field}: {', '.join(map(str, value))}")
                else:
                    category_data.append(f"  - {field}: {value}")
        
        if category_data:
            formatted_parts.append(f"**{category}:**\n" + "\n".join(category_data))
    
    if formatted_parts:
        return "\n\n".join(formatted_parts)
    else:
        return "Fingerprint exists but no structured data yet."
