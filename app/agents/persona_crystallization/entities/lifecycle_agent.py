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
from app.models.entity_models import LifecycleTransitionRecommendation

logger = logging.getLogger(__name__)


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
        response_model=LifecycleTransitionRecommendation,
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
        
        # Parse the structured response with robust error handling
        if isinstance(content, LifecycleTransitionRecommendation):
            result = content
        elif isinstance(content, dict):
            result = LifecycleTransitionRecommendation(**content)
        else:
            # Validate content before JSON parsing
            if not content or content.strip() == "":
                logger.warning(f"[LIFECYCLE] Empty response for entity '{entity.name}', using default stage")
                return LifecycleStage.embryo  # STRUCTURAL FIX: Use default stage instead of current
            
            # Use robust JSON parsing with multiple fallback strategies
            result = _parse_lifecycle_response(content, entity.name)
            if result is None:
                logger.warning(f"[LIFECYCLE] All parsing attempts failed for entity '{entity.name}', using default stage")
                return LifecycleStage.embryo  # STRUCTURAL FIX: Use default stage instead of current
        
        recommended_stage = result.recommended_stage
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
        # STRUCTURAL FIX: Use default stage instead of current stage for better reliability
        logger.warning(f"[LIFECYCLE] Using default stage 'embryo' for entity '{entity.name}' due to error")
        return LifecycleStage.embryo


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


def _parse_lifecycle_response(content: str, entity_name: str) -> Optional[LifecycleTransitionRecommendation]:
    """
    Parse LifecycleTransitionRecommendation from JSON string with robust error handling.
    
    Args:
        content: JSON string content
        entity_name: Name of the entity for logging
        
    Returns:
        LifecycleTransitionRecommendation object or None if parsing fails
    """
    import json
    import re
    
    # Clean and validate content
    content = content.strip()
    if not content:
        logger.warning(f"[LIFECYCLE] Empty content for entity '{entity_name}'")
        return None
    
    # Try direct JSON parsing first
    try:
        parsed = json.loads(content)
        result = LifecycleTransitionRecommendation(**parsed)
        logger.debug(f"[LIFECYCLE] Parsed JSON for entity '{entity_name}': {result.recommended_stage}")
        return result
    except json.JSONDecodeError as json_error:
        logger.warning(f"[LIFECYCLE] Direct JSON parsing failed for entity '{entity_name}': {json_error}")
    except Exception as e:
        logger.warning(f"[LIFECYCLE] LifecycleTransitionRecommendation creation failed for entity '{entity_name}': {e}")
    
    # Try to extract JSON from markdown code blocks
    try:
        json_blocks = re.findall(r'```json\s*(.*?)\s*```', content, re.DOTALL)
        if json_blocks:
            json_str = json_blocks[0].strip()
            parsed = json.loads(json_str)
            result = LifecycleTransitionRecommendation(**parsed)
            logger.debug(f"[LIFECYCLE] Parsed JSON from code block for entity '{entity_name}': {result.recommended_stage}")
            return result
    except (json.JSONDecodeError, Exception) as e:
        logger.warning(f"[LIFECYCLE] Code block JSON parsing failed for entity '{entity_name}': {e}")
    
    # Try to find JSON object boundaries
    try:
        json_start = content.find('{')
        json_end = content.rfind('}') + 1
        
        if json_start >= 0 and json_end > json_start:
            json_str = content[json_start:json_end]
            parsed = json.loads(json_str)
            result = LifecycleTransitionRecommendation(**parsed)
            logger.debug(f"[LIFECYCLE] Parsed JSON from boundaries for entity '{entity_name}': {result.recommended_stage}")
            return result
    except (json.JSONDecodeError, Exception) as e:
        logger.warning(f"[LIFECYCLE] Boundary JSON parsing failed for entity '{entity_name}': {e}")
    
    # Try to clean malformed JSON (fix common issues)
    try:
        cleaned_content = _clean_malformed_json(content)
        if cleaned_content != content:
            parsed = json.loads(cleaned_content)
            result = LifecycleTransitionRecommendation(**parsed)
            logger.debug(f"[LIFECYCLE] Parsed cleaned JSON for entity '{entity_name}': {result.recommended_stage}")
            return result
    except (json.JSONDecodeError, Exception) as e:
        logger.warning(f"[LIFECYCLE] Cleaned JSON parsing failed for entity '{entity_name}': {e}")
    
    # All parsing attempts failed - log detailed error
    logger.error(f"[LIFECYCLE] All JSON parsing attempts failed for entity '{entity_name}'")
    logger.error(f"[LIFECYCLE] Content length: {len(content)} chars")
    logger.error(f"[LIFECYCLE] Content preview: {content[:200]}...")
    if len(content) > 200:
        logger.error(f"[LIFECYCLE] Content end: ...{content[-200:]}")
    
    return None


def _clean_malformed_json(content: str) -> str:
    """
    Clean common JSON malformation issues for lifecycle responses.
    
    Args:
        content: Potentially malformed JSON string
        
    Returns:
        Cleaned JSON string
    """
    import re
    
    # Remove any text before the first {
    json_start = content.find('{')
    if json_start > 0:
        content = content[json_start:]
    
    # Remove any text after the last }
    json_end = content.rfind('}')
    if json_end >= 0 and json_end < len(content) - 1:
        content = content[:json_end + 1]
    
    # Fix unterminated strings (common issue)
    # Count quotes and fix if odd number
    quote_count = content.count('"')
    if quote_count % 2 == 1:
        # Find the last unescaped quote and add a closing quote
        last_quote_pos = content.rfind('"')
        if last_quote_pos >= 0:
            # Check if it's escaped
            if last_quote_pos == 0 or content[last_quote_pos - 1] != '\\':
                content = content[:last_quote_pos + 1] + '"'
    
    # Fix trailing commas before closing braces/brackets
    content = re.sub(r',(\s*[}\]])', r'\1', content)
    
    # Fix missing commas between object properties
    content = re.sub(r'"\s*\n\s*"', r'",\n"', content)
    
    return content
