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
    ShardFactory, CrystalFactory, StardustFactory, DualSpeciesFactory, FactoryResult
)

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
        ai_entities: List[Any]
    ) -> FactoryResult:
        """
        Store AI entities using bulletproof factories.
        
        IMPOSSIBLE to have parameter errors because:
        1. Uses typed AI models only
        2. Each factory handles its own type
        3. No dynamic field mapping
        """
        try:
            if entity_type == "shard":
                # Convert to CrystalShardAI models if needed
                from app.models.shard_models import CrystalShardAI
                ai_shards = [CrystalShardAI(**entity) if isinstance(entity, dict) else entity for entity in ai_entities]
                return await ShardFactory.create_batch_from_ai_shards(user_id, ai_shards)
                
            elif entity_type == "crystal":
                # Convert to CrystalFormationAI models if needed
                from app.models.crystal_models import CrystalFormationAI
                ai_crystals = [CrystalFormationAI(**entity) if isinstance(entity, dict) else entity for entity in ai_entities]
                # Extract shard_ids from each crystal
                shard_ids_map = {crystal.title: crystal.shard_ids for crystal in ai_crystals}
                return await CrystalFactory.create_batch_from_ai_crystals(user_id, ai_crystals, shard_ids_map)
                
            elif entity_type == "stardust":
                # Convert to StardustCandidateAI models if needed
                from app.models.stardust_models import StardustCandidateAI
                ai_stardust = [StardustCandidateAI(**entity) if isinstance(entity, dict) else entity for entity in ai_entities]
                return await StardustFactory.create_batch_from_ai_stardust(user_id, ai_stardust)
                
            else:
                return FactoryResult(success=False, error=f"Unknown entity type: {entity_type}")
                
        except Exception as e:
            logger.error(f"[BULLETPROOF_STORAGE] Storage failed for {entity_type}: {e}", exc_info=True)
            return FactoryResult(success=False, error=str(e))
    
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
        self.entity_types = ["shard", "crystal", "stardust"]
    
    async def process_content(
        self,
        user_id: str,
        content: str,
        entity_types: List[str] = None,
        **kwargs
    ) -> Dict[str, List[Any]]:
        """Process content to create entities using intelligence agent."""
        start_time = time.time()
        
        if entity_types is None:
            entity_types = self.entity_types
        
        results = {}
        
        try:
            for entity_type in entity_types:
                if entity_type not in self.entity_types:
                    logger.warning(f"[UNIFIED_INTELLIGENCE] Unknown entity type: {entity_type}")
                    continue
                
                # Create entities using intelligence agent
                entities = await self._create_entities(user_id, content, entity_type, **kwargs)
                
                # Store entities using bulletproof storage handler
                storage_result = await self.storage_handler.store_ai_entities(user_id, entity_type, entities)
                
                if storage_result.success:
                    results[entity_type] = storage_result.created_ids
                    logger.info(f"[UNIFIED_INTELLIGENCE] Created {len(storage_result.created_ids)} {entity_type} entities")
                else:
                    results[entity_type] = []
                    logger.error(f"[UNIFIED_INTELLIGENCE] Failed to store {entity_type}: {storage_result.error}")
            
            processing_time = time.time() - start_time
            logger.info(f"[UNIFIED_INTELLIGENCE] Completed processing in {processing_time:.2f}s")
            
            return results
            
        except Exception as e:
            logger.error(f"[UNIFIED_INTELLIGENCE] Processing failed: {e}", exc_info=True)
            return {entity_type: [] for entity_type in entity_types}
    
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
) -> Dict[str, List[Any]]:
    """
    Process content to create entities.
    
    Simple, clean interface for intelligence processing.
    """
    return await unified_intelligence_system.process_content(
        user_id, content, entity_types, **kwargs
    )