"""
Project Widgets Agent for generating personalized project widgets.

This agent takes a completed project fingerprint and generates customized widgets
that provide value for the specific project type, working style, and user preferences.
"""

from agno.agent import Agent
from agno.models.google import Gemini
from app.config import GOOGLE_PROJECT_ID, GOOGLE_LOCATION
from app.agents.gemini_flash_utils import get_gemini_flash_client
from app.utility.util_functions import load_prompts
from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any
import json


class CategoryConfig(BaseModel):
    """Configuration for a dynamic category/tab."""
    name: str = Field(..., description="Category name (e.g., 'Overview', 'Progress', 'Resources')")
    icon: str = Field(..., description="Category icon (emoji or icon identifier)")
    description: str = Field(..., description="Brief description of what this category contains")


class WidgetEntry(BaseModel):
    """Individual widget entry for database storage."""
    widget_id: str = Field(..., description="Unique identifier for the widget")
    widget_type: str = Field(..., description="Type of widget: tracker, chart, board, timeline, meter, etc.")
    title: str = Field(..., description="Display title for the widget")
    description: str = Field(..., description="Description of what the widget does")
    category: str = Field(..., description="Category/tab this widget belongs to (e.g., 'Research', 'Analysis', 'Writing')")
    priority: int = Field(..., ge=1, le=10, description="Priority level (1=low, 10=high)")
    size: str = Field(..., description="Size: small, medium, large, xlarge")
    theme: str = Field(..., description="Theme: warm, clean, professional, creative")
    position: int = Field(..., description="Position in dashboard (1-based)")
    layout_type: str = Field(..., description="Layout type: grid, dashboard, kanban, timeline")
    
    # Widget-specific configuration
    config: Dict[str, Any] = Field(..., description="Widget-specific configuration data")
    
    # Data requirements
    data_sources: List[str] = Field(..., description="Data sources this widget needs")
    update_frequency: str = Field(..., description="How often to update: realtime, hourly, daily, weekly")
    
    # Interaction settings
    interactive: bool = Field(..., description="Whether the widget is interactive")
    editable: bool = Field(..., description="Whether the widget can be edited")
    shareable: bool = Field(..., description="Whether the widget can be shared")


class ProjectWidgetsResponse(BaseModel):
    """Response containing individual widget entries for database storage."""
    
    project_id: str = Field(..., description="ID of the project these widgets are for")
    fingerprint_id: str = Field(..., description="ID of the fingerprint used to generate widgets")
    user_id: str = Field(..., description="ID of the user who owns these widgets")
    
    # Global settings (applied to all widgets)
    global_theme: str = Field(..., description="Global theme for all widgets")
    color_scheme: str = Field(..., description="Color scheme: monochrome, colorful, pastel, vibrant")
    font_style: str = Field(..., description="Font style: modern, classic, playful, professional")
    layout_type: str = Field(..., description="Overall layout type: grid, dashboard, kanban, timeline")
    columns: int = Field(..., description="Number of columns in the layout")
    rows: int = Field(..., description="Number of rows in the layout")
    
    # Individual widget entries (each will be a separate database row)
    widgets: List[WidgetEntry] = Field(..., description="List of individual widget entries")
    
    # Metadata
    generated_at: str = Field(..., description="When these widgets were generated")
    version: str = Field(..., description="Version of the widget configuration")
    confidence: float = Field(..., ge=0.0, le=1.0, description="Confidence in widget recommendations")


def create_project_widgets_agent() -> Agent:
    """Create and configure the Project Widgets Agent."""
    
    # Load prompts for the agent
    prompts = load_prompts(type="project_widgets")
    
    # Initialize Gemini client
    client = get_gemini_flash_client()
    
    return Agent(
        name="Project Widgets Agent",
        model=Gemini(
            id="gemini-2.0-flash",
            vertexai=True,
            project_id=GOOGLE_PROJECT_ID,
            location=GOOGLE_LOCATION,
            client=client
        ),
        description=prompts["description"],
        instructions=prompts["instructions"],
        output_schema=ProjectWidgetsResponse,
        parse_response=True,
        add_datetime_to_context=True,
        debug_mode=True
    )


# Create the agent instance
project_widgets_agent = create_project_widgets_agent()
