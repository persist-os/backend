"""
Project Models

Pydantic models for projects matching Convex schema.
Based on heycontent-web/convex/types/project.ts
"""

from pydantic import BaseModel, Field, ConfigDict
from typing import Optional, List
from enum import Enum


class ProjectStatus(str, Enum):
    """
    Project lifecycle states (matches Convex schema).
    
    State Transitions:
    - fresh: Just created, waiting for pre-flight answers
    - working: Actively executing widgets
    - stable: No active jobs, can resume anytime
    - sleeping: Budget exceeded, needs user intervention
    - archived: User archived the project
    """
    FRESH = "fresh"
    WORKING = "working"
    STABLE = "stable"
    SLEEPING = "sleeping"
    ARCHIVED = "archived"


class Project(BaseModel):
    """
    Full project model for reading from Convex.
    Matches heycontent-web/convex/types/project.ts Project interface.
    """
    # Convex auto-generated
    id: str = Field(alias="_id")
    creation_time: float = Field(alias="_creationTime")
    
    # Core fields
    user_id: str = Field(alias="userId")
    name: str
    description: Optional[str] = None
    
    # Content ID arrays
    note_ids: Optional[List[str]] = Field(default=None, alias="noteIds")
    conversation_ids: Optional[List[str]] = Field(default=None, alias="conversationIds")
    stardust_ids: Optional[List[str]] = Field(default=None, alias="stardustIds")
    crystal_ids: Optional[List[str]] = Field(default=None, alias="crystalIds")
    shard_ids: Optional[List[str]] = Field(default=None, alias="shardIds")
    
    # AI Intelligence Integration
    fingerprint_id: Optional[str] = Field(default=None, alias="fingerprintId")
    analysis_ids: Optional[List[str]] = Field(default=None, alias="analysisIds")
    
    # Budget Tracking
    daily_llm_budget: Optional[int] = Field(default=50, alias="dailyLlmBudget")
    llm_calls_today: Optional[int] = Field(default=0, alias="llmCallsToday")
    budget_last_reset: Optional[int] = Field(default=None, alias="budgetLastReset")
    is_active: Optional[bool] = Field(default=True, alias="isActive")
    
    # Project Status Lifecycle
    status: Optional[ProjectStatus] = None
    
    # Timestamps
    created_at: int = Field(alias="createdAt")
    updated_at: int = Field(alias="updatedAt")
    
    model_config = ConfigDict(
        populate_by_name=True,
        use_enum_values=True,
        extra='ignore'  # Ignore extra fields from Convex like constellationLayout
    )


class ProjectUpdate(BaseModel):
    """
    Model for updating project fields.
    All fields optional - only include what you want to update.
    """
    name: Optional[str] = None
    description: Optional[str] = None
    status: Optional[ProjectStatus] = None
    daily_llm_budget: Optional[int] = Field(default=None, alias="dailyLlmBudget")
    llm_calls_today: Optional[int] = Field(default=None, alias="llmCallsToday")
    budget_last_reset: Optional[int] = Field(default=None, alias="budgetLastReset")
    is_active: Optional[bool] = Field(default=None, alias="isActive")
    
    model_config = ConfigDict(
        populate_by_name=True,
        use_enum_values=True,
        exclude_none=True  # Don't send None values to Convex
    )

