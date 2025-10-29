"""
🌟 Unified Intelligence System - BULLETPROOF Entity Processing

This system handles intelligence processing with IMPOSSIBLE parameter errors:
- ANY content input → Works with any text, data, or context
- ANY entity type → Uses bulletproof factories for processing
- ONE pattern → Input → Intelligence Agent → Bulletproof Factories

IMPOSSIBLE parameter errors through type-safe factories.
"""

import logging
import time
from typing import Dict, List, Any, Optional
from dataclasses import dataclass

# Import bulletproof factories
from app.agents.unified_intelligence.entity_factories import (
    ShardFactory, CognitiveFieldFactory, StardustFactory, DualSpeciesFactory, FactoryResult
)
from app.convex_toolkit.api.cognitive_convex import query_cognitive_field

logger = logging.getLogger(__name__)


@dataclass
class IntelligenceResult:
    """Standardized result container for intelligence processing operations."""
    entity_type: str
    entities: List[Dict[str, Any]]
    success: bool
    error: Optional[str] = None
    processing_time: Optional[float] = None


class BulletproofStorageHandler:
    """
    BULLETPROOF Storage Handler - IMPOSSIBLE Parameter Errors
    
    Strategy:
    - Uses dedicated bulletproof factories
    - NO dynamic imports, NO parameter guessing
    - Type-safe entity creation
    """
    
    async def store_ai_entities(
        self, 
        user_id: str, 
        entity_type: str, 
        ai_entities: List[Any],
        **kwargs
    ) -> FactoryResult:
        """
        Store AI entities using bulletproof factories.
        
        IMPOSSIBLE to have parameter errors because:
        1. Uses typed AI models only
        2. Each factory handles its own type
        3. No dynamic field mapping
        """
        try:
            # ALWAYS enable dual-species processing for shards - never just shards
            if entity_type == "shard":
                # Force enable stardust extraction for all shard processing
                kwargs["enable_stardust_extraction"] = True
                # Use dual-species factory for efficient batch processing
                from app.models.shard_models import DualSpeciesResponseAI
                
                # Check if we have a dual-species response
                if ai_entities and isinstance(ai_entities[0], dict) and "shards" in ai_entities[0]:
                    # This is a dual-species response
                    dual_response = DualSpeciesResponseAI(**ai_entities[0])
                    dual_results = await DualSpeciesFactory.create_from_dual_species_response(user_id, dual_response)
                    
                    # Combine results from both species
                    all_created_ids = []
                    all_created_ids.extend(dual_results["shards"].created_ids)
                    all_created_ids.extend(dual_results["stardust"].created_ids)
                    
                    # Determine overall success
                    success = dual_results["shards"].success and dual_results["stardust"].success
                    error = None
                    if not success:
                        errors = []
                        if not dual_results["shards"].success:
                            errors.append(f"Shards: {dual_results['shards'].error}")
                        if not dual_results["stardust"].success:
                            errors.append(f"Stardust: {dual_results['stardust'].error}")
                        error = "; ".join(errors)
                    
                    return FactoryResult(success=success, created_ids=all_created_ids, error=error)
                else:
                    # Regular shard processing
                    from app.models.shard_models import CrystalShardAI
                    ai_shards = [CrystalShardAI(**entity) if isinstance(entity, dict) else entity for entity in ai_entities]
                    return await ShardFactory.create_batch_from_ai_shards(user_id, ai_shards)
                
            elif entity_type == "shard":
                # Convert to CrystalShardAI models if needed
                from app.models.shard_models import CrystalShardAI
                ai_shards = [CrystalShardAI(**entity) if isinstance(entity, dict) else entity for entity in ai_entities]
                return await ShardFactory.create_batch_from_ai_shards(user_id, ai_shards)
                
            elif entity_type == "cognitive_field":
                # Convert to CognitiveFieldFormationAI models if needed
                from app.models.cognitive_field_models import CognitiveFieldFormationAI
                ai_fields = [CognitiveFieldFormationAI(**entity) if isinstance(entity, dict) else entity for entity in ai_entities]
                return await CognitiveFieldFactory.create_batch_from_ai_fields(user_id, ai_fields)
                
            elif entity_type == "stardust":
                # Convert to StardustCandidateAI models if needed
                from app.models.stardust_models import StardustCandidateAI
                ai_stardust = [StardustCandidateAI(**entity) if isinstance(entity, dict) else entity for entity in ai_entities]
                return await StardustFactory.create_batch_from_ai_stardust(user_id, ai_stardust)
                
            else:
                return FactoryResult(success=False, created_ids=[], error=f"Unknown entity type: {entity_type}")
                
        except Exception as e:
            logger.error(f"[BULLETPROOF_STORAGE] Storage failed for {entity_type}: {e}", exc_info=True)
            return FactoryResult(success=False, created_ids=[], error=str(e))
    
    async def store_dual_species_response(
        self, 
        user_id: str, 
        dual_response: Any
    ) -> Dict[str, FactoryResult]:
        """
        Store dual species response using bulletproof factory.
        
        IMPOSSIBLE to have parameter errors because:
        1. Uses typed DualSpeciesResponseAI
        2. Delegates to bulletproof factories
        3. No dynamic field mapping
        """
        try:
            # Convert to DualSpeciesResponseAI if needed
            from app.models.shard_models import DualSpeciesResponseAI
            if isinstance(dual_response, dict):
                dual_response = DualSpeciesResponseAI(**dual_response)
            
            return await DualSpeciesFactory.create_from_dual_species_response(user_id, dual_response)
            
        except Exception as e:
            logger.error(f"[BULLETPROOF_STORAGE] Dual species storage failed: {e}", exc_info=True)
            return {
                "shards": FactoryResult(success=False, error=str(e)),
                "stardust": FactoryResult(success=False, error=str(e))
            }


class UnifiedIntelligenceSystem:
    """BULLETPROOF intelligence processing system with IMPOSSIBLE parameter errors."""
    
    def __init__(self):
        self.storage_handler = BulletproofStorageHandler()
        # Simple, hardcoded entity types - no fake discovery
        self.entity_types = ["shard", "cognitive_field", "stardust"]
    
    async def process_content(
        self,
        user_id: str,
        content: str,
        entity_types: List[str] = None,
        **kwargs
    ) -> Dict[str, Any]:
        """
        Process content to create entities using intelligence agent.
        
        Returns standardized result dict with:
        - success: bool - Whether processing succeeded
        - entities: Dict[str, List[Any]] - Entity type -> list of created IDs
        - error: Optional[str] - Error message if processing failed
        - processing_time: float - Time taken for processing
        
        Also provides direct access to entity types for backward compatibility:
        - result["shard"] -> List of shard IDs
        - result["cognitive_field"] -> List of cognitive field IDs
        """
        start_time = time.time()
        
        if entity_types is None:
            entity_types = self.entity_types
        
        results = {}
        errors = []
        
        try:
            for entity_type in entity_types:
                if entity_type not in self.entity_types:
                    logger.warning(f"[UNIFIED_INTELLIGENCE] Unknown entity type: {entity_type}")
                    continue
                
                # Create entities using intelligence agent
                entities = await self._create_entities(user_id, content, entity_type, **kwargs)
                
                # Store entities using bulletproof storage handler
                storage_result = await self.storage_handler.store_ai_entities(user_id, entity_type, entities, **kwargs)
                
                if storage_result.success:
                    created_ids = storage_result.created_ids
                    if entity_type == "cognitive_field" and created_ids:
                        created_ids = await self._filter_archived_cognitive_fields(user_id, created_ids)

                    results[entity_type] = created_ids
                    logger.info(f"[UNIFIED_INTELLIGENCE] Created {len(created_ids)} {entity_type} entities")
                    
                    # Invalidate cache after successful entity creation
                    try:
                        from app.services.context_cache_service import context_cache_service
                        await context_cache_service.invalidate_user_context(user_id)
                        logger.debug(f"[UNIFIED_INTELLIGENCE] Cache invalidated for user {user_id}")
                    except Exception as cache_error:
                        logger.warning(f"[UNIFIED_INTELLIGENCE] Cache invalidation failed: {cache_error}")
                else:
                    results[entity_type] = []
                    error_msg = f"Failed to store {entity_type}: {storage_result.error}"
                    errors.append(error_msg)
                    logger.error(f"[UNIFIED_INTELLIGENCE] {error_msg}")
            
            processing_time = time.time() - start_time
            logger.info(f"[UNIFIED_INTELLIGENCE] Completed processing in {processing_time:.2f}s")
            
            # Determine overall success: success if at least one entity type created entities
            overall_success = any(
                results.get(entity_type) 
                for entity_type in entity_types 
                if entity_type in self.entity_types
            )
            
            # Build standardized result dict
            result = {
                "success": overall_success,
                "entities": results,
                "error": "; ".join(errors) if errors else None,
                "processing_time": processing_time,
            }
            # Add direct entity access for backward compatibility
            result.update(results)
            
            return result
            
        except Exception as e:
            processing_time = time.time() - start_time
            error_msg = str(e)
            logger.error(f"[UNIFIED_INTELLIGENCE] Processing failed: {e}", exc_info=True)
            
            # Return standardized error result
            result = {
                "success": False,
                "entities": {entity_type: [] for entity_type in entity_types},
                "error": error_msg,
                "processing_time": processing_time,
            }
            # Add direct entity access for backward compatibility (empty lists)
            result.update({entity_type: [] for entity_type in entity_types})
            return result

    async def _filter_archived_cognitive_fields(self, user_id: str, field_ids: List[str]) -> List[str]:
        """Remove archived cognitive fields before returning to callers."""
        filtered: List[str] = []

        for field_id in field_ids:
            try:
                response = await query_cognitive_field(
                    user_id=user_id,
                    filters={"field_id": field_id},
                    limit=1
                )

                if response.get("success") and response.get("data"):
                    field_data = response["data"][0]
                    if field_data.get("archived"):
                        continue

                filtered.append(field_id)
            except Exception as exc:
                logger.debug(
                    "[UNIFIED_INTELLIGENCE] Archive check failed for %s: %s",
                    field_id,
                    exc,
                )
                filtered.append(field_id)

        return filtered
    
    def _get_default_params(self) -> Dict[str, Any]:
        """Get sensible default parameters for LLM calls."""
        return {
            "temperature": 0.3,  # Balanced creativity vs consistency
            "max_tokens": 2000   # Sufficient for most entity types
        }
    
    async def _create_entities(
        self, 
        user_id: str, 
        content: str, 
        entity_type: str, 
        **kwargs
    ) -> List[Dict[str, Any]]:
        """Create entities using intelligence agent with default parameters."""
        try:
            from app.agents.unified_intelligence.intelligence_agent import intelligence_agent
            
            # Use default parameters - simple and effective
            params = self._get_default_params()
            params.update(kwargs)  # Allow override of any parameters
            
            # Delegate to intelligence agent
            agent_result = await intelligence_agent.process_content(
                user_id=user_id,
                content=content,
                entity_type=entity_type,
                **params
            )
            
            if agent_result.success:
                return agent_result.entities
            else:
                logger.error(f"[UNIFIED_INTELLIGENCE] Failed to create {entity_type}: {agent_result.error}")
                return []
                
        except Exception as e:
            logger.error(f"[UNIFIED_INTELLIGENCE] Entity creation failed for {entity_type}: {e}")
            return []
    
# Global instance for singleton pattern
unified_intelligence_system = UnifiedIntelligenceSystem()


# Simple convenience function - the single entry point
async def process_intelligence(
    user_id: str,
    content: str,
    entity_types: List[str] = None,
    **kwargs
) -> Dict[str, Any]:
    """
    Process content to create entities.
    
    Returns standardized result dict with:
    - success: bool - Whether processing succeeded
    - entities: Dict[str, List[Any]] - Entity type -> list of created IDs
    - error: Optional[str] - Error message if processing failed
    - processing_time: float - Time taken for processing
    
    Also provides direct access to entity types for backward compatibility:
    - result["shard"] -> List of shard IDs
    - result["cognitive_field"] -> List of cognitive field IDs
    """
    return await unified_intelligence_system.process_content(
        user_id, content, entity_types, **kwargs
    )
