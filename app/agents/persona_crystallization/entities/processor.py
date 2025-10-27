"""
Entity Processor - Unified processing pipeline for intelligence entities

Handles the complete lifecycle for both crystals and stardust:
1. Detection/formation from sources
2. Consolidation with existing entities
3. Lifecycle stage evolution
4. Storage persistence

Provides consistent processing patterns across all entity types.
"""

import logging
from typing import List, Dict, Any, Optional
from .base import IntelligenceEntity, LifecycleStage
from .consolidation import ConsolidationEngine
from .lifecycle import LifecycleManager
from .storage import EntityStorage, get_storage_for_entity_type

logger = logging.getLogger(__name__)


class EntityProcessor:
    """
    Unified processor for all intelligence entities.
    
    Orchestrates the complete flow:
    - Consolidation (merge duplicates)
    - Lifecycle evolution (stage transitions)
    - Storage (persist changes)
    
    Works for both crystals and stardust with same pipeline.
    """
    
    def __init__(
        self,
        entity_type: str,
        consolidation_engine: Optional[ConsolidationEngine] = None,
        lifecycle_manager: Optional[LifecycleManager] = None,
        storage: Optional[EntityStorage] = None
    ):
        """
        Initialize processor for specific entity type.
        
        Args:
            entity_type: "crystal" or "stardust"
            consolidation_engine: Optional custom consolidation engine
            lifecycle_manager: Optional custom lifecycle manager
            storage: Optional custom storage implementation
        """
        self.entity_type = entity_type
        self.consolidation_engine = consolidation_engine or ConsolidationEngine()
        self.lifecycle_manager = lifecycle_manager or LifecycleManager()
        self.storage = storage or get_storage_for_entity_type(entity_type)
    
    async def process_batch(
        self,
        user_id: str,
        candidates: List[IntelligenceEntity],
        check_consolidation: bool = True,
        evolve_lifecycle: bool = True
    ) -> Dict[str, Any]:
        """
        Process batch of entity candidates through complete pipeline.
        
        Pipeline:
        1. Fetch existing entities for user
        2. Consolidate candidates with existing (if enabled)
        3. Evolve lifecycle stages (if enabled)
        4. Persist changes (create new, update existing)
        
        Args:
            user_id: User ID
            candidates: New entity candidates to process
            check_consolidation: Whether to consolidate with existing entities
            evolve_lifecycle: Whether to evolve lifecycle stages
        
        Returns:
            {
                "created_ids": List[str],         # IDs of newly created entities
                "updated_ids": List[str],         # IDs of updated entities
                "created_count": int,
                "updated_count": int,
                "consolidation_rate": float,      # % of candidates consolidated
                "stage_transitions": Dict[str, str]  # entity_id -> new_stage
            }
        """
        logger.info(f"[PROCESSOR] Processing {len(candidates)} {self.entity_type} candidates for user {user_id}")
        
        # Step 1: Fetch existing entities
        existing_dicts = await self.storage.list(user_id)
        existing_entities = [self._dict_to_entity(d) for d in existing_dicts]
        
        logger.info(f"[PROCESSOR] Found {len(existing_entities)} existing {self.entity_type}s")
        
        # Step 2: Consolidation (if enabled)
        if check_consolidation and existing_entities:
            consolidation_result = await self.consolidation_engine.consolidate_batch(
                user_id,
                candidates,
                existing_entities
            )
            
            to_create = consolidation_result["created"]
            to_update = consolidation_result["updated"]
            consolidation_rate = consolidation_result["consolidation_rate"]
        else:
            to_create = candidates
            to_update = []
            consolidation_rate = 0.0
        
        logger.info(f"[PROCESSOR] After consolidation: {len(to_create)} to create, {len(to_update)} to update")
        
        # Step 3: Lifecycle evolution (if enabled)
        stage_transitions = {}
        if evolve_lifecycle:
            for entity in to_create + to_update:
                old_stage = entity.lifecycle_stage
                new_stage = await self.lifecycle_manager.determine_stage(entity, user_id)
                
                if new_stage != old_stage:
                    entity.lifecycle_stage = new_stage
                    stage_transitions[entity.entity_id] = f"{old_stage} → {new_stage}"
        
        logger.info(f"[PROCESSOR] Lifecycle transitions: {len(stage_transitions)}")
        
        # Step 4: Persist changes
        created_ids = []
        updated_ids = []
        
        # Create new entities
        if to_create:
            try:
                created_ids = await self.storage.batch_create(to_create)
                logger.info(f"[PROCESSOR] Created {len(created_ids)} {self.entity_type}s")
                
                # CRITICAL: Update the entity objects with their new Convex IDs
                # This ensures embedding generation can use the correct ID
                for i, entity in enumerate(to_create):
                    if i < len(created_ids) and created_ids[i]:
                        entity.convex_id = created_ids[i]
                        logger.debug(f"[PROCESSOR] Updated entity '{entity.name}' with convex_id: {created_ids[i]}")
                    else:
                        logger.warning(f"[PROCESSOR] No convex_id returned for entity '{entity.name}' at index {i}")
                        
            except Exception as e:
                logger.error(f"[PROCESSOR] Error creating entities: {str(e)}", exc_info=True)
        
        # Update existing entities
        for entity in to_update:
            if entity.convex_id:
                try:
                    success = await self.storage.update(
                        entity.convex_id,
                        entity.to_dict()
                    )
                    if success:
                        updated_ids.append(entity.convex_id)
                except Exception as e:
                    logger.error(f"[PROCESSOR] Error updating entity '{entity.name}': {str(e)}", exc_info=True)
        
        logger.info(f"[PROCESSOR] Updated {len(updated_ids)} {self.entity_type}s")
        
        # Return summary with updated entities
        return {
            "created_ids": created_ids,
            "updated_ids": updated_ids,
            "created_count": len(created_ids),
            "updated_count": len(updated_ids),
            "consolidation_rate": consolidation_rate,
            "stage_transitions": stage_transitions,
            "entity_type": self.entity_type,
            "created_entities": to_create,  # Return entities with convex_id set
            "updated_entities": to_update    # Return entities with convex_id set
        }
    
    async def process_single(
        self,
        user_id: str,
        candidate: IntelligenceEntity,
        check_consolidation: bool = True,
        evolve_lifecycle: bool = True
    ) -> Dict[str, Any]:
        """
        Process single entity candidate.
        
        Convenience wrapper around process_batch for single entities.
        """
        result = await self.process_batch(
            user_id,
            [candidate],
            check_consolidation=check_consolidation,
            evolve_lifecycle=evolve_lifecycle
        )
        
        return {
            **result,
            "created_id": result["created_ids"][0] if result["created_ids"] else None,
            "updated_id": result["updated_ids"][0] if result["updated_ids"] else None,
        }
    
    def _dict_to_entity(self, d: Dict[str, Any]) -> IntelligenceEntity:
        """
        Convert storage dict to entity instance.
        
        Uses entity-specific from_dict methods.
        """
        if self.entity_type == "crystal":
            from app.models.crystal_models import Crystal
            return Crystal.from_dict(d)
        elif self.entity_type == "stardust":
            from .stardust_entity import StardustEntity
            return StardustEntity.from_dict(d)
        else:
            raise ValueError(f"Unknown entity type: {self.entity_type}")

