"""
Execution System Models

Defines the contracts for the execution system.
All execution flows through ExecutionConfig.
"""

from enum import Enum
from typing import Optional, Dict, Any, List
from pydantic import BaseModel, Field


class ExecutionScope(str, Enum):
    """What scale of execution?"""
    PROJECT = "project"      # Full project: generate + execute all widgets
    ASSIGNMENT = "assignment"  # Coordinate existing widgets
    WIDGET = "widget"        # Single widget execution
    ARTIFACT = "artifact"    # Single artifact operation (future)


class ExecutionMode(str, Enum):
    """How should execution behave?"""
    GENERATE = "generate"    # Create new (widgets, artifacts)
    UPDATE = "update"        # Modify existing
    COORDINATE = "coordinate"  # Orchestrate multiple
    EXECUTE = "execute"      # Run single item
    PREFLIGHT = "preflight"  # Generate questions (future)


class ExecutionConfig(BaseModel):
    """
    Universal execution configuration.
    
    This ONE config replaces all separate runner configs.
    
    Examples:
        # Generate project widgets
        ExecutionConfig(
            scope=ExecutionScope.PROJECT,
            mode=ExecutionMode.GENERATE,
            user_id="user123",
            project_id="proj123",
            fingerprint_id="fp123",
            auto_execute=True
        )
        
        # Coordinate assignment
        ExecutionConfig(
            scope=ExecutionScope.ASSIGNMENT,
            mode=ExecutionMode.COORDINATE,
            user_id="user123",
            project_id="proj123",
            check_budget=True
        )
        
        # Execute single widget
        ExecutionConfig(
            scope=ExecutionScope.WIDGET,
            mode=ExecutionMode.EXECUTE,
            user_id="user123",
            project_id="proj123",
            widget_id="widget123"
        )
    """
    # WHAT to execute
    scope: ExecutionScope
    mode: ExecutionMode
    
    # WHO (required)
    user_id: str = Field(..., min_length=1)
    project_id: str = Field(..., min_length=1)
    
    # WHAT (specific targets - optional based on scope)
    widget_id: Optional[str] = None
    artifact_id: Optional[str] = None
    fingerprint_id: Optional[str] = None
    
    # CONTEXT
    enrichment_profile: str = "standard"  # minimal, standard, full, specialized
    user_preferences: Optional[Dict[str, Any]] = None
    execution_prompt: Optional[str] = None
    
    # COORDINATION
    auto_execute: bool = True  # Auto-trigger after generation?
    check_budget: bool = True
    enable_collaboration: bool = False  # Widget-to-widget (future)
    
    # AGENT SETTINGS (like AgentConfig)
    provider: str = "google"
    model_id: str = "gemini-2.0-flash-exp"
    telemetry_context: Optional[Dict[str, Any]] = None


class ExecutionDecision(BaseModel):
    """
    A decision made by the Decision Engine.
    
    The brain's output: "Here's what the project should do next."
    """
    action: str  # "generate_widgets", "execute_widgets", "sleep", "stable", etc.
    reason: str  # Why this decision was made
    
    # Optional action-specific data
    widgets: Optional[List[str]] = None  # Widget IDs to execute
    questions: Optional[List[str]] = None  # Questions to ask user
    pairs: Optional[List[Dict[str, str]]] = None  # A2A coordination pairs
    
    # Metadata
    timestamp: Optional[int] = None
    project_status: Optional[str] = None


class ExecutionResult(BaseModel):
    """
    Result of an execution.
    
    Returned by execute() and used by Decision Engine.
    """
    success: bool
    data: Optional[Dict[str, Any]] = None
    error: Optional[str] = None
    summary: str = ""
    
    # Metadata
    execution_time_ms: Optional[int] = None
    config: Optional[ExecutionConfig] = None

