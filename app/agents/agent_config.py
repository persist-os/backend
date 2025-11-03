"""
Agent Configuration Models - Configuration classes for agent creation.

Contains all configuration-related models used by the agent factory.
"""
from typing import Optional, Union, Dict, Any, List, Callable, TYPE_CHECKING
from enum import Enum
from pydantic import BaseModel, field_validator

from agno.agent import RunEvent

if TYPE_CHECKING:
    from app.models.agent_invocation_models import ContextProfile


class ModelProvider(str, Enum):
    """Supported model providers (backward compatibility)."""
    GOOGLE = "google"
    AZURE = "azure"
    GROK = "grok"
    AWS = "aws"


class AIModelConfig(BaseModel):
    """Configuration for AI model generation parameters.
    
    Optimized defaults for unique generation and creativity:
    - temperature: 0.8 (balanced creativity without being too random)
    - max_tokens: 8000 (enough for complex JSON structures)
    - top_p: 0.9 (maintains quality while allowing diversity)
    - frequency_penalty: 0.3 (reduces repetition for unique output)
    - presence_penalty: 0.2 (encourages new topics and ideas)
    """
    temperature: Optional[float] = 0.8  # Balanced creativity (0.7-1.0 range)
    max_tokens: Optional[int] = 8000  # INCREASED: Complex JSON needs more tokens
    top_p: Optional[float] = 0.9  # Maintains quality while allowing diversity
    top_k: Optional[int] = None
    frequency_penalty: Optional[float] = 0.3  # Reduces repetition for unique output
    presence_penalty: Optional[float] = 0.2  # Encourages new topics and ideas
    stop: Optional[Union[str, List[str]]] = None
    stop_sequences: Optional[List[str]] = None
    seed: Optional[int] = None


class AgentConfig(BaseModel):
    """Configuration for agent creation.
    
    Provider Configuration:
    - provider: Provider name as string or ModelProvider enum (e.g., "google", ModelProvider.AZURE)
    - model_id: Specific model to use (defaults to provider's default)
    - api_key, endpoint, deployment: Provider-specific connection details
    
    Tool Configuration:
    - tools: List of tools to make available to the agent
    - tool_choice: Controls which tool is called ('none', 'auto', or specific config)
    - tool_call_limit: Maximum number of tool calls allowed per run
    - read_tool_call_history: Allow agent to read tool call history
    - store_tool_messages: Whether to store tool messages in run output
    - tool_hooks: List of middleware functions to call around tool calls
    
    Agent Capabilities:
    - enable_agentic_memory: Allow agent to manage user memories
    - enable_agentic_knowledge_filters: Allow agent to choose knowledge filters
    
    Pipeline Configuration (NEW):
    - context_profile: Declarative context enrichment configuration
    - telemetry_context: Additional telemetry metadata to attach to events
    - post_actions: List of post-processing actions to run after agent execution
    - output_schema: Expected output schema for structured responses
    """
    agent_type: str
    provider: Union[str, ModelProvider] = ModelProvider.GOOGLE  # Provider name or enum
    model_id: Optional[str] = None  # Auto-selected from provider defaults if None
    debug_mode: bool = False
    add_datetime_to_context: bool = True
    required_prompts: List[str] = ["description", "instructions"]
    custom_prompts: Optional[Dict[str, str]] = None
    additional_context: Optional[Dict[str, Any]] = None
    
    # Tool configuration (all disabled by default)
    tools: Optional[List[Any]] = None
    tool_choice: Optional[Union[str, Dict[str, Any]]] = "none"
    tool_call_limit: Optional[int] = None
    read_tool_call_history: bool = False
    store_tool_messages: bool = False
    tool_hooks: Optional[List[Callable]] = None
    
    # Agent capabilities (all disabled by default)
    enable_agentic_memory: bool = False
    enable_agentic_knowledge_filters: bool = False
    
    # Model generation settings
    model_settings: Optional[AIModelConfig] = None
    
    # Generic provider configuration (works for all providers)
    api_key: Optional[str] = None
    endpoint: Optional[str] = None
    api_version: Optional[str] = None
    deployment: Optional[str] = None
    project_id: Optional[str] = None
    location: Optional[str] = None
    # AWS-specific configuration
    aws_access_key: Optional[str] = None
    aws_secret_key: Optional[str] = None
    aws_region: Optional[str] = None
    
    # Telemetry & streaming controls
    stream: Optional[bool] = None
    stream_intermediate_steps: Optional[bool] = None
    store_events: Optional[bool] = None
    events_to_skip: Optional[List[RunEvent]] = None
    
    # Pipeline configuration (NEW - for unified execution)
    context_profile: Optional['ContextProfile'] = None
    telemetry_context: Optional[Dict[str, Any]] = None
    post_actions: List[str] = []
    output_schema: Optional[type[BaseModel]] = None

    @field_validator('provider', mode='before')
    @classmethod
    def normalize_provider(cls, v):
        """Convert ModelProvider enum to string for internal consistency."""
        if isinstance(v, ModelProvider):
            return v.value
        return v


# Rebuild model after ContextProfile is imported
try:
    from app.models.agent_invocation_models import ContextProfile
    AgentConfig.model_rebuild()
except ImportError:
    # ContextProfile not available yet (during initial import)
    pass

