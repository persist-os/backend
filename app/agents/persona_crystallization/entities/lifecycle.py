"""
Lifecycle Manager - Agent-based stage evolution for intelligence entities

Uses proper agent factory pattern for intelligent lifecycle stage determination.
The agent considers entity evidence, context, and patterns to determine optimal stage.
"""

import logging
from typing import Optional, Dict, Any
from .base import IntelligenceEntity, LifecycleStage
from .lifecycle_agent import determine_entity_stage, batch_determine_stages

logger = logging.getLogger(__name__)


class LifecycleManager:
    """
    Agent-based lifecycle stage evolution for all intelligence entities.
    
    Intelligently determines lifecycle stages based on:
    - Evidence strength and count
    - Confidence level
    - Current stage and progression history
    - Entity type (crystal vs stardust)
    """
    
    def __init__(self):
        self.stage_cache: Dict[str, LifecycleStage] = {}
    
    async def determine_stage(
        self,
        entity: IntelligenceEntity,
        user_id: str,
        additional_context: Optional[Dict[str, Any]] = None
    ) -> LifecycleStage:
        """
        Use lifecycle agent to determine optimal lifecycle stage for entity.
        
        Args:
            entity: Entity to evaluate
            user_id: User identifier for agent context
            additional_context: Extra context (e.g., "just absorbed 3 similar entities")
        
        Returns:
            Recommended lifecycle stage
        """
        # Check cache (stage determination expensive, cache by entity state)
        cache_key = self._cache_key(entity)
        if cache_key in self.stage_cache:
            return self.stage_cache[cache_key]
        
        # Use lifecycle agent for stage determination
        try:
            recommended_stage = await determine_entity_stage(
                user_id=user_id,
                entity=entity,
                additional_context=additional_context
            )
            
            # Cache decision
            self.stage_cache[cache_key] = recommended_stage
            return recommended_stage
            
        except Exception as e:
            logger.error(f"[LIFECYCLE] Error determining stage: {str(e)}", exc_info=True)
            # Fallback: keep current stage
            return entity.lifecycle_stage
    
    async def batch_determine_stages(
        self,
        entities: list[IntelligenceEntity],
        user_id: str
    ) -> Dict[str, LifecycleStage]:
        """
        Determine stages for multiple entities in batch (more efficient).
        
        Args:
            entities: List of entities to evaluate
            user_id: User identifier for agent context
        
        Returns:
            Dict mapping entity_id to recommended stage
        """
        return await batch_determine_stages(user_id, entities)
    
    def _cache_key(self, entity: IntelligenceEntity) -> str:
        """Generate cache key based on entity state."""
        return f"{entity.entity_id}:{entity.confidence:.2f}:{entity.source_count}:{entity.lifecycle_stage}"

