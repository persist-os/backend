"""
Minimal StardustEntity implementation for compatibility.

This is a minimal implementation to maintain compatibility with existing
stardust lifecycle management while the unified intelligence system is
being fully integrated.
"""

import logging
from typing import Dict, Any, Optional, List
from app.agents.persona_crystallization.entities.base import IntelligenceEntity
from app.models.entity_models import LifecycleStage

logger = logging.getLogger(__name__)


class StardustEntity(IntelligenceEntity):
    """
    Minimal StardustEntity implementation for compatibility.
    
    This is a placeholder implementation that will be replaced by the
    unified intelligence system in the future.
    """
    
    def __init__(self, **data):
        # Set default entity type
        if 'entity_type' not in data:
            data['entity_type'] = 'stardust'
        super().__init__(**data)
    
    def extract_keywords(self) -> List[str]:
        """
        Extract keywords from stardust for consolidation matching.
        
        Returns:
            List of keyword strings
        """
        # Simple keyword extraction from name and description
        text = f"{self.name} {self.description}".lower()
        words = text.split()
        # Filter out common words and short words
        keywords = [word for word in words if len(word) > 2 and word not in {'the', 'and', 'or', 'but', 'for', 'with', 'from', 'this', 'that', 'are', 'was', 'were', 'been', 'have', 'has', 'had', 'will', 'would', 'could', 'should', 'may', 'might', 'must', 'can'}]
        return list(set(keywords))
    
    def absorb(self, other: 'IntelligenceEntity', llm_guidance: Optional[Dict[str, Any]] = None) -> 'StardustEntity':
        """
        Absorb another stardust entity.
        
        Args:
            other: Other stardust entity to absorb
            llm_guidance: Optional LLM guidance
            
        Returns:
            Merged stardust entity
        """
        if not isinstance(other, StardustEntity):
            raise TypeError(f"Can only absorb StardustEntity, got {type(other)}")
        
        # Create a copy of this entity
        merged = self.model_copy()
        
        # Merge source IDs
        merged.source_ids = list(set(self.source_ids + other.source_ids))
        merged.source_count = len(merged.source_ids)
        
        # Boost confidence
        merged.confidence = min(1.0, (self.confidence + other.confidence) / 2.0 + 0.1)
        
        # Update description if LLM provides guidance
        if llm_guidance and 'description' in llm_guidance:
            merged.description = llm_guidance['description']
        
        # Update timestamp
        import time
        merged.updated_at = time.time()
        
        return merged
    
    def to_dict(self) -> Dict[str, Any]:
        """
        Convert stardust entity to dict for storage.
        
        Returns:
            Dictionary representation
        """
        return self.model_dump(by_alias=True, exclude_none=True)
    
    def can_evolve_to_ghost(self) -> bool:
        """
        Check if stardust can evolve to ghost state.
        
        Returns:
            True if stardust can evolve to ghost
        """
        return self.lifecycle_stage in [LifecycleStage.embryo, LifecycleStage.juvenile]
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'StardustEntity':
        """
        Create StardustEntity from dictionary data.
        
        Args:
            data: Dictionary data
            
        Returns:
            StardustEntity instance
        """
        return cls.model_validate(data)
