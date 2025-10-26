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
    
    # Optional batch operations - subclasses can implement if needed
    async def batch_update(self, updates: List[Dict[str, Any]]) -> List[str]:
        """Batch update multiple entities. Returns list of updated IDs."""
        # Default implementation: update individually
        updated_ids = []
        for update in updates:
            if "id" in update and "data" in update:
                success = await self.update(update["id"], update["data"])
                if success:
                    updated_ids.append(update["id"])
        return updated_ids
    
    async def batch_delete(self, entity_ids: List[str]) -> Dict[str, Any]:
        """Batch delete multiple entities. Returns success summary."""
        # Default implementation: delete individually
        deleted_count = 0
        failed_count = 0
        
        for entity_id in entity_ids:
            success = await self.delete(entity_id)
            if success:
                deleted_count += 1
            else:
                failed_count += 1
        
        return {
            "success": failed_count == 0,
            "deleted_count": deleted_count,
            "failed_count": failed_count,
            "total_count": len(entity_ids)
        }


def get_storage_for_entity_type(entity_type: str) -> EntityStorage:
    """
    Factory function to get appropriate storage for entity type.
    
    Args:
        entity_type: "crystal" or "stardust"
    
    Returns:
        Appropriate storage implementation
    """
    if entity_type == "crystal":
        from .crystal_storage import CrystalStorage
        return CrystalStorage()
    elif entity_type == "stardust":
        from .stardust_storage import StardustStorage
        return StardustStorage()
    else:
        raise ValueError(f"Unknown entity type: {entity_type}")


# Legacy compatibility - keep these for backward compatibility
def CrystalStorage():
    """Legacy compatibility function."""
    from .crystal_storage import CrystalStorage as _CrystalStorage
    return _CrystalStorage()


def StardustStorage():
    """Legacy compatibility function."""
    from .stardust_storage import StardustStorage as _StardustStorage
    return _StardustStorage()

