"""
Lifecycle Agent - Proper agent factory pattern for lifecycle stage determination

Uses the agent factory to create a lifecycle determination agent instead of
directly calling Convergence SDK. Follows established patterns from other agents.
"""

import logging
from typing import Optional, Dict, Any
from pydantic import BaseModel

from app.agents.agent_factory import create_agent, AgentConfig
from .base import IntelligenceEntity, LifecycleStage

logger = logging.getLogger(__name__)


class LifecycleRecommendation(BaseModel):
    """Response model for lifecycle stage recommendations."""
    recommended_stage: str
    confidence_in_recommendation: float
    reasoning: str
    should_transition: bool


def create_lifecycle_agent(user_id: str) -> Any:
    """
    Create a lifecycle determination agent using the agent factory.
    
    Args:
        user_id: User identifier for agent context
        
    Returns:
        Configured lifecycle agent
    """
    config = AgentConfig(
        agent_type="lifecycle",
        response_model=LifecycleRecommendation,
        debug_mode=False
    )
    
    return create_agent(
        user_id=user_id,
        agent_config=config
    )


async def determine_entity_stage(
    user_id: str,
    entity: IntelligenceEntity,
    additional_context: Optional[Dict[str, Any]] = None
) -> LifecycleStage:
    """
    Determine lifecycle stage for an entity using the lifecycle agent.
    
    Args:
        user_id: User identifier
        entity: Entity to evaluate
        additional_context: Extra context for evaluation
        
    Returns:
        Recommended lifecycle stage
    """
    agent = create_lifecycle_agent(user_id)
    
    # Build context for the agent
    context_str = ""
    if additional_context:
        context_str = "\n\nAdditional Context:\n" + "\n".join(
            f"- {k}: {v}" for k, v in additional_context.items()
        )
    
    prompt = f"""Determine the appropriate lifecycle stage for this {entity.entity_type}:

Entity Details:
- Name: {entity.name}
- Description: {entity.description}
- Current Stage: {entity.lifecycle_stage}
- Confidence: {entity.confidence:.2f}
- Evidence Strength: {entity.evidence_strength}
- Source Count: {entity.source_count}
- Age: {_calculate_age_days(entity)} days
{context_str}

Analyze this entity and provide your recommendation."""

    try:
        response = agent.run(prompt)
        
        # Extract content from RunOutput using established pattern
        from app.utils.runoutput_utils import extract_content_from_runoutput
        content = extract_content_from_runoutput(response)
        
        # Parse the structured response
        if isinstance(content, LifecycleRecommendation):
            result = content
        elif isinstance(content, dict):
            result = LifecycleRecommendation(**content)
        else:
            # Validate content before JSON parsing
            if not content or content.strip() == "":
                logger.warning(f"[LIFECYCLE] Empty response for entity '{entity.name}', keeping current stage")
                return entity.lifecycle_stage
            
            # Fallback: try to parse as JSON string
            import json
            try:
                # Try to parse as JSON first
                parsed_content = json.loads(content)
                result = LifecycleRecommendation(**parsed_content)
            except json.JSONDecodeError as e:
                logger.warning(f"[LIFECYCLE] JSON parse error for entity '{entity.name}': {str(e)}, keeping current stage")
                logger.debug(f"[LIFECYCLE] Raw content: {content[:200]}...")
                return entity.lifecycle_stage
            except Exception as e:
                logger.warning(f"[LIFECYCLE] Error creating LifecycleRecommendation for entity '{entity.name}': {str(e)}, keeping current stage")
                logger.debug(f"[LIFECYCLE] Raw content: {content[:200]}...")
                return entity.lifecycle_stage
        
        recommended_stage = LifecycleStage(result.recommended_stage)
        should_transition = result.should_transition
        
        if should_transition:
            logger.info(
                f"🔄 [LIFECYCLE] Stage transition recommended: '{entity.name}' "
                f"{entity.lifecycle_stage} → {recommended_stage} "
                f"({result.reasoning})"
            )
            return recommended_stage
        else:
            logger.debug(f"[LIFECYCLE] No transition for '{entity.name}': staying at {entity.lifecycle_stage}")
            return entity.lifecycle_stage
            
    except Exception as e:
        logger.error(f"[LIFECYCLE] Error determining stage: {str(e)}", exc_info=True)
        # Fallback: keep current stage
        return entity.lifecycle_stage


async def batch_determine_stages(
    user_id: str,
    entities: list[IntelligenceEntity]
) -> Dict[str, LifecycleStage]:
    """
    Determine stages for multiple entities in batch.
    
    Args:
        user_id: User identifier
        entities: List of entities to evaluate
        
    Returns:
        Dict mapping entity_id to recommended stage
    """
    stages = {}
    for entity in entities:
        stages[entity.entity_id] = await determine_entity_stage(user_id, entity)
    return stages


def _calculate_age_days(entity: IntelligenceEntity) -> int:
    """Calculate entity age in days."""
    import time
    age_seconds = time.time() - entity.created_at
    return int(age_seconds / 86400)  # Convert to days
