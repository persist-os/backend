"""
Project Widgets Data Models

Defines consistent data structures for project widgets across the application.
These models ensure compatibility between:
- Agent output format (ProjectWidgetsResponse)
- Convex database schema
- API request/response formats
"""

from pydantic import BaseModel, Field, ConfigDict
from typing import List, Optional, Dict, Any, Literal
from datetime import datetime


class WidgetConfig(BaseModel):
    """Widget-specific configuration data."""
    chart_type: Optional[str] = None
    time_range: Optional[str] = None
    data_filters: Optional[Dict[str, Any]] = None
    display_options: Optional[Dict[str, Any]] = None
    custom_settings: Optional[Dict[str, Any]] = None


class WidgetOutputArtifact(BaseModel):
    """Output artifact description for widget collaboration."""
    type: Literal["structured_list", "report", "analysis", "summary", "tracker"] = Field(..., description="Type of output artifact")
    description: str = Field(..., description="What this output contains")
    feeds_into: List[str] = Field(default_factory=list, description="Widget IDs that use this output")
    
    model_config = ConfigDict(populate_by_name=True, use_enum_values=True)


class WidgetDependencyHints(BaseModel):
    """Dependency hints for widget orchestration."""
    should_run_after: Optional[List[str]] = Field(None, alias="shouldRunAfter", description="Widget IDs to run after")
    should_run_before: Optional[List[str]] = Field(None, alias="shouldRunBefore", description="Widget IDs to run before")
    can_run_parallel_with: Optional[List[str]] = Field(None, alias="canRunParallelWith", description="Widget IDs that can run in parallel")
    
    model_config = ConfigDict(populate_by_name=True, use_enum_values=True)


class WidgetExecutionProfile(BaseModel):
    """Execution profile for widget timing and skip conditions."""
    frequency_suggestion: str = Field(..., alias="frequencySuggestion", description="Suggested execution frequency")
    typical_duration_minutes: int = Field(..., alias="typicalDurationMinutes", description="Estimated duration")
    requires_recent_data: bool = Field(..., alias="requiresRecentData", description="Needs fresh data")
    skip_if_no_activity: bool = Field(..., alias="skipIfNoActivity", description="Skip if no new content")
    
    model_config = ConfigDict(populate_by_name=True, use_enum_values=True)


class WidgetDataSource(BaseModel):
    """Data source configuration for widgets."""
    source_type: str = Field(..., description="Type of data source: file, api, database, user_input")
    source_id: Optional[str] = Field(None, description="ID of the source")
    connection_params: Optional[Dict[str, Any]] = Field(None, description="Connection parameters")
    refresh_frequency: str = Field(default="daily", description="How often to refresh data")


class Widget(BaseModel):
    """Individual widget definition - flexible for testing."""
    widget_id: str = Field(..., description="Unique identifier for the widget")
    widget_type: str = Field(default="tracker", description="Type: tracker, chart, board, timeline, meter, list, text, image")
    title: str = Field(default="Untitled Widget", description="Display title")
    description: str = Field(default="", description="What this widget does")
    category: str = Field(default="General", description="Category/tab name")
    
    # Layout and appearance (relaxed constraints)
    priority: int = Field(default=5, ge=1, le=10, description="Priority (1=low, 10=high)")
    size: str = Field(default="medium", description="Size: small, medium, large, xlarge")
    theme: str = Field(default="clean", description="Theme: warm, clean, professional, creative")
    position: int = Field(default=1, ge=1, description="Position in layout (1-based)")
    
    # Configuration
    config: WidgetConfig = Field(default_factory=WidgetConfig)
    data_sources: List[str] = Field(default_factory=list, description="Data source identifiers")
    update_frequency: str = Field(default="daily", description="Update frequency")
    
    # Permissions
    interactive: bool = Field(default=True, description="User can interact")
    editable: bool = Field(default=True, description="User can edit")
    shareable: bool = Field(default=False, description="Can be shared")
    
    # Orchestration metadata
    input_requirements: Optional[List[str]] = Field(None, alias="inputRequirements", description="Data sources needed for execution")
    output_artifacts: Optional[List[WidgetOutputArtifact]] = Field(None, alias="outputArtifacts", description="Outputs produced")
    dependency_hints: Optional[WidgetDependencyHints] = Field(None, alias="dependencyHints", description="Execution order hints")
    execution_profile: Optional[WidgetExecutionProfile] = Field(None, alias="executionProfile", description="Timing and skip conditions")
    workflow_stage: Optional[Literal["gathering", "analysis", "synthesis", "tracking", "reporting"]] = Field(None, alias="workflowStage", description="Stage in project workflow")
    
    model_config = ConfigDict(populate_by_name=True, use_enum_values=True)


class WidgetCategory(BaseModel):
    """Widget category/tab configuration - flexible for testing."""
    name: str = Field(..., description="Category name")
    icon: str = Field(default="📊", description="Icon identifier or emoji")
    description: str = Field(default="", description="Category description")
    display_order: int = Field(default=1, description="Display order")


class ProjectWidgetsConfig(BaseModel):
    """Complete project widgets configuration."""
    # Project identifiers
    project_id: str = Field(..., description="Project ID")
    fingerprint_id: str = Field(..., description="Fingerprint ID used")
    user_id: str = Field(..., description="User who owns these widgets")
    
    # Widget collections
    categories: List[WidgetCategory] = Field(default_factory=list, description="Widget categories")
    widgets: List[Widget] = Field(default_factory=list, description="Individual widgets")
    
    # Global layout settings
    layout_type: str = Field(default="grid", description="Layout: grid, dashboard, kanban, timeline")
    columns: int = Field(default=3, description="Number of columns")
    rows: int = Field(default=4, description="Number of rows")
    
    # Global appearance
    global_theme: str = Field(default="clean", description="Overall theme")
    color_scheme: str = Field(default="monochrome", description="Color scheme")
    font_style: str = Field(default="modern", description="Font style")
    
    # Customization settings
    allow_customization: bool = Field(default=True, description="Allow user customization")
    allow_reordering: bool = Field(default=True, description="Allow reordering widgets")
    allow_resizing: bool = Field(default=True, description="Allow resizing widgets")
    
    # Technical settings
    required_integrations: List[str] = Field(default_factory=list, description="Required integrations")
    data_refresh_strategy: str = Field(default="daily", description="Data refresh strategy")
    
    # Metadata
    version: str = Field(default="1.0", description="Configuration version")
    confidence: float = Field(default=0.8, ge=0.0, le=1.0, description="AI confidence score")
    generated_at: Optional[str] = Field(None, description="Generation timestamp")
    updated_at: Optional[str] = Field(None, description="Last update timestamp")


class ProjectWidgetsResponse(BaseModel):
    """Response from widget generation with success metadata."""
    success: bool = Field(..., description="Whether generation was successful")
    widgets_config: Optional[ProjectWidgetsConfig] = Field(None, description="Generated widgets configuration")
    widgets_id: Optional[str] = Field(None, description="ID of saved widgets in Convex")
    error: Optional[str] = Field(None, description="Error message if failed")
    
    # Generation metadata
    metadata: Dict[str, Any] = Field(default_factory=dict, description="Generation metadata")


class SaveWidgetsRequest(BaseModel):
    """Request to save widgets to Convex."""
    project_id: str = Field(..., description="Project ID")
    fingerprint_id: str = Field(..., description="Fingerprint ID")
    user_id: str = Field(..., description="User ID")
    widgets_config: ProjectWidgetsConfig = Field(..., description="Widgets configuration to save")


# Conversion utilities
def agent_response_to_config(agent_response: Dict[str, Any]) -> ProjectWidgetsConfig:
    """Convert agent response to standardized config format."""
    # Extract basic fields
    config_data = {
        "project_id": agent_response.get("project_id", ""),
        "fingerprint_id": agent_response.get("fingerprint_id", ""),
        "user_id": agent_response.get("user_id", ""),
        "layout_type": agent_response.get("layout_type", "grid"),
        "columns": agent_response.get("columns", 3),
        "rows": agent_response.get("rows", 4),
        "global_theme": agent_response.get("global_theme", "clean"),
        "color_scheme": agent_response.get("color_scheme", "monochrome"),
        "font_style": agent_response.get("font_style", "modern"),
        "allow_customization": agent_response.get("allow_customization", True),
        "allow_reordering": agent_response.get("allow_reordering", True),
        "allow_resizing": agent_response.get("allow_resizing", True),
        "required_integrations": agent_response.get("required_integrations", []),
        "data_refresh_strategy": agent_response.get("data_refresh_strategy", "daily"),
        "version": agent_response.get("version", "1.0"),
        "confidence": agent_response.get("confidence", 0.8),
        "generated_at": agent_response.get("generated_at", datetime.now().isoformat()),
    }
    
    # Convert categories
    categories_data = agent_response.get("categories", [])
    if categories_data:
        config_data["categories"] = [
            WidgetCategory(
                name=cat.get("name", ""),
                icon=cat.get("icon", "📊"),
                description=cat.get("description", ""),
                display_order=i + 1
            ) for i, cat in enumerate(categories_data)
        ]
    
    # Convert widgets
    widgets_data = agent_response.get("widgets", [])
    if widgets_data:
        config_data["widgets"] = [
            Widget(
                widget_id=widget.get("widget_id", f"widget_{i}"),
                widget_type=widget.get("widget_type", "tracker"),
                title=widget.get("title", "Untitled Widget"),
                description=widget.get("description", ""),
                category=widget.get("category", "General"),
                priority=widget.get("priority", 5),
                size=widget.get("size", "medium"),
                theme=widget.get("theme", "clean"),
                position=widget.get("position", i + 1),
                config=WidgetConfig(**(widget.get("config", {}))),
                data_sources=widget.get("data_sources", []),
                update_frequency=widget.get("update_frequency", "daily"),
                interactive=widget.get("interactive", True),
                editable=widget.get("editable", True),
                shareable=widget.get("shareable", False)
            ) for i, widget in enumerate(widgets_data)
        ]
    
    return ProjectWidgetsConfig(**config_data)


def config_to_convex_format(config: ProjectWidgetsConfig) -> Dict[str, Any]:
    """
    Convert config to Convex-compatible format with proper field mapping.
    Excludes timestamp fields (generated_at, updated_at) as Convex sets these programmatically.
    """
    payload = {
        "projectId": config.project_id,
        "fingerprintId": config.fingerprint_id,
        "userId": config.user_id,
        "categories": [cat.dict() for cat in config.categories],
        "widgets": [widget.dict() for widget in config.widgets],
        "layout_type": config.layout_type,
        "columns": config.columns,
        "rows": config.rows,
        "global_theme": config.global_theme,
        "color_scheme": config.color_scheme,
        "font_style": config.font_style,
        "allow_customization": config.allow_customization,
        "allow_reordering": config.allow_reordering,
        "allow_resizing": config.allow_resizing,
        "required_integrations": config.required_integrations,
        "data_refresh_strategy": config.data_refresh_strategy,
        "version": config.version,
        "confidence": config.confidence,
    }
    
    # Only include timestamp fields if they have valid values
    # Convex mutation sets its own timestamps, so these are optional
    if config.generated_at is not None:
        payload["generated_at"] = config.generated_at
    if config.updated_at is not None:
        payload["updated_at"] = config.updated_at
    
    return payload
