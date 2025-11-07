"""
Orchestrator Models - Structured output for widget orchestration decisions
"""
from pydantic import BaseModel, Field
from typing import Optional, List, Literal, Dict, Any


class WidgetAction(BaseModel):
    """Widget action decision from orchestrator."""
    
    action: Literal["create", "update", "none"] = Field(
        description="Action to take: create new widget, update existing, or no action"
    )
    
    # For CREATE action
    widget_name: Optional[str] = Field(
        default=None,
        description="Name of widget to create (if action=create)"
    )
    mission: Optional[str] = Field(
        default=None,
        description="Mission statement for the widget (if action=create)"
    )
    capabilities: Optional[List[str]] = Field(
        default=None,
        description="Artifact types: report, analysis, structured_list, timeline, tracker, summary (if action=create)"
    )
    
    # For UPDATE action
    widget_id: Optional[str] = Field(
        default=None,
        description="ID of existing widget to update (if action=update)"
    )
    update_reason: Optional[str] = Field(
        default=None,
        description="Why the widget should be updated (if action=update)"
    )
    
    # Common
    estimated_completion_minutes: Optional[int] = Field(
        default=None,
        description="Estimated time to completion in minutes"
    )


class OrchestratorDecision(BaseModel):
    """Structured output from orchestrator analysis."""
    
    # User-facing message (gets posted to chat)
    progress_message: str = Field(
        description="Natural language progress update for the user (3-5 sentences)"
    )
    
    # Widget action decision
    widget_action: WidgetAction = Field(
        description="Decision about widget creation, update, or no action"
    )
    
    # Fingerprint insights (always provide if you detect new project insights)
    fingerprint_insights: Optional[List[Dict[str, Any]]] = Field(
        default=None,
        description="New insights to append to fingerprint. Provide whenever you detect new goals, constraints, timeline, requirements, or context. Each insight must have: insight (text), category (goals/constraints/timeline/requirements/context/people), and optionally tags (array of strings). Omit if no new insights detected."
    )
    
    should_update_cognitive_field: bool = Field(
        default=False,
        description="Whether to trigger cognitive field layer update based on new patterns detected"
    )
    
    # Internal metadata
    analysis_summary: str = Field(
        description="Brief internal summary of what was analyzed"
    )

