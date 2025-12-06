"""
Artifact Pydantic Models - ULTRA SIMPLE FOR LLM GENERATION

CRITICAL: Keep it dead simple so Gemini can easily generate correct structures.

DATA FLOW:
1. AI generates: type, dataModel (any structure), data (any structure), tags (optional)
2. Backend adds: metadata, projectId, widgetId, userId  
3. Convex adds: _id, createdAt, updatedAt

PHILOSOPHY: LLM-friendly schemas, minimal validation, flexible structure
"""

from pydantic import BaseModel, Field, ConfigDict, field_validator, model_validator
from typing import List, Dict, Any, Optional


# ============================================================================
# LAYOUT VALIDATION CONSTANTS
# ============================================================================

# Define allowed layouts per artifact type (matches frontend support)
ARTIFACT_LAYOUTS = {
    "structured_list": ["table", "cards"],
    "report": ["markdown"],
    "analysis": ["insights"],
    "summary": ["card"],
    "tracker": ["tracker"],
    "timeline": ["timeline"],
    "email": ["compose"]
}

# ============================================================================
# METADATA
# ============================================================================

class ArtifactQualityMetrics(BaseModel):
    """
    Quality metrics for artifact (PHASE 5: Metrics Tracking).
    """
    quality_score: float = Field(..., alias="qualityScore", description="Overall quality score (0-100)")
    completeness: float = Field(..., description="Completeness metric (0-100)")
    usefulness: float = Field(..., description="Usefulness metric (0-100)")
    accuracy: float = Field(..., description="Accuracy metric (0-100)")
    timestamp: int = Field(..., description="Timestamp when metrics were calculated (milliseconds)")
    
    model_config = ConfigDict(populate_by_name=True, use_enum_values=True)


class ArtifactMetadataCreate(BaseModel):
    """Metadata for artifact CREATION (backend sets this)."""
    version: int = Field(default=1)
    last_updated_by: str = Field(..., alias="lastUpdatedBy", description="Widget ID or User ID")
    edit_source: Optional[str] = Field(default="widget", alias="editSource", description="Edit source: 'widget' or 'user'")
    quality_metrics: Optional["ArtifactQualityMetrics"] = Field(None, alias="qualityMetrics", description="Quality metrics (PHASE 5)")
    
    model_config = ConfigDict(populate_by_name=True)


# ============================================================================
# SIMPLE ARTIFACT MODELS - LLM GENERATES THESE
# ============================================================================

class BaseArtifactAIGenerated(BaseModel):
    """
    Base model for what LLM generates - ULTRA SIMPLE.
    
    CRITICAL: LLM just needs to provide:
    - type: artifact type string
    - title: human-readable artifact title (3-10 words)
    - dataModel: any JSON structure defining the artifact's schema
    - data: any JSON structure with the artifact's actual data (usually empty template)
    - tags: optional categorization
    
    NO rigid nested Pydantic models - just flexible dicts.
    
    LENIENT MODE: All fields are optional with defaults to allow saving malformed output.
    Priority is saving to Convex even if format is wrong.
    """
    type: str = Field(default="structured_list", description="Artifact type: structured_list, report, analysis, summary, tracker, timeline, email")
    title: Optional[str] = Field(default=None, description="Human-readable artifact title (3-10 words)")
    data_model: Dict[str, Any] = Field(default_factory=dict, alias="dataModel", description="Any structure defining artifact schema")
    data: Any = Field(default_factory=dict, description="Any structure with artifact data (list, dict, whatever). For interactive artifacts, data items may include 'actions' (array of {type, url, label}) and 'links' (array of {type, url, label}) fields.")
    tags: Optional[List[str]] = Field(default=None, description="Optional tags")
    
    @field_validator('data_model')
    @classmethod
    def validate_layout(cls, v: Dict[str, Any], info) -> Dict[str, Any]:
        """Validate layout matches artifact type and frontend support."""
        artifact_type = info.data.get('type', 'structured_list')
        layout = v.get('layout')
        
        if not layout:
            raise ValueError(f"data_model.layout is required for artifact type '{artifact_type}'")
        
        allowed_layouts = ARTIFACT_LAYOUTS.get(artifact_type, [])
        if layout not in allowed_layouts:
            raise ValueError(
                f"Invalid layout '{layout}' for artifact type '{artifact_type}'. "
                f"Allowed layouts: {allowed_layouts}. Frontend only supports these layouts."
            )
        
        return v
    
    @model_validator(mode='after')
    def validate_title(self):
        """Ensure title is present - generate fallback ONLY if truly missing."""
        # Only set fallback if title is None or empty string (not just short)
        if self.title is None or (isinstance(self.title, str) and not self.title.strip()):
            # Generate fallback title from type
            type_labels = {
                "structured_list": "Structured List",
                "report": "Report",
                "analysis": "Analysis",
                "summary": "Summary",
                "tracker": "Tracker",
                "timeline": "Timeline",
                "email": "Email"
            }
            self.title = type_labels.get(self.type, "Artifact")
        # Preserve existing titles even if short (manual validation handles warnings)
        return self
    
    model_config = ConfigDict(populate_by_name=True, use_enum_values=True)


class BaseArtifactCreate(BaseModel):
    """
    What backend sends to Convex (AI output + backend metadata).
    """
    type: str
    title: Optional[str] = Field(None, alias="title", description="Human-readable artifact title")
    data_model: Dict[str, Any] = Field(..., alias="dataModel")
    data: Any
    tags: Optional[List[str]] = None
    
    # Backend adds these:
    metadata: ArtifactMetadataCreate
    project_id: str = Field(..., alias="projectId")
    widget_id: Optional[str] = Field(None, alias="widgetId")  # Optional: project-level artifacts may not link to a widget
    user_id: str = Field(..., alias="userId")
    fingerprint: Optional[str] = Field(None, alias="fingerprint", description="Content fingerprint for deduplication (PHASE 2)")
    
    model_config = ConfigDict(populate_by_name=True, use_enum_values=True)
    
    @classmethod
    def from_ai_generated(
        cls,
        ai_artifact: BaseArtifactAIGenerated,
        project_id: str,
        user_id: str,
        widget_id: Optional[str] = None
    ) -> "BaseArtifactCreate":
        """Convert AI-generated artifact to Create model by adding backend metadata."""
        return cls(
            type=ai_artifact.type,
            title=ai_artifact.title,  # Pass through title
            data_model=ai_artifact.data_model,
            data=ai_artifact.data,
            tags=ai_artifact.tags,
            metadata=ArtifactMetadataCreate(last_updated_by=widget_id or "system"),
            project_id=project_id,
            widget_id=widget_id,
            user_id=user_id
        )


class BaseArtifact(BaseModel):
    """
    Full artifact model as read from Convex (includes Convex-generated fields).
    """
    id: str = Field(..., alias="_id")
    type: str
    title: Optional[str] = Field(None, alias="title", description="Human-readable artifact title")
    data_model: Dict[str, Any] = Field(..., alias="dataModel")
    data: Any
    tags: Optional[List[str]] = None
    
    # Backend metadata:
    metadata: Dict[str, Any]  # Flexible metadata structure
    project_id: str = Field(..., alias="projectId")
    widget_id: Optional[str] = Field(None, alias="widgetId")  # Optional: project-level artifacts may not link to a widget
    user_id: str = Field(..., alias="userId")
    fingerprint: Optional[str] = Field(None, alias="fingerprint", description="Content fingerprint for deduplication (PHASE 2)")
    
    # Convex auto-generated:
    created_at: int = Field(..., alias="createdAt")
    updated_at: int = Field(..., alias="updatedAt")
    
    model_config = ConfigDict(populate_by_name=True, use_enum_values=True, extra='ignore')


# ============================================================================
# LLM OUTPUT SCHEMA WRAPPER
# ============================================================================

class ArtifactGenerationItem(BaseModel):
    """
    Single artifact for LLM generation (no discriminated union - Gemini doesn't support it).
    
    CRITICAL: This is a SIMPLIFIED schema for LLM output.
    Just plain dicts, no complex nested models.
    """
    type: str = Field(..., description="Artifact type: structured_list, report, analysis, summary, tracker, or timeline")
    title: Optional[str] = Field(default=None, description="Human-readable artifact title (3-10 words)")
    data_model: Dict[str, Any] = Field(..., alias="dataModel", description="Schema defining artifact structure")
    data: Any = Field(..., description="Actual artifact data (empty template)")
    tags: Optional[List[str]] = Field(default=None, description="Optional categorization tags")
    
    @field_validator('data_model')
    @classmethod
    def validate_layout(cls, v: Dict[str, Any], info) -> Dict[str, Any]:
        """Validate layout matches artifact type and frontend support."""
        artifact_type = info.data.get('type', 'structured_list')
        layout = v.get('layout')
        
        if not layout:
            raise ValueError(f"data_model.layout is required for artifact type '{artifact_type}'")
        
        allowed_layouts = ARTIFACT_LAYOUTS.get(artifact_type, [])
        if layout not in allowed_layouts:
            raise ValueError(
                f"Invalid layout '{layout}' for artifact type '{artifact_type}'. "
                f"Allowed layouts: {allowed_layouts}. Frontend only supports these layouts."
            )
        
        return v
    
    @model_validator(mode='after')
    def validate_title(self):
        """Ensure title is present - generate fallback ONLY if truly missing."""
        # Only set fallback if title is None or empty string (not just short)
        if self.title is None or (isinstance(self.title, str) and not self.title.strip()):
            # Generate fallback title from type
            type_labels = {
                "structured_list": "Structured List",
                "report": "Report",
                "analysis": "Analysis",
                "summary": "Summary",
                "tracker": "Tracker",
                "timeline": "Timeline",
                "email": "Email"
            }
            self.title = type_labels.get(self.type, "Artifact")
        # Preserve existing titles even if short (manual validation handles warnings)
        return self
    
    model_config = ConfigDict(populate_by_name=True, use_enum_values=True)


class ArtifactGenerationConfig(BaseModel):
    """
    Output schema for artifact generation (LLM output).
    
    This is the WRAPPER MODEL used as output_schema for the artifact generation agent.
    
    CRITICAL: LLM generates ONLY the artifacts.
    Backend already knows project_id/fingerprint_id from request context.
    
    NOTE: Uses simplified ArtifactGenerationItem instead of discriminated union
    because Gemini doesn't support discriminator syntax.
    """
    artifacts: List[ArtifactGenerationItem] = Field(..., description="3-5 intelligent artifact templates")
    
    model_config = ConfigDict(populate_by_name=True, use_enum_values=True)


# ============================================================================
# TYPE ALIASES FOR COMPATIBILITY
# ============================================================================

# For compatibility with existing code
ArtifactAIGenerated = BaseArtifactAIGenerated
ArtifactCreate = BaseArtifactCreate
Artifact = BaseArtifact
