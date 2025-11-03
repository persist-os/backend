from typing import Any, Dict, List, Optional

from agno.agent import RunOutput
from pydantic import BaseModel, ConfigDict, Field

from app.models.agno_run_event_model import AgnoRunEvent


class ContextProfile(BaseModel):
    """Declarative knobs for context enrichment."""

    include_user_info: bool = False
    include_shards: bool = False
    include_project_items: bool = False
    include_notepad: bool = False
    include_files: bool = False
    manual_overrides: Dict[str, Any] = Field(default_factory=dict)


class AgentInvocationConfig(BaseModel):
    """Configuration for a single agent execution pipeline."""

    model_config = ConfigDict(populate_by_name=True)

    user_id: str
    session_id: Optional[str] = None
    context_profile: Optional[ContextProfile] = None
    telemetry_context: Optional[Dict[str, Any]] = None
    post_actions: List[str] = Field(default_factory=list)

    # NEW: Universal Prompt System Integration
    project_id: Optional[str] = None  # Enables project-level prompts
    widget_id: Optional[str] = None  # Widget identity for prompt discovery
    widget_config: Optional[Dict[str, Any]] = None  # Widget configuration (familyIdentity, etc.)
    operation: Optional[str] = None  # Operation type (e.g., "information_check", "artifact_generation")
    template_context: Optional[Dict[str, Any]] = None  # Variables for prompt substitution
    use_prompt_blocks: bool = False  # Enable/disable prompt system (backward compatibility)


class AgentInvocationResult(BaseModel):
    """Structured result for an agent invocation."""

    model_config = ConfigDict(arbitrary_types_allowed=True)

    run_output: RunOutput
    events: List[AgnoRunEvent]
