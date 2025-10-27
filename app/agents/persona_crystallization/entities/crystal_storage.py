"""
Crystal Storage - Entity-specific storage operations for crystals

Handles all crystal-specific storage logic including embedding generation,
shard relationships, and lifecycle management.
"""

import logging
from typing import List, Optional, Dict, Any
from .base import IntelligenceEntity
from .storage import EntityStorage

logger = logging.getLogger(__name__)


class CrystalStorage(EntityStorage):
    """Storage implementation for crystals using existing crystal_convex toolkit."""
    
    async def create(self, entity: IntelligenceEntity) -> str:
        """Create crystal with shard relationships."""
        from app.convex_toolkit.api.crystal_convex import create_crystal
        from app.convex_toolkit.convex_response_handler import unwrap_convex_id
        
        entity_dict = entity.to_dict()
        entity_dict["userId"] = entity.user_id
        
        # Extract shardIds from entity data
        shard_ids = entity_dict.pop("shardIds", [])
        
        response = await create_crystal(
            crystal_data=entity_dict,
            shard_ids=shard_ids
        )
        
        convex_id = unwrap_convex_id(response, context="crystal_creation")
        
        if convex_id:
            return convex_id
        else:
            raise Exception(f"Failed to create crystal: {response.error or 'Unknown error'}")
    
    async def update(self, entity_id: str, updates: Dict[str, Any]) -> bool:
        """Update crystal fields."""
        from app.convex_toolkit.api.crystal_convex import update_crystal
        
        response = await update_crystal(
            crystal_id=entity_id,
            crystal_data=updates
        )
        
        return response.success
    
    async def get(self, entity_id: str) -> Optional[Dict[str, Any]]:
        """Get crystal by ID."""
        from app.convex_toolkit.api.crystal_convex import get_crystals
        
        # Get crystal by ID using filters
        response = await get_crystals(
            user_id="",  # This might need to be fixed - we need the actual user_id
            filters={"id": entity_id}
        )
        
        if response.success and response.data:
            data = response.data
            if isinstance(data, list) and len(data) > 0:
                return data[0]
            elif isinstance(data, dict):
                return data
        
        return None
    
    async def list(self, user_id: str, filters: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
        """List crystals for user with optional filters."""
        from app.convex_toolkit.api.crystal_convex import get_crystals
        
        result = await get_crystals(user_id, limit=filters.get("limit", 1000) if filters else 1000)
        
        if result.success:
            return result.data or []
        return []
    
    async def batch_create(self, entities: List[IntelligenceEntity]) -> List[str]:
        """Create crystals using individual operations for atomicity."""
        if not entities:
            return []
        
        try:
            # Create crystals individually (batch operations removed)
            from app.convex_toolkit.api.crystal_convex import create_crystal
            from app.convex_toolkit.convex_response_handler import unwrap_convex_id
            
            # Create each crystal individually
            created_ids = []
            for entity in entities:
                entity_dict = entity.to_dict()
                entity_dict["userId"] = entity.user_id
                
                # Extract shardIds from entity data
                shard_ids = entity_dict.pop("shardIds", [])
                
                response = await create_crystal(
                    crystal_data=entity_dict,
                    shard_ids=shard_ids
                )
                
                # CRITICAL: Extract the actual Convex ID from the response
                convex_id = unwrap_convex_id(response, context="crystal_batch_create")
                
                if convex_id:
                    created_ids.append(convex_id)
                    logger.debug(f"[CRYSTAL STORAGE] Created crystal '{entity.name}' with ID: {convex_id}")
                else:
                    logger.error(f"[CRYSTAL STORAGE] Failed to extract ID from response for crystal '{entity.name}': {response}")
                    created_ids.append(None)  # Keep index alignment
            
            batch_success = len([id for id in created_ids if id is not None]) == len(entities)
            
            if batch_success:
                logger.info(f"[CRYSTAL STORAGE] Successfully created {len(created_ids)} crystals")
                return created_ids
            else:
                logger.error(f"[CRYSTAL STORAGE] Batch create failed: {len([id for id in created_ids if id is not None])}/{len(entities)} created")
                return created_ids  # Return partial results
                
        except Exception as e:
            logger.error(f"[CRYSTAL STORAGE] Batch create error, falling back to individual creates: {str(e)}")
            # Fallback to individual creates if batch operation not available
            ids = []
            for entity in entities:
                try:
                    entity_id = await self.create(entity)
                    ids.append(entity_id)
                except Exception as individual_error:
                    logger.error(f"[CRYSTAL STORAGE] Failed to create crystal '{entity.name}': {str(individual_error)}")
                    ids.append(None)  # Keep index alignment
            return ids
    
    async def delete(self, entity_id: str) -> bool:
        """Delete crystal."""
        from app.convex_toolkit.api.crystal_convex import delete_crystal
        
        response = await delete_crystal(
            crystal_id=entity_id
        )
        
        return response.success
    
    async def batch_update(self, updates: List[Dict[str, Any]]) -> List[str]:
        """Batch update multiple crystals."""
        from app.convex_toolkit.api.crystal_convex import batch_update_crystals
        
        if not updates:
            return []
        
        response = await batch_update_crystals(updates)
        
        if response.success:
            return response.data or []
        else:
            logger.error(f"Batch update failed: {response.error}")
            return []
    
    async def batch_delete(self, crystal_ids: List[str]) -> Dict[str, Any]:
        """Batch delete multiple crystals."""
        from app.convex_toolkit.api.crystal_convex import batch_delete_crystals
        
        if not crystal_ids:
            return {"success": True, "data": {"deleted_count": 0}}
        
        response = await batch_delete_crystals(crystal_ids)
        
        if response.success:
            return response.data
        else:
            logger.error(f"Batch delete failed: {response.error}")
            return {"success": False, "error": response.error}
    
    async def promote_crystal(self, crystal_id: str, project_id: str, confidence_at_promotion: float) -> bool:
        """Promote crystal to project (if applicable)."""
        from app.convex_toolkit.api.crystal_convex import promote_crystal
        
        response = await promote_crystal(
            crystal_id=crystal_id,
            project_id=project_id,
            confidence_at_promotion=confidence_at_promotion
        )
        
        return response.success
    
    async def evolve_lifecycle(self, crystal_id: str, new_stage: str, health_delta: Optional[float] = None, energy_delta: Optional[float] = None) -> bool:
        """Evolve crystal lifecycle stage."""
        from app.convex_toolkit.api.crystal_convex import evolve_crystal_lifecycle
        
        response = await evolve_crystal_lifecycle(
            crystal_id=crystal_id,
            new_stage=new_stage,
            health_delta=health_delta,
            energy_delta=energy_delta
        )
        
        return response.success
