from __future__ import annotations  # 🔮 ORACLE: Fix Pydantic forward reference issue

from typing import Any, Dict, List, Optional, TYPE_CHECKING

from agno.agent import RunOutput
from agno.session.summary import SessionSummary  # Import for Pydantic forward reference resolution
from pydantic import BaseModel, ConfigDict, Field

from app.models.agno_run_event_model import AgnoRunEvent

# Import FeedbackSignals at module level for model_rebuild() to resolve forward reference
from app.models.feedback_models import FeedbackSignals


class ContextProfile(BaseModel):
    """Declarative knobs for context enrichment."""

    include_user_info: bool = False
    include_shards: bool = False
    include_stardust: bool = False
    include_project_items: bool = False
    include_notepad: bool = False
    include_files: bool = False
    include_artifacts: bool = False
    manual_overrides: Dict[str, Any] = Field(default_factory=dict)
    retrieval_strategy: Optional[str] = None  # Agent type for strategy-based retrieval (e.g., "chat", "orchestrator")


class AgentInvocationConfig(BaseModel):
    """Configuration for a single agent execution pipeline.
    
    ALL PROMPTS LOADED FROM CONVEX - Universal Prompt System is always enabled.
    """

    model_config = ConfigDict(populate_by_name=True)

    user_id: str
    session_id: Optional[str] = None
    context_profile: Optional[ContextProfile] = None
    telemetry_context: Optional[Dict[str, Any]] = None
    post_actions: List[str] = Field(default_factory=list)

    # Universal Prompt System Integration (ALWAYS ENABLED)
    project_id: Optional[str] = None  # Enables project-level prompts
    widget_id: Optional[str] = None  # Widget identity for prompt discovery
    widget_config: Optional[Dict[str, Any]] = None  # Widget configuration (familyIdentity, etc.)
    operation: Optional[str] = None  # Operation type (e.g., "information_check", "artifact_generation")
    template_context: Optional[Dict[str, Any]] = None  # Variables for prompt substitution
    artifact_type: Optional[str] = None  # Artifact type for loading artifact-specific prompts (e.g., "report", "structured_list")
    agent_id: Optional[str] = None  # Agent ID for agent-specific prompts (filters prompts by agent_id tag)


class AgentInvocationResult(BaseModel):
    """Structured result for an agent invocation.
    
    🔮 ORACLE PHASE 1: Now provides metrics access.
    """

    model_config = ConfigDict(arbitrary_types_allowed=True)

    run_output: RunOutput
    events: List[AgnoRunEvent]
    feedback_signals: Optional[FeedbackSignals] = None  # Optional feedback signals extracted from interaction
    
    @property
    def output_data(self):
        """Convenience property to access the actual output content/data."""
        return self.run_output.content if self.run_output else None
    
    @property
    def metrics(self) -> Optional[Dict[str, int]]:
        """
        Convenience property to access LLM metrics (token counts).
        
        🔮 ORACLE: Extracts metrics from RunOutput for usage tracking.
        
        Returns:
            Dict with input_tokens, output_tokens, total_tokens if available, None otherwise
        """
        from app.utils.runoutput_utils import extract_metrics_from_runoutput
        return extract_metrics_from_runoutput(self.run_output)


# Rebuild model to resolve forward references from agno library
AgentInvocationResult.model_rebuild()
