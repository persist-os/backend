"""
Entity Storage - Unified storage interface for all intelligence entities

Wraps Convex operations for both crystals and stardust with consistent interface.
Eliminates duplicate storage logic across entity types.
"""

import logging
from typing import List, Optional, Dict, Any
from abc import ABC, abstractmethod
from .base import IntelligenceEntity

logger = logging.getLogger(__name__)


class EntityStorage(ABC):
    """
    Abstract storage interface for intelligence entities.
    
    Provides unified CRUD operations that work for both crystals and stardust.
    Concrete implementations wrap specific Convex toolkit functions.
    """
    
    @abstractmethod
    async def create(self, entity: IntelligenceEntity) -> str:
        """Create entity in database. Returns Convex ID."""
        pass
    
    @abstractmethod
    async def update(self, entity_id: str, updates: Dict[str, Any]) -> bool:
        """Update entity fields. Returns success status."""
        pass
    
    @abstractmethod
    async def get(self, entity_id: str) -> Optional[Dict[str, Any]]:
        """Get entity by ID. Returns raw dict from Convex."""
        pass
    
    @abstractmethod
    async def list(self, user_id: str, filters: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
        """List entities for user with optional filters."""
        pass
    
    @abstractmethod
    async def batch_create(self, entities: List[IntelligenceEntity]) -> List[str]:
        """Create multiple entities. Returns list of Convex IDs."""
        pass
    
    @abstractmethod
    async def delete(self, entity_id: str) -> bool:
        """Delete entity. Returns success status."""
        pass


class CrystalStorage(EntityStorage):
    """Storage implementation for crystals using existing crystal_convex toolkit."""
    
    async def create(self, entity: IntelligenceEntity) -> str:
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
        from app.convex_toolkit.api.crystal_convex import update_crystal
        
        response = await update_crystal(
            crystal_id=entity_id,
            crystal_data=updates
        )
        
        return response.success
    
    async def get(self, entity_id: str) -> Optional[Dict[str, Any]]:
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
        from app.convex_toolkit.api.crystal_convex import get_crystals
        
        result = await get_crystals(user_id, limit=filters.get("limit", 1000) if filters else 1000)
        
        if result.success:
            return result.data or []
        return []
    
    async def batch_create(self, entities: List[IntelligenceEntity]) -> List[str]:
        """Create crystals using batch operation for atomicity."""
        if not entities:
            return []
        
        try:
            # Create crystals individually (batch operations removed)
            from app.convex_toolkit.api.crystal_convex import create_crystal
            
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
                if response.success:
                    created_ids.append(response.data.get("id") if response.data else None)
                else:
                    logger.error(f"Failed to create crystal: {response.error}")
            
            batch_success = len(created_ids) == len(entities)
            
            if batch_success:
                return created_ids
            else:
                logger.error(f"Batch create failed: {len(created_ids)}/{len(entities)} created")
                return []
                
        except Exception as e:
            logger.error(f"Batch create error, falling back to individual creates: {str(e)}")
            # Fallback to individual creates if batch operation not available
            ids = []
            for entity in entities:
                try:
                    entity_id = await self.create(entity)
                    ids.append(entity_id)
                except Exception as individual_error:
                    logger.error(f"Failed to create crystal '{entity.name}': {str(individual_error)}")
            return ids
    
    async def delete(self, entity_id: str) -> bool:
        from app.convex_toolkit.api.crystal_convex import delete_crystal
        
        response = await delete_crystal(
            crystal_id=entity_id
        )
        
        return response.success


class StardustStorage(EntityStorage):
    """Storage implementation for stardust using existing stardust_convex toolkit."""
    
    async def create(self, entity: IntelligenceEntity) -> str:
        from app.convex_toolkit.api.stardust_convex import create_stardust
        from app.models.stardust_models import StardustCreate
        
        # Convert entity to StardustCreate model
        if hasattr(entity, 'to_stardust_create'):
            stardust_create = entity.to_stardust_create()
        else:
            # Fallback to dict conversion
            entity_dict = entity.to_dict()
            stardust_create = StardustCreate(**entity_dict)
        
        result = await create_stardust(entity.user_id, stardust_create)
        
        if result.success:
            return result.data
        else:
            raise Exception(f"Failed to create stardust: {result.error}")
    
    async def update(self, entity_id: str, updates: Dict[str, Any]) -> bool:
        from app.convex_toolkit.api.stardust_convex import update_stardust
        from app.models.stardust_models import StardustUpdate
        
        # Convert updates to StardustUpdate model
        stardust_update = StardustUpdate(**updates)
        
        result = await update_stardust(entity_id, stardust_update)
        return result.success
    
    async def get(self, entity_id: str) -> Optional[Dict[str, Any]]:
        from app.convex_toolkit.api.stardust_convex import get_stardust
        
        result = await get_stardust(entity_id)
        
        if result.success:
            return result.data
        return None
    
    async def list(self, user_id: str, filters: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
        from app.convex_toolkit.api.stardust_convex import list_stardust
        
        include_promoted = filters.get("include_promoted", False) if filters else False
        min_confidence = filters.get("min_confidence") if filters else None
        limit = filters.get("limit") if filters else None
        
        result = await list_stardust(user_id, min_confidence=min_confidence, include_promoted=include_promoted, limit=limit)
        
        if result.success:
            return result.data or []
        return []
    
    async def batch_create(self, entities: List[IntelligenceEntity]) -> List[str]:
        from app.convex_toolkit.api.stardust_convex import save_stardust_batch
        from app.models.stardust_models import StardustCreate
        
        # Convert entities to StardustCreate models
        stardust_creates = []
        for entity in entities:
            if hasattr(entity, 'to_stardust_create'):
                stardust_creates.append(entity.to_stardust_create())
            else:
                # Fallback to dict conversion
                entity_dict = entity.to_dict()
                stardust_creates.append(StardustCreate(**entity_dict))
        
        result = await save_stardust_batch(entities[0].user_id if entities else "", stardust_creates)
        
        if result.success:
            return result.data.get("stardust_ids", []) if result.data else []
        return []
    
    async def delete(self, entity_id: str) -> bool:
        from app.convex_toolkit.api.stardust_convex import delete_stardust
        
        result = await delete_stardust(entity_id)
        return result.success


def get_storage_for_entity_type(entity_type: str) -> EntityStorage:
    """
    Factory function to get appropriate storage for entity type.
    
    Args:
        entity_type: "crystal" or "stardust"
    
    Returns:
        Appropriate storage implementation
    """
    if entity_type == "crystal":
        return CrystalStorage()
    elif entity_type == "stardust":
        return StardustStorage()
    else:
        raise ValueError(f"Unknown entity type: {entity_type}")

