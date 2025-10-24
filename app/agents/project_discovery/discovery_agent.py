"""
Project Discovery Agent - Live Conversation Facilitator

Conducts natural, engaging conversations that gradually uncover deep insights 
about users' working styles, goals, and project characteristics.

This agent receives the same rich context as chat conversations (user info,
crystals, and relevant content) to provide personalized discovery experiences.
"""

from app.agents.agent_factory import create_agent, AgentConfig, ModelProvider
from app.models.project_discovery_models import DiscoveryAgentContext, ProjectFingerprint
from app.agents.shared.context_enrichment_service import context_enrichment_service
from app.services.context_usage_tracker import context_usage_tracker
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
            agent_config=AgentConfig(
                agent_type="project_discovery",
                provider=ModelProvider.AZURE,
                debug_mode=False,
                add_datetime_to_context=True
            ),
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
        
        # Enrich context with user info, crystals, and project items
        enrichment_result = None
        try:
            logger.info(f"[run_discovery_conversation] Enriching context with user info, crystals, and project items")
            enrichment_result = await context_enrichment_service.enrich_context(
                user_id=user_id,
                user_message=user_message,
                use_vector_search=False,  # Disabled for speed - discovery focuses on conversation
                vector_search_limit=0,
                include_user_info=True,
                project_id=context.project_id  # Include project items
            )
            
            metadata = enrichment_result.get("enrichment_metadata", {})
            logger.info(
                f"[run_discovery_conversation] Context enriched - "
                f"user_info: {metadata.get('user_info_fetched', False)}, "
                f"crystals: {metadata.get('crystal_count', 0)}, "
                f"shards: {metadata.get('shard_count', 0)}, "
                f"project_items: {metadata.get('project_items_count', 0)}"
            )
        except Exception as enrich_error:
            logger.warning(f"[run_discovery_conversation] Context enrichment failed (non-fatal): {str(enrich_error)}")
            import traceback
            traceback.print_exc()
            # Continue without enrichment rather than failing the whole conversation
            enrichment_result = None
        
        # Create the discovery agent
        agent = create_discovery_agent(user_id, session_id)
        
        # Build enriched prompt with ALL context (including project items)
        if enrichment_result:
            # Use the proper context enrichment method that includes project items
            enriched_prompt = context_enrichment_service.build_enriched_agent_input(
                user_message=user_message,
                enrichment_result=enrichment_result,
                conversation_history=conversation_history_str,
                additional_context=f"""=== PROJECT DISCOVERY CONTEXT ===
**Project:** {context.project_name or "Unnamed Project"}
**First message:** {context.is_first_message}

## CURRENT FINGERPRINT STATE
{fingerprint_str}

---

Respond to the user's message while building understanding of their project and working style.
Use the context provided (user info, crystals, project items, relevant content) to personalize your questions and responses.""",
                include_vector_context=False,  # Disabled for speed
                include_shard_context=True,    # Include shards for discovery
                include_project_items=True     # Include project items
            )
        else:
            # Fallback if enrichment failed
            enriched_prompt = f"""=== PROJECT DISCOVERY CONTEXT ===
**Project:** {context.project_name or "Unnamed Project"}
**First message:** {context.is_first_message}

## CURRENT FINGERPRINT STATE
{fingerprint_str}

## CONVERSATION HISTORY
{conversation_history_str}

=== USER MESSAGE ===
{user_message}

---

Respond to the user's message while building understanding of their project and working style."""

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
        
        # Track context usage (for debugging and analytics)
        if enrichment_result and session_id:
            try:
                await context_usage_tracker.track_context_usage(
                    user_id=user_id,
                    output_type="project_discovery",
                    output_id=session_id,
                    enrichment_result=enrichment_result,
                    engagement_score=None
                )
                logger.debug(f"[run_discovery_conversation] Context usage tracked - session: {session_id}")
            except Exception as tracking_error:
                logger.error(
                    f"[run_discovery_conversation] Context tracking failed (non-fatal): {str(tracking_error)}",
                    exc_info=True
                )
        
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
