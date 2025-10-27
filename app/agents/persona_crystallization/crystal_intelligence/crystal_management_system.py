"""
Crystal Management System (Refactored)

Orchestrates crystal lifecycle management using modular components:
- Database operations (crystal_database_operations.py)
- Formation tracking (crystal_formation_tracker.py)
- Calculations and scoring (crystal_calculator.py)
- Fallback handling (crystal_fallback_handler.py)
- Core processing (crystal_processor.py)
- Lifecycle management (crystal_lifecycle_manager.py)

This system ensures crystals evolve intelligently rather than proliferate endlessly.
"""

import logging
import time
from typing import List, Dict, Optional, Tuple

from app.models.crystal_models import Crystal
from app.models.shard_models import CrystalShard
from app.agents.persona_crystallization.crystal_formation.crystal_formation_tracker import formation_tracker
from app.agents.persona_crystallization.crystal_intelligence.crystal_lifecycle_manager import lifecycle_manager
from app.convex_toolkit.convex_response_handler import unwrap_convex_list
from app.models.crystal_models import Crystal
from app.convex_toolkit.api.crystal_convex import query_crystal
            

logger = logging.getLogger(__name__)

class CrystalManagementSystem:
    """Manages crystal lifecycle to prevent endless creation and ensure proper evolution."""
    
    def __init__(self):
        self.max_crystals_per_user = 20
        lifecycle_manager.max_crystals_per_user = self.max_crystals_per_user
        
    async def process_crystal_formation_with_management(
        self, 
        user_id: str, 
        new_crystals: List[Crystal],
        source_shards: List[CrystalShard],
        formation_run_id: Optional[str],
        embeddings_dict: Optional[Dict[str, List[float]]] = None
    ) -> Tuple[List[Crystal], Dict[str, any]]:
        """
        Process crystal formation using EntityProcessor for unified entity management.
        
        Pipeline:
        1. EntityProcessor handles consolidation, lifecycle evolution, and storage
        2. Formation tracking (crystal-specific)
        3. Embedding generation (crystal-specific) - reuses pre-computed embeddings if provided
        4. Cap enforcement (crystal-specific)
        
        CRITICAL: source_shards parameter contains ALL formation shards.
        Crystals arriving here ALREADY have correct cluster-specific shardIds set.
        embeddings_dict: Pre-computed embeddings to avoid redundant API calls.
        """
        try:
            processing_start_time = time.time()
            
            logger.info(f"[CRYSTAL MGMT] Processing {len(new_crystals)} crystals for user {user_id}")
            logger.info(f"  • Source shards: {len(source_shards)}")
            logger.info(f"  • Formation run ID: {formation_run_id}")
            
            # Step 1: Ensure formation run ID
            actual_run_id = await formation_tracker.ensure_formation_run(user_id, formation_run_id, {
                "crystal_count": len(new_crystals),
                "shard_count": len(source_shards)
            })
            
            logger.info(f"[CRYSTAL MGMT] Formation run ID: {actual_run_id}")
            
            # Step 2: Process crystals through EntityProcessor
            from app.agents.persona_crystallization.entities.processor import EntityProcessor
            processor = EntityProcessor(entity_type="crystal")
            
            result = await processor.process_batch(
                user_id=user_id,
                candidates=new_crystals,
                check_consolidation=True,
                evolve_lifecycle=True
            )
            
            logger.info(f"[CRYSTAL MGMT] EntityProcessor results:")
            logger.info(f"  • Created: {result['created_count']}")
            logger.info(f"  • Updated: {result['updated_count']}")
            logger.info(f"  • Consolidation rate: {result['consolidation_rate']:.2%}")
            logger.info(f"  • Stage transitions: {len(result['stage_transitions'])}")
            
            # Step 3: Use the updated entities directly from EntityProcessor
            processed_crystals = []
            
            # Use the entities that were updated with convex_id by EntityProcessor
            if result.get("created_entities"):
                logger.info(f"[CRYSTAL MGMT] Using {len(result['created_entities'])} created entities with convex_id set")
                for entity in result["created_entities"]:
                    if hasattr(entity, 'convex_id') and entity.convex_id:
                        processed_crystals.append(entity)
                        logger.debug(f"[CRYSTAL MGMT] Added created crystal '{entity.name}' with convex_id: {entity.convex_id}")
                    else:
                        logger.warning(f"[CRYSTAL MGMT] Created entity '{entity.name}' missing convex_id")
            
            if result.get("updated_entities"):
                logger.info(f"[CRYSTAL MGMT] Using {len(result['updated_entities'])} updated entities with convex_id set")
                for entity in result["updated_entities"]:
                    if hasattr(entity, 'convex_id') and entity.convex_id:
                        processed_crystals.append(entity)
                        logger.debug(f"[CRYSTAL MGMT] Added updated crystal '{entity.name}' with convex_id: {entity.convex_id}")
                    else:
                        logger.warning(f"[CRYSTAL MGMT] Updated entity '{entity.name}' missing convex_id")
            
            # Step 4: Generate embeddings (crystal-specific) - reuse pre-computed if available
            logger.info(f"[CRYSTAL MGMT] Generating embeddings for {len(processed_crystals)} crystals")
            embeddings_generated = 0
            embeddings_failed = 0
            
            for crystal in processed_crystals:
                try:
                    # Check if we have pre-computed embeddings for this crystal
                    crystal_embedding = None
                    if embeddings_dict and getattr(crystal, 'id', None) in embeddings_dict:
                        crystal_embedding = embeddings_dict[getattr(crystal, 'id', None)]
                        logger.debug(f"[CRYSTAL MGMT] Using pre-computed embedding for crystal '{crystal.name}'")
                    else:
                        logger.debug(f"[CRYSTAL MGMT] No pre-computed embedding for crystal '{crystal.name}', generating new one")
                    
                    from app.agents.persona_crystallization.crystal_formation.crystal_processor import save_crystal_with_embedding_only
                    success = await save_crystal_with_embedding_only(user_id, crystal, pre_computed_embedding=crystal_embedding)
                    if success:
                        embeddings_generated += 1
                    else:
                        embeddings_failed += 1
                except Exception as embed_error:
                    logger.warning(f"Embedding generation failed for '{crystal.name}': {str(embed_error)}")
                    embeddings_failed += 1
            
            logger.info(f"[CRYSTAL MGMT] Embeddings: {embeddings_generated} generated, {embeddings_failed} failed")

            # Step 6: Track formation completion
            processing_duration = time.time() - processing_start_time
            
            stats = {
                "crystals_created": result["created_count"],
                "crystals_updated": result["updated_count"],
                "consolidation_rate": result["consolidation_rate"],
                "evolution_events": len(result["stage_transitions"]),
                "embeddings_generated": embeddings_generated,
                "embeddings_failed": embeddings_failed,
                "processing_duration": processing_duration,
                "average_time_per_crystal": processing_duration / max(1, len(new_crystals)),
                "formation_run_id": actual_run_id
            }
            
            await formation_tracker.track_formation_event(user_id, actual_run_id, "crystal_processing_completed", stats)
            
            logger.info(f"[CRYSTAL MGMT] Complete: {result['created_count']} created, {result['updated_count']} updated in {processing_duration:.2f}s")
            
            return processed_crystals, stats
            
        except Exception as e:
            error_duration = time.time() - locals().get('processing_start_time', time.time())
            logger.error(f"[CRYSTAL MGMT] Processing failed: {str(e)}", exc_info=True)
            
            run_id_to_use = locals().get('actual_run_id', formation_run_id)
            await formation_tracker.track_formation_event(user_id, run_id_to_use, "crystal_processing_failed", {
                "error": str(e),
                "processing_duration": error_duration,
                "crystals_attempted": len(new_crystals),
                "source_shards": len(source_shards)
            })
            return [], {"error": str(e), "processing_duration": error_duration}


# Crystal management now uses EntityProcessor for unified entity processing.
# Domain-specific components:
# - formation_tracker.py: Formation run management 
# - lifecycle_manager.py: Cap enforcement and archival
# - EntityProcessor: Handles consolidation, lifecycle evolution, storage


# Global instance
crystal_management_system = CrystalManagementSystem()


# Convenience functions
async def process_crystals_with_management(
    user_id: str, 
    new_crystals: List[Crystal],
    source_shards: List[CrystalShard],
    formation_run_id: Optional[str],
    embeddings_dict: Optional[Dict[str, List[float]]] = None
) -> Tuple[List[Crystal], Dict[str, any]]:
    """Process crystals with proper management using vector search and modular components."""
    return await crystal_management_system.process_crystal_formation_with_management(
        user_id, new_crystals, source_shards, formation_run_id, embeddings_dict
    )