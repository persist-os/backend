"""
Artifact Registry - Central source of truth for all artifact types

Singleton registry mapping artifact_type → Pydantic model.
Auto-registers all 6 artifact types at module import.
"""

from typing import Dict, Type, List
from pydantic import BaseModel


class ArtifactRegistry:
    """
    Centralized artifact type registry.
    
    Stores mapping: artifact_type (str) → Pydantic model (Type[BaseModel])
    Enables dynamic artifact model lookup without hardcoded if/else chains.
    """
    
    _registry: Dict[str, Type[BaseModel]] = {}
    
    @classmethod
    def register(cls, artifact_type: str, model: Type[BaseModel]) -> None:
        """
        Register an artifact type with its Pydantic model.
        
        Args:
            artifact_type: Artifact type identifier (e.g., "structured_list")
            model: Pydantic model class for this artifact type
        """
        if artifact_type in cls._registry:
            raise ValueError(f"Artifact type '{artifact_type}' already registered")
        cls._registry[artifact_type] = model
    
    @classmethod
    def get_model(cls, artifact_type: str) -> Type[BaseModel]:
        """
        Get Pydantic model for artifact type.
        
        Args:
            artifact_type: Artifact type identifier
            
        Returns:
            Pydantic model class
            
        Raises:
            KeyError: If artifact type not registered
        """
        if artifact_type not in cls._registry:
            raise KeyError(f"Unknown artifact type: '{artifact_type}'")
        return cls._registry[artifact_type]
    
    @classmethod
    def get_all_types(cls) -> List[str]:
        """
        List all registered artifact types.
        
        Returns:
            List of artifact type identifiers
        """
        return list(cls._registry.keys())
    
    @classmethod
    def is_registered(cls, artifact_type: str) -> bool:
        """
        Check if artifact type is registered.
        
        Args:
            artifact_type: Artifact type identifier
            
        Returns:
            True if registered, False otherwise
        """
        return artifact_type in cls._registry


# Auto-register all artifact types at module import
def _auto_register_artifacts():
    """
    Auto-register all 6 artifact types with their Pydantic models.
    
    Called at module import to populate registry.
    """
    from app.models.artifacts import (
        StructuredListArtifact,
        ReportArtifact,
        AnalysisArtifact,
        SummaryArtifact,
        TrackerArtifact,
        TimelineArtifact
    )
    
    ArtifactRegistry.register("structured_list", StructuredListArtifact)
    ArtifactRegistry.register("report", ReportArtifact)
    ArtifactRegistry.register("analysis", AnalysisArtifact)
    ArtifactRegistry.register("summary", SummaryArtifact)
    ArtifactRegistry.register("tracker", TrackerArtifact)
    ArtifactRegistry.register("timeline", TimelineArtifact)


# Execute auto-registration on module import
_auto_register_artifacts()
