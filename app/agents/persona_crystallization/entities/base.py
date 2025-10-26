"""
Base Intelligence Entity - Foundation for Crystals and Stardust

Defines the common structure and behavior for all intelligence entities.
Both crystals (personality insights) and stardust (project potentials) extend this base.
"""

import time
from abc import ABC, abstractmethod
from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field, ConfigDict
from app.models.entity_models import LifecycleStage


class IntelligenceEntity(ABC, BaseModel):
    """
    Base class for all intelligence entities (Crystals, Stardust, future types).
    
    Common patterns across all entities:
    - Lifecycle evolution (embryo → mature → transcendent)
    - Evidence accumulation (confidence, strength)
    - Consolidation with similar entities
    - Source tracking (provenance)
    
    Subclasses must implement:
    - extract_keywords(): For consolidation matching
    - absorb(): For merging similar entities
    - to_dict(): For storage serialization
    """
    
    model_config = ConfigDict(
        populate_by_name=True,  # Allow both field names and aliases
        use_enum_values=True,
        validate_assignment=True,
        extra="allow"  # Allow additional fields not defined in the model
    )
    
    # === Universal Identity ===
    entity_id: str = Field(..., description="Unique entity identifier")
    entity_type: str = Field(..., description="Type: 'crystal' or 'stardust'")
    user_id: str = Field(..., alias="userId", description="Owner user ID")
    
    # === Core Content ===
    name: str = Field(..., description="Entity name")
    description: str = Field(..., description="Entity description")
    
    # === Evidence & Lifecycle ===
    confidence: float = Field(default=0.5, ge=0.0, le=1.0, description="Confidence score 0-1")
    lifecycle_stage: LifecycleStage = Field(default=LifecycleStage.embryo)
    evidence_strength: str = Field(default="weak", description="weak/moderate/strong")
    
    # === Source Tracking ===
    source_ids: List[str] = Field(default_factory=list, description="Source content IDs")
    source_count: int = Field(default=0, description="Number of sources contributing")
    
    # === Timestamps ===
    created_at: float = Field(default_factory=lambda: time.time(), description="Unix timestamp creation")
    updated_at: float = Field(default_factory=lambda: time.time(), description="Unix timestamp last update")
    
    # === Convex Integration ===
    convex_id: Optional[str] = Field(None, description="Convex database ID")
    
    @abstractmethod
    def extract_keywords(self) -> List[str]:
        """
        Extract keywords for consolidation matching.
        
        Returns:
            List of lowercase keywords representing this entity
        """
        pass
    
    @abstractmethod
    def absorb(self, other: 'IntelligenceEntity', llm_guidance: Optional[Dict[str, Any]] = None) -> 'IntelligenceEntity':
        """
        Absorb another entity, merging its evidence and metadata.
        
        This is the core consolidation operation - when two entities are determined
        to be duplicates, the primary entity absorbs the secondary.
        
        Args:
            other: Entity to absorb (will be marked for deletion)
            llm_guidance: Optional LLM-provided guidance for consolidation
                          (e.g., suggested name, description, lifecycle stage)
        
        Returns:
            Updated self with absorbed evidence
        """
        pass
    
    @abstractmethod
    def to_dict(self) -> Dict[str, Any]:
        """
        Convert entity to dictionary for storage.
        
        Returns:
            Dict ready for Convex storage
        """
        pass
    
    @abstractmethod
    def can_evolve_to_ghost(self) -> bool:
        """
        Check if entity can evolve to ghost state.
        
        Only relevant for stardust. Crystals always return False.
        
        Returns:
            True if ready for ghost state (user review)
        """
        pass
    
    def is_crystal(self) -> bool:
        """Check if this is a crystal entity."""
        return self.entity_type == "crystal"
    
    def is_stardust(self) -> bool:
        """Check if this is a stardust entity."""
        return self.entity_type == "stardust"

