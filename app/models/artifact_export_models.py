"""
Artifact Export Models

Pattern: L:III (Schema Pattern), PT:3 (Pydantic Models)
"""

from typing import Literal, Optional
from pydantic import BaseModel, Field
from pydantic import ConfigDict

class ArtifactExportRequest(BaseModel):
    """
    Request model for artifact export.
    
    Pattern: L:III (camelCase aliases for Convex compatibility)
    """
    artifact_id: str = Field(..., alias="artifactId", description="Artifact ID to export")
    format: Literal["pdf", "csv", "json", "markdown", "excel", "eml"] = Field(
        ...,
        description="Export format"
    )
    
    model_config = ConfigDict(populate_by_name=True, use_enum_values=True)


class ArtifactExportResponse(BaseModel):
    """
    Response model for artifact export (for async exports if needed).
    
    Pattern: L:III (camelCase aliases)
    """
    success: bool = Field(..., description="Export success status")
    download_url: Optional[str] = Field(None, alias="downloadUrl", description="Download URL (if async)")
    error: Optional[str] = Field(None, description="Error message if failed")
    
    model_config = ConfigDict(populate_by_name=True, use_enum_values=True)

