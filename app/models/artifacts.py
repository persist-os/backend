"""
Artifact Pydantic Models

Backend mirror of frontend types in heycontent-web/src/types/artifacts.ts

Each artifact type has:
- type: Literal type identifier
- schema: Structure/layout configuration
- data: Actual artifact content
- metadata: Version, timestamps, updater info

All models use Field(alias="camelCase") for Convex compatibility.
"""

from pydantic import BaseModel, Field, ConfigDict
from typing import List, Dict, Any, Literal, Optional


class ArtifactMetadata(BaseModel):
    """Common metadata for all artifacts."""
    version: int = Field(default=1, description="Artifact version")
    created_at: int = Field(..., alias="createdAt", description="Creation timestamp (ms)")
    last_updated_at: int = Field(..., alias="lastUpdatedAt", description="Last update timestamp (ms)")
    last_updated_by: str = Field(..., alias="lastUpdatedBy", description="Last updater (widget_id)")
    
    model_config = ConfigDict(populate_by_name=True, use_enum_values=True)


# ============================================================================
# STRUCTURED LIST ARTIFACT
# ============================================================================

class StructuredListSchema(BaseModel):
    """Schema for structured list artifact."""
    layout: Literal["table", "cards"] = Field(default="table", description="Display layout")
    fields: List[Dict[str, Any]] = Field(..., min_length=1, description="Field definitions")
    
    model_config = ConfigDict(populate_by_name=True)


class StructuredListArtifact(BaseModel):
    """
    Structured list artifact (tables/cards).
    
    Use for: Tasks, items, records, contacts, structured data.
    """
    type: Literal["structured_list"] = "structured_list"
    schema: StructuredListSchema = Field(..., description="Artifact schema definition")
    data: List[Dict[str, Any]] = Field(..., min_length=1, description="Array of data rows (minimum 1 row)")
    metadata: ArtifactMetadata = Field(..., description="Artifact metadata")
    
    model_config = ConfigDict(populate_by_name=True, protected_namespaces=())


# ============================================================================
# REPORT ARTIFACT
# ============================================================================

class ReportSchema(BaseModel):
    """Schema for report artifact."""
    layout: Literal["markdown"] = "markdown"
    sections: Optional[List[Dict[str, Any]]] = Field(None, description="Section definitions")
    
    model_config = ConfigDict(populate_by_name=True)


class ReportData(BaseModel):
    """Data structure for report artifact - LLM-friendly flat structure."""
    content: str = Field(..., min_length=10, description="Main markdown content")
    sections: Optional[List[Dict[str, str]]] = Field(None, description="Optional section breakdown")
    
    model_config = ConfigDict(populate_by_name=True)


class ReportArtifact(BaseModel):
    """
    Report artifact (markdown documents).
    
    Use for: Reports, documentation, long-form content.
    """
    type: Literal["report"] = "report"
    schema: ReportSchema = Field(..., description="Artifact schema definition")
    data: ReportData = Field(..., description="Markdown content and sections")
    metadata: ArtifactMetadata = Field(..., description="Artifact metadata")
    
    model_config = ConfigDict(populate_by_name=True, protected_namespaces=())


# ============================================================================
# ANALYSIS ARTIFACT
# ============================================================================

class AnalysisSchema(BaseModel):
    """Schema for analysis artifact."""
    layout: Literal["insights"] = "insights"
    show_charts: bool = Field(False, alias="showCharts", description="Display charts")
    chart_type: Optional[Literal["bar", "line", "pie"]] = Field(None, alias="chartType", description="Chart type")
    
    model_config = ConfigDict(populate_by_name=True)


class AnalysisData(BaseModel):
    """Data structure for analysis artifact - LLM-friendly flat structure."""
    insights: List[Dict[str, Any]] = Field(
        ..., 
        min_length=1, 
        description="Array of insights (each with: title, description, impact, metric, value)"
    )
    chart_data: Optional[Dict[str, Any]] = Field(
        None, 
        alias="chartData",
        description="Optional chart data (labels array, datasets array)"
    )
    
    model_config = ConfigDict(populate_by_name=True)


class AnalysisArtifact(BaseModel):
    """
    Analysis artifact (insights with charts).
    
    Use for: Data analysis, metrics, visualizations.
    """
    type: Literal["analysis"] = "analysis"
    schema: AnalysisSchema = Field(..., description="Artifact schema definition")
    data: AnalysisData = Field(..., description="Insights and chart data")
    metadata: ArtifactMetadata = Field(..., description="Artifact metadata")
    
    model_config = ConfigDict(populate_by_name=True, protected_namespaces=())


# ============================================================================
# SUMMARY ARTIFACT
# ============================================================================

class SummarySchema(BaseModel):
    """Schema for summary artifact."""
    layout: Literal["card"] = "card"
    metrics: List[Dict[str, Any]] = Field(..., min_length=1, description="Metric definitions")
    
    model_config = ConfigDict(populate_by_name=True)


class SummaryData(BaseModel):
    """Data structure for summary artifact - LLM-friendly flat structure."""
    metrics: List[Dict[str, Any]] = Field(
        ..., 
        min_length=1,
        description="Array of metrics (each with: key, value, label, trend, change)"
    )
    
    model_config = ConfigDict(populate_by_name=True)


class SummaryArtifact(BaseModel):
    """
    Summary artifact (KPI cards).
    
    Use for: Dashboards, KPI tracking, quick metrics.
    """
    type: Literal["summary"] = "summary"
    schema: SummarySchema = Field(..., description="Artifact schema definition")
    data: SummaryData = Field(..., description="Key metrics data")
    metadata: ArtifactMetadata = Field(..., description="Artifact metadata")
    
    model_config = ConfigDict(populate_by_name=True, protected_namespaces=())


# ============================================================================
# TRACKER ARTIFACT
# ============================================================================

class TrackerSchema(BaseModel):
    """Schema for tracker artifact."""
    layout: Literal["tracker"] = "tracker"
    event_types: List[Dict[str, Any]] = Field(default_factory=list, alias="eventTypes", description="Event type definitions")
    
    model_config = ConfigDict(populate_by_name=True)


class TrackerData(BaseModel):
    """Data structure for tracker artifact - LLM-friendly flat structure."""
    events: List[Dict[str, Any]] = Field(
        ..., 
        min_length=1,
        description="Array of events (each with: id, type, title, description, timestamp, actor)"
    )
    
    model_config = ConfigDict(populate_by_name=True)


class TrackerArtifact(BaseModel):
    """
    Tracker artifact (event logs).
    
    Use for: Activity feeds, audit trails, event logs.
    """
    type: Literal["tracker"] = "tracker"
    schema: TrackerSchema = Field(..., description="Artifact schema definition")
    data: TrackerData = Field(..., description="Events array")
    metadata: ArtifactMetadata = Field(..., description="Artifact metadata")
    
    model_config = ConfigDict(populate_by_name=True, protected_namespaces=())


# ============================================================================
# TIMELINE ARTIFACT
# ============================================================================

class TimelineSchema(BaseModel):
    """Schema for timeline artifact."""
    layout: Literal["timeline"] = "timeline"
    event_types: List[Dict[str, Any]] = Field(default_factory=list, alias="eventTypes", description="Event type definitions")
    
    model_config = ConfigDict(populate_by_name=True)


class TimelineData(BaseModel):
    """Data structure for timeline artifact - LLM-friendly flat structure."""
    events: List[Dict[str, Any]] = Field(
        ..., 
        min_length=1,
        description="Array of events (each with: id, type, title, description, date, timestamp, status)"
    )
    
    model_config = ConfigDict(populate_by_name=True)


class TimelineArtifact(BaseModel):
    """
    Timeline artifact (chronological events).
    
    Use for: Project milestones, history, chronological events.
    """
    type: Literal["timeline"] = "timeline"
    schema: TimelineSchema = Field(..., description="Artifact schema definition")
    data: TimelineData = Field(..., description="Timeline events")
    metadata: ArtifactMetadata = Field(..., description="Artifact metadata")
    
    model_config = ConfigDict(populate_by_name=True, protected_namespaces=())

