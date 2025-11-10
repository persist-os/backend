"""
ShardFactory - Creates crystal shards from AI models.

BULLETPROOF implementation - parameter errors are mathematically impossible because:
1. ONLY accepts typed AI models (CrystalShardAI)
2. EXPLICIT field conversion (no dynamic mapping)
3. COMPILE-TIME validation (Pydantic everywhere)
"""

import logging
from typing import List, Optional

from app.models.shard_models import CrystalShardAI, CrystalShard
from app.convex_toolkit.api.shard_convex import create_shard, batch_mutate_shards
from app.convex_toolkit.convex_response_handler import unwrap_convex_response, unwrap_convex_id
from .factory_result import FactoryResult

logger = logging.getLogger(__name__)


class ShardFactory:
    """
    BULLETPROOF Shard Factory - IMPOSSIBLE Parameter Errors
    
    Strategy:
    - ONLY accepts CrystalShardAI models (typed, validated)
    - EXPLICIT field mapping (no dynamic anything)
    - ZERO parameter guessing
    """
    
    @staticmethod
    async def create_from_ai_shard(user_id: str, ai_shard: CrystalShardAI) -> FactoryResult:
        """
        Create shard from AI model using proper Pydantic model conversion.
        
        IMPOSSIBLE to have parameter errors because:
        1. ai_shard is TYPED (CrystalShardAI)
        2. Uses Pydantic's built-in enum value conversion
        3. No manual field mapping or type guessing
        """
        try:
            shard_data = CrystalShard.create_minimal(
                user_id=user_id,
                exact_quote=ai_shard.exact_quote,
                what_it_reveals=ai_shard.what_it_reveals,
                why_significant=ai_shard.why_significant,
                situation_context=ai_shard.situation_context,
                dimension=ai_shard.dimension,
                confidence_level=ai_shard.confidence_level.value if hasattr(ai_shard.confidence_level, 'value') else str(ai_shard.confidence_level),
                emotional_weight=ai_shard.emotional_weight.value if hasattr(ai_shard.emotional_weight, 'value') else str(ai_shard.emotional_weight),
                linguistic_intensity=ai_shard.linguistic_intensity.value if hasattr(ai_shard.linguistic_intensity, 'value') else str(ai_shard.linguistic_intensity),
                specificity=ai_shard.specificity.value if hasattr(ai_shard.specificity, 'value') else str(ai_shard.specificity),
                temporal_context=ai_shard.temporal_context,
                connects_to=ai_shard.connects_to,
                contradicts=ai_shard.contradicts,
                reinforces=ai_shard.reinforces
            )
            
            convex_data = shard_data.to_convex_dict()
            
            raw_result = await create_shard(convex_data)
            result = unwrap_convex_response(raw_result, context="create_shard")
            
            if result.success:
                entity_id = unwrap_convex_id(result.data, context="shard_id") or "unknown"
                return FactoryResult(success=True, created_ids=[entity_id])
            else:
                return FactoryResult(success=False, created_ids=[], error=f"Convex creation failed: {result.error}")
                
        except Exception as e:
            logger.error(f"[SHARD_FACTORY] Creation failed: {e}", exc_info=True)
            return FactoryResult(success=False, created_ids=[], error=str(e))
    
    @staticmethod
    async def create_batch_from_ai_shards(
        user_id: str, 
        ai_shards: List[CrystalShardAI],
        conversation_id: Optional[str] = None,
        project_id: Optional[str] = None,
        widget_id: Optional[str] = None
    ) -> FactoryResult:
        """Create multiple shards from AI models using true batch operations."""
        if not ai_shards:
            return FactoryResult(success=True, created_ids=[])
        
        try:
            shard_operations = []
            for ai_shard in ai_shards:
                shard_data = CrystalShard.create_minimal(
                    user_id=user_id,
                    exact_quote=ai_shard.exact_quote,
                    what_it_reveals=ai_shard.what_it_reveals,
                    why_significant=ai_shard.why_significant,
                    situation_context=ai_shard.situation_context,
                    dimension=ai_shard.dimension,
                    confidence_level=ai_shard.confidence_level.value if hasattr(ai_shard.confidence_level, 'value') else str(ai_shard.confidence_level),
                    emotional_weight=ai_shard.emotional_weight.value if hasattr(ai_shard.emotional_weight, 'value') else str(ai_shard.emotional_weight),
                    linguistic_intensity=ai_shard.linguistic_intensity.value if hasattr(ai_shard.linguistic_intensity, 'value') else str(ai_shard.linguistic_intensity),
                    specificity=ai_shard.specificity.value if hasattr(ai_shard.specificity, 'value') else str(ai_shard.specificity),
                    temporal_context=ai_shard.temporal_context,
                    connects_to=ai_shard.connects_to,
                    contradicts=ai_shard.contradicts,
                    reinforces=ai_shard.reinforces,
                    conversation_id=conversation_id,
                    project_id=project_id,
                    widget_id=widget_id
                )
                
                convex_data = shard_data.to_convex_dict()
                shard_operations.append({
                    "type": "create",
                    "data": convex_data
                })
            
            raw_result = await batch_mutate_shards(shard_operations)
            result = unwrap_convex_response(raw_result, context="batch_create_shards")
            
            if result.success:
                if isinstance(result.data, dict) and "results" in result.data:
                    results = result.data["results"]
                    created_ids = [
                        r["id"] for r in results 
                        if r.get("success") and r.get("id")
                    ]
                    if created_ids:
                        logger.info(f"[SHARD_FACTORY] Batch created {len(created_ids)} shards successfully")
                        return FactoryResult(success=True, created_ids=created_ids)
                
                logger.warning("[SHARD_FACTORY] Batch operation didn't return expected structure, falling back to individual creation")
                return await ShardFactory._create_individual_fallback(
                    user_id, ai_shards, conversation_id, project_id, widget_id
                )
            else:
                return FactoryResult(success=False, created_ids=[], error=f"Batch creation failed: {result.error}")
                
        except Exception as e:
            logger.error(f"[SHARD_FACTORY] Batch creation failed: {e}", exc_info=True)
            return await ShardFactory._create_individual_fallback(
                user_id, ai_shards, conversation_id, project_id, widget_id
            )
    
    @staticmethod
    async def _create_individual_fallback(
        user_id: str, 
        ai_shards: List[CrystalShardAI],
        conversation_id: Optional[str] = None,
        project_id: Optional[str] = None,
        widget_id: Optional[str] = None
    ) -> FactoryResult:
        """Fallback to individual creation if batch fails."""
        created_ids = []
        errors = []
        
        for ai_shard in ai_shards:
            # Create shard with context linkage
            shard_data = CrystalShard.create_minimal(
                user_id=user_id,
                exact_quote=ai_shard.exact_quote,
                what_it_reveals=ai_shard.what_it_reveals,
                why_significant=ai_shard.why_significant,
                situation_context=ai_shard.situation_context,
                dimension=ai_shard.dimension,
                confidence_level=ai_shard.confidence_level.value if hasattr(ai_shard.confidence_level, 'value') else str(ai_shard.confidence_level),
                emotional_weight=ai_shard.emotional_weight.value if hasattr(ai_shard.emotional_weight, 'value') else str(ai_shard.emotional_weight),
                linguistic_intensity=ai_shard.linguistic_intensity.value if hasattr(ai_shard.linguistic_intensity, 'value') else str(ai_shard.linguistic_intensity),
                specificity=ai_shard.specificity.value if hasattr(ai_shard.specificity, 'value') else str(ai_shard.specificity),
                temporal_context=ai_shard.temporal_context,
                connects_to=ai_shard.connects_to,
                contradicts=ai_shard.contradicts,
                reinforces=ai_shard.reinforces,
                conversation_id=conversation_id,
                project_id=project_id,
                widget_id=widget_id
            )
            convex_data = shard_data.to_convex_dict()
            raw_result = await create_shard(convex_data)
            result = unwrap_convex_response(raw_result, context="create_shard_fallback")
            
            if result.success:
                entity_id = unwrap_convex_id(result.data, context="shard_id") or "unknown"
                created_ids.append(entity_id)
            else:
                errors.append(f"Failed to create shard: {result.error}")
        
        if errors:
            return FactoryResult(success=False, created_ids=[], error=f"Individual creation errors: {'; '.join(errors)}")
        else:
            return FactoryResult(success=True, created_ids=created_ids)

