"""
Artifact Registry - Central Source of Truth for All Artifact Types

Provides a singleton registry mapping artifact type names to their Pydantic models.
This enables universal artifact generation without hardcoded type checks.

Usage:
    from app.models.artifact_registry import ArtifactRegistry
    
    # Get Pydantic model for an artifact type
    model_class = ArtifactRegistry.get_model("structured_list")
    
    # List all registered types
    types = ArtifactRegistry.get_all_types()
"""

from typing import Dict, Type, List
from pydantic import BaseModel
import logging

logger = logging.getLogger(__name__)


class ArtifactRegistry:
    """
    Central registry for artifact types and their Pydantic models.
    
    Provides:
    - Type-safe artifact model lookup
    - Registration system for new artifact types
    - List of all available artifact types
    """
    
    _registry: Dict[str, Type[BaseModel]] = {}
    
    @classmethod
    def register(cls, artifact_type: str, model: Type[BaseModel]) -> None:
        """
        Register an artifact type with its Pydantic model.
        
        Args:
            artifact_type: Unique identifier for the artifact (e.g., "structured_list")
            model: Pydantic model class for the artifact
        """
        if artifact_type in cls._registry:
            logger.warning(f"Artifact type '{artifact_type}' already registered, overwriting")
        
        cls._registry[artifact_type] = model
        logger.info(f"Registered artifact type: {artifact_type} -> {model.__name__}")
    
    @classmethod
    def get_model(cls, artifact_type: str) -> Type[BaseModel]:
        """
        Get the Pydantic model for an artifact type.
        
        Args:
            artifact_type: Artifact type identifier
            
        Returns:
            Pydantic model class
            
        Raises:
            ValueError: If artifact type is not registered
        """
        if artifact_type not in cls._registry:
            available = list(cls._registry.keys())
            raise ValueError(
                f"Unknown artifact type: '{artifact_type}'. "
                f"Available types: {available}"
            )
        
        return cls._registry[artifact_type]
    
    @classmethod
    def get_all_types(cls) -> List[str]:
        """
        Get list of all registered artifact types.
        
        Returns:
            List of artifact type identifiers
        """
        return list(cls._registry.keys())
    
    @classmethod
    def is_registered(cls, artifact_type: str) -> bool:
        """
        Check if an artifact type is registered.
        
        Args:
            artifact_type: Artifact type identifier
            
        Returns:
            True if registered, False otherwise
        """
        return artifact_type in cls._registry


# Auto-register all artifact types at module import
def _auto_register_artifacts():
    """Auto-register all artifact types with their Pydantic models."""
    try:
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
        
        logger.info(f"Auto-registered {len(ArtifactRegistry.get_all_types())} artifact types")
        
    except ImportError as e:
        logger.warning(f"Could not auto-register artifacts (models not yet created): {e}")


# Execute auto-registration on module import
_auto_register_artifacts()

