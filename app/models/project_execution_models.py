"""
Project Execution Plan Models

Minimal models for AI-generated execution plans.
Follows existing Pydantic patterns in models/.
"""

from pydantic import BaseModel, Field, ConfigDict
from typing import List, Optional, Dict, Any, Literal


class PlanStep(BaseModel):
    """Single step in execution plan."""
    widget_id: str = Field(..., alias="widgetId", description="Widget to execute")
    execution_order: int = Field(..., alias="executionOrder", description="Execution sequence number")
    timing: str = Field(default="now", description="When to execute (now, in_X_minutes, in_X_hours)")
    rationale: str = Field(..., description="Why this widget should run")
    expected_output: str = Field(..., alias="expectedOutput", description="Expected output description")
    dependencies: List[str] = Field(default_factory=list, description="Widget IDs that must complete first")
    skip_recommended: bool = Field(default=False, alias="skipRecommended", description="AI recommends skipping")
    skip_reason: Optional[str] = Field(None, alias="skipReason", description="Why skip is recommended")
    
    model_config = ConfigDict(populate_by_name=True)


class ExecutionPlan(BaseModel):
    """Complete execution plan for project."""
    plan_id: str = Field(..., alias="planId", description="Unique plan identifier")
    user_id: str = Field(..., alias="userId", description="User ID")
    project_id: str = Field(..., alias="projectId", description="Project ID")
    steps: List[PlanStep] = Field(default_factory=list, description="Execution steps")
    total_estimated_duration_minutes: int = Field(..., alias="totalEstimatedDurationMinutes", description="Total estimated duration")
    cognitive_context: Optional[str] = Field(None, alias="cognitiveContext", description="Cognitive field summary")
    created_at: Optional[float] = Field(None, alias="createdAt", description="Creation timestamp")
    
    model_config = ConfigDict(populate_by_name=True)


class ExecutionPlanResponse(BaseModel):
    """Response from plan generation."""
    success: bool = Field(..., description="Success flag")
    plan: Optional[ExecutionPlan] = Field(None, description="Generated plan")
    error: Optional[str] = Field(None, description="Error message if failed")
    
    model_config = ConfigDict(populate_by_name=True)

