"""
Artifact Registry - Simple type registry for valid artifact types

SIMPLIFIED: No longer stores complex type-specific models.
Just validates artifact type strings and provides the universal models.
"""

from typing import List, Type
from pydantic import BaseModel


# Valid artifact types
VALID_ARTIFACT_TYPES = [
    "structured_list",
    "report",
    "analysis",
    "summary",
    "tracker",
    "timeline",
    "email"
]


class ArtifactRegistry:
    """
    Simplified artifact type registry.
    
    All artifacts now use the same simple models (BaseArtifact*).
    This just validates artifact type strings.
    """
    
    @classmethod
    def get_ai_model(cls, artifact_type: str) -> Type[BaseModel]:
        """
        Get AIGenerated model (universal for all types).
        
        Args:
            artifact_type: Artifact type identifier
            
        Returns:
            BaseArtifactAIGenerated class
            
        Raises:
            KeyError: If artifact type not valid
        """
        if artifact_type not in VALID_ARTIFACT_TYPES:
            raise KeyError(f"Unknown artifact type: '{artifact_type}'. Valid types: {VALID_ARTIFACT_TYPES}")
        
        from app.models.artifacts import BaseArtifactAIGenerated
        return BaseArtifactAIGenerated
    
    @classmethod
    def get_create_model(cls, artifact_type: str) -> Type[BaseModel]:
        """
        Get Create model (universal for all types).
        
        Args:
            artifact_type: Artifact type identifier
            
        Returns:
            BaseArtifactCreate class
            
        Raises:
            KeyError: If artifact type not valid
        """
        if artifact_type not in VALID_ARTIFACT_TYPES:
            raise KeyError(f"Unknown artifact type: '{artifact_type}'. Valid types: {VALID_ARTIFACT_TYPES}")
        
        from app.models.artifacts import BaseArtifactCreate
        return BaseArtifactCreate
    
    @classmethod
    def get_model(cls, artifact_type: str) -> Type[BaseModel]:
        """
        Get full model (universal for all types).
        
        Args:
            artifact_type: Artifact type identifier
            
        Returns:
            BaseArtifact class
            
        Raises:
            KeyError: If artifact type not valid
        """
        if artifact_type not in VALID_ARTIFACT_TYPES:
            raise KeyError(f"Unknown artifact type: '{artifact_type}'. Valid types: {VALID_ARTIFACT_TYPES}")
        
        from app.models.artifacts import BaseArtifact
        return BaseArtifact
    
    @classmethod
    def get_all_types(cls) -> List[str]:
        """
        List all valid artifact types.
        
        Returns:
            List of artifact type identifiers
        """
        return VALID_ARTIFACT_TYPES.copy()
    
    @classmethod
    def is_registered(cls, artifact_type: str) -> bool:
        """
        Check if artifact type is valid.
        
        Args:
            artifact_type: Artifact type identifier
            
        Returns:
            True if valid, False otherwise
        """
        return artifact_type in VALID_ARTIFACT_TYPES
