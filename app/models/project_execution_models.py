"""
Project Execution Plan Models

Minimal models for AI-generated execution plans.
Follows existing Pydantic patterns in models/.
"""

from pydantic import BaseModel, Field, ConfigDict, field_validator
from typing import List, Optional, Dict, Any, Literal


class PlanStep(BaseModel):
    """Single step in execution plan."""
    widget_id: str = Field(..., alias="widgetId", description="Widget to execute")
    widget_title: str = Field(..., alias="widgetTitle", description="Widget display title")
    execution_order: int = Field(..., alias="executionOrder", description="Execution sequence number")
    timing: str = Field(default="now", description="When to execute (now, in_X_minutes, in_X_hours)")
    rationale: str = Field(..., description="Why this widget should run")
    expected_output: str = Field(..., alias="expectedOutput", description="Expected output description")
    dependencies: List[str] = Field(default_factory=list, description="Widget IDs that must complete first")
    skip_recommended: bool = Field(default=False, alias="skipRecommended", description="AI recommends skipping")
    skip_reason: Optional[str] = Field(None, alias="skipReason", description="Why skip is recommended")
    
    model_config = ConfigDict(populate_by_name=True)
    
    @field_validator('timing')
    @classmethod
    def validate_timing(cls, v: str) -> str:
        """Validate and normalize timing format - flexible to accept AI variations."""
        if not v or v.lower() == "now":
            return "now"
        
        # Already correct format - return as is
        if v.startswith("in_") and ("_minutes" in v or "_hours" in v):
            return v
        
        # Normalize common AI variations like "5 minutes", "2 hours", "daily", "weekly"
        v_lower = v.lower().strip()
        
        # Handle "X minutes" → "in_X_minutes"
        if "minute" in v_lower:
            import re
            match = re.search(r'(\d+)\s*minute', v_lower)
            if match:
                return f"in_{match.group(1)}_minutes"
        
        # Handle "X hours" → "in_X_hours"
        if "hour" in v_lower:
            import re
            match = re.search(r'(\d+)\s*hour', v_lower)
            if match:
                return f"in_{match.group(1)}_hours"
        
        # Handle frequency words as relative timing
        if v_lower in ["daily", "day"]:
            return "in_24_hours"
        if v_lower in ["weekly", "week"]:
            return "in_168_hours"
        
        # If all else fails, return as-is (lenient)
        return v
    
    @field_validator('execution_order')
    @classmethod
    def validate_execution_order(cls, v: int) -> int:
        """Validate execution order is positive."""
        if v < 1:
            raise ValueError("Execution order must be >= 1")
        return v


class ExecutionPlan(BaseModel):
    """Complete execution plan for project (full model with all fields)."""
    plan_id: str = Field(..., alias="planId", description="Unique plan identifier")
    user_id: str = Field(..., alias="userId", description="User ID")
    project_id: str = Field(..., alias="projectId", description="Project ID")
    steps: List[PlanStep] = Field(default_factory=list, description="Execution steps")
    total_estimated_duration_minutes: int = Field(..., alias="totalEstimatedDurationMinutes", description="Total estimated duration")
    cognitive_context: Optional[str] = Field(None, alias="cognitiveContext", description="Cognitive field summary")
    created_at: Optional[float] = Field(None, alias="createdAt", description="Creation timestamp")
    status: Optional[str] = Field(None, description="Plan status")
    
    model_config = ConfigDict(populate_by_name=True)


class ExecutionPlanCreate(BaseModel):
    """Creation model - excludes auto-generated fields (plan_id, created_at, status)."""
    user_id: str = Field(..., alias="userId", description="User ID")
    project_id: str = Field(..., alias="projectId", description="Project ID")
    steps: List[PlanStep] = Field(default_factory=list, description="Execution steps")
    total_estimated_duration_minutes: int = Field(..., alias="totalEstimatedDurationMinutes", description="Total estimated duration")
    cognitive_context: Optional[str] = Field(None, alias="cognitiveContext", description="Cognitive field summary")
    # NO plan_id - Convex generates
    # NO created_at - Convex generates
    # NO status - Convex generates
    
    model_config = ConfigDict(populate_by_name=True, use_enum_values=True)


class ExecutionPlanResponse(BaseModel):
    """Response from plan generation."""
    success: bool = Field(..., description="Success flag")
    plan: Optional[ExecutionPlanCreate] = Field(None, description="Generated plan (creation model)")
    error: Optional[str] = Field(None, description="Error message if failed")
    
    model_config = ConfigDict(populate_by_name=True)

