"""
Agent Factory - Multi-provider agent creation with clean abstractions.

This factory uses a registry pattern to support multiple AI providers.
Adding new providers is as simple as registering them in model_providers.py.

Usage Examples:

    # Google (default)
    agent = create_agent(user_id="user123", agent_type="chat")
    
    # Azure with enum (backward compatible)
    config = AgentConfig(
        agent_type="chat",
        provider=ModelProvider.AZURE,
        model_id="gpt-4o"
    )
    agent = create_agent(user_id="user123", agent_config=config)
    
    # Azure with string (new style)
    config = AgentConfig(
        agent_type="chat",
        provider="azure",
        model_id="gpt-4o"
    )
    agent = create_agent(user_id="user123", agent_config=config)

See model_providers.py for available providers and defaults.
"""
import json
from typing import Optional, Union, Dict, Any, List, Callable
from enum import Enum
from pydantic import BaseModel, field_validator

from agno.agent import Agent
from agno.run.agent import RunEvent
from app.utility import load_prompt
from app.agents.model_providers import (
    get_provider,
    get_default_model,
    ProviderConfig,
)
from app.agents.shared.run_event_logger import run_agent_with_events
from app.models.agent_invocation_models import AgentInvocationConfig, AgentInvocationResult
import logging

logger = logging.getLogger(__name__)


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
    - max_tokens: 1000 (reasonable limit to prevent excessive usage)
    - top_p: 0.9 (maintains quality while allowing diversity)
    - frequency_penalty: 0.3 (reduces repetition for unique output)
    - presence_penalty: 0.2 (encourages new topics and ideas)
    """
    temperature: Optional[float] = 0.8  # Balanced creativity (0.7-1.0 range)
    max_tokens: Optional[int] = 1000  # Reasonable hard limit to prevent excessive token usage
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

    @field_validator('provider', mode='before')
    @classmethod
    def normalize_provider(cls, v):
        """Convert ModelProvider enum to string for internal consistency."""
        if isinstance(v, ModelProvider):
            return v.value
        return v


class AgentInvocation:
    """Lightweight orchestration wrapper for executing agents."""

    def __init__(
        self,
        *,
        agent: Agent,
        invocation_config: AgentInvocationConfig,
        agent_config: AgentConfig,
    ) -> None:
        self._agent = agent
        self._invocation_config = invocation_config
        self._agent_config = agent_config

    def execute(self, *, input: Any, **run_kwargs: Any) -> AgentInvocationResult:
        run_output, events = run_agent_with_events(
            self._agent,
            telemetry_context={
                k: v
                for k, v in {
                    "agentType": self._agent_config.agent_type,
                    "userId": self._invocation_config.user_id,
                    "sessionId": self._invocation_config.session_id,
                    "agentId": getattr(self._agent, "id", None),
                    "agentName": getattr(self._agent, "name", None),
                    **(self._invocation_config.telemetry_context or {}),
                }.items()
                if v is not None
            },
            input=input,
            **run_kwargs,
        )

        return AgentInvocationResult(run_output=run_output, events=events)


def get_provider_credentials(
    provider_name: Union[str, ModelProvider],
    model_id: Optional[str] = None
) -> ProviderConfig:
    """
    Resolve provider configuration using the same logic as agent creation.
    
    Args:
        provider_name: Provider identifier (string or ModelProvider enum)
        model_id: Optional explicit model override
    
    Returns:
        ProviderConfig with credentials and model parameters populated.
    """
    normalized_name = provider_name.value if isinstance(provider_name, ModelProvider) else provider_name
    temp_config = AgentConfig(agent_type="credential_probe", provider=normalized_name, model_id=model_id)
    return _build_provider_config(temp_config)


def create_agent(
    user_id: str, 
    session_id: Optional[str] = None,
    user_info: Optional[Union[str, Dict[str, Any]]] = None,
    agent_type: Optional[str] = None,
    agent_config: Optional[AgentConfig] = None,
    notepad_context: Optional[Dict[str, Any]] = None,
    response_model: Optional[BaseModel] = None,
    additional_context: Optional[Dict[str, Any]] = None,
    **kwargs
) -> Agent:
    """
    Creates a configured agent with multi-provider support (Google, Azure, Grok, AWS).
    
    Parameters:
        user_id: User identifier for agent context
        session_id: Optional session identifier
        user_info: Optional user metadata (dict or JSON string)
        agent_type: Agent type for prompt loading (e.g., "chat", "conversation_title")
        agent_config: Full configuration (takes precedence over agent_type)
        notepad_context: Current notepad content and title for context
        response_model: Optional Pydantic model for structured output
        additional_context: Additional context to include in dependencies
        **kwargs: Additional parameters passed to Agent constructor
    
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

    Returns:
        Configured Agno Agent instance
    """
    # Create config from agent_type if not provided
    if agent_config is None:
        agent_config = AgentConfig(
            agent_type=agent_type or "chat",
            additional_context=additional_context
        )
    
    # Load prompts and merge contexts
    prompts = _load_agent_prompts(agent_config)
    merged_context = {**(agent_config.additional_context or {}), **(additional_context or {})}
    
    # Build agent dependencies
    dependencies = _build_agent_context(
        user_id=user_id,
        session_id=session_id,
        user_info=user_info,
        notepad_context=notepad_context,
        additional_context=merged_context if merged_context else None
    )
    
    # Create model using provider registry
    model = _create_model_from_config(agent_config)
    
    agent_kwargs = {
        'model': model,
        'user_id': user_id,
        'session_id': session_id,
        'dependencies': dependencies,
        # Tool configuration
        'tools': agent_config.tools,
        'tool_choice': agent_config.tool_choice,
        'tool_call_limit': agent_config.tool_call_limit,
        'read_tool_call_history': agent_config.read_tool_call_history,
        'store_tool_messages': agent_config.store_tool_messages,
        'tool_hooks': agent_config.tool_hooks,
        # Agent capabilities
        'enable_agentic_memory': agent_config.enable_agentic_memory,
        'enable_agentic_knowledge_filters': agent_config.enable_agentic_knowledge_filters,
        # Add any additional kwargs that match Agent class attributes
        **{
            k: v for k, v in kwargs.items() 
            if k in Agent.__annotations__ and k not in [
                'model', 'user_id', 'session_id', 'dependencies',
                'tools', 'tool_choice', 'tool_call_limit', 'read_tool_call_history',
                'store_tool_messages', 'tool_hooks', 'enable_agentic_memory',
                'enable_agentic_knowledge_filters'
            ]
        }
    }
    
    # Telemetry defaults (stream + store events on by default unless explicitly overridden)
    stream_default = agent_config.stream if agent_config.stream is not None else True
    store_events_default = agent_config.store_events if agent_config.store_events is not None else True
    agent_kwargs.setdefault('stream', stream_default)
    agent_kwargs.setdefault('store_events', store_events_default)

    if agent_config.stream_intermediate_steps is not None:
        agent_kwargs.setdefault('stream_intermediate_steps', agent_config.stream_intermediate_steps)
    if agent_config.events_to_skip is not None:
        agent_kwargs.setdefault('events_to_skip', agent_config.events_to_skip)
    
    # Add prompts to agent kwargs if they exist
    if 'system' in prompts:
        agent_kwargs['system'] = prompts['system']
    if 'description' in prompts:
        agent_kwargs['description'] = prompts['description']
    if 'instructions' in prompts:
        agent_kwargs['instructions'] = prompts['instructions']

    # Map response_model convenience argument to Agno's output_schema + parsing flags
    if response_model is not None:
        agent_kwargs['output_schema'] = response_model
        # Ensure structured parsing stays enabled unless explicitly overridden in kwargs
        agent_kwargs.setdefault('parse_response', True)

    agent = Agent(**agent_kwargs)

    base_telemetry = {
        "agentType": agent_config.agent_type,
        "userId": user_id,
        "sessionId": session_id,
        "agentId": getattr(agent, "id", None),
        "agentName": getattr(agent, "name", None),
    }

    def _run_with_events(*, telemetry_context: Optional[Dict[str, Any]] = None, **run_kwargs: Any):
        merged_context = {k: v for k, v in base_telemetry.items() if v is not None}
        if telemetry_context:
            merged_context.update({k: v for k, v in telemetry_context.items() if v is not None})
        return run_agent_with_events(agent, telemetry_context=merged_context, **run_kwargs)

    setattr(agent, "run_with_events", _run_with_events)

    return agent


def create_agent_invocation(
    user_id: str,
    session_id: Optional[str] = None,
    *,
    user_info: Optional[Union[str, Dict[str, Any]]] = None,
    agent_type: Optional[str] = None,
    agent_config: Optional[AgentConfig] = None,
    invocation_config: Optional[AgentInvocationConfig] = None,
    notepad_context: Optional[Dict[str, Any]] = None,
    response_model: Optional[BaseModel] = None,
    additional_context: Optional[Dict[str, Any]] = None,
    **kwargs: Any,
) -> AgentInvocation:
    """Convenience helper that returns an invocation wrapper around the agent."""

    invocation_config = invocation_config or AgentInvocationConfig(
        user_id=user_id,
        session_id=session_id,
    )

    base_agent_config = agent_config or AgentConfig(
        agent_type=agent_type or "chat",
        additional_context=additional_context,
    )

    agent = create_agent(
        user_id=user_id,
        session_id=session_id,
        user_info=user_info,
        agent_type=agent_type,
        agent_config=base_agent_config,
        notepad_context=notepad_context,
        response_model=response_model,
        additional_context=additional_context,
        **kwargs,
    )

    return AgentInvocation(
        agent=agent,
        invocation_config=invocation_config,
        agent_config=base_agent_config,
    )


def _load_agent_prompts(agent_config: AgentConfig) -> Dict[str, str]:
    """Load prompts for the agent based on configuration."""
    prompts = {}
    
    for prompt_name in agent_config.required_prompts:
        prompts[prompt_name] = load_prompt(f"{agent_config.agent_type}/{prompt_name}")
    
    if agent_config.custom_prompts:
        prompts.update(agent_config.custom_prompts)
    
    return prompts


def _build_agent_context(
    user_id: str,
    session_id: Optional[str] = None,
    user_info: Optional[Union[str, Dict[str, Any]]] = None,
    notepad_context: Optional[Dict[str, Any]] = None,
    additional_context: Optional[Dict[str, Any]] = None
) -> Dict[str, Any]:
    """Build the context dictionary for the agent."""
    context = {"user_id": user_id}
    
    if session_id:
        context["session_id"] = session_id
    
    if user_info:
        if isinstance(user_info, str):
            if user_info.strip() and user_info.strip().startswith('{'):
                try:
                    context["user_info"] = json.loads(user_info)
                except (json.JSONDecodeError, ValueError):
                    context["user_info"] = {"raw_text": user_info}
            else:
                context["user_info"] = {"raw_text": user_info}
        else:
            context["user_info"] = user_info
    
    if notepad_context:
        context["notepad_context"] = notepad_context
    
    if additional_context:
        context.update(additional_context)
    
    # Chaos injection is now handled in context enrichment service (async)
    # No need for sync injection here
    
    return context


def _build_provider_config(agent_config: AgentConfig) -> ProviderConfig:
    """Create ProviderConfig from AgentConfig without instantiating the model."""
    model_id = agent_config.model_id or get_default_model(agent_config.provider)

    if not model_id:
        raise ValueError(
            f"No model_id specified and no default for provider: {agent_config.provider}"
        )

    settings = agent_config.model_settings or AIModelConfig()

    return ProviderConfig(
        model_id=model_id,
        api_key=agent_config.api_key,
        endpoint=agent_config.endpoint,
        api_version=agent_config.api_version,
        deployment=agent_config.deployment,
        project_id=agent_config.project_id,
        location=agent_config.location,
        aws_access_key=agent_config.aws_access_key,
        aws_secret_key=agent_config.aws_secret_key,
        aws_region=agent_config.aws_region,
        temperature=settings.temperature,
        max_tokens=settings.max_tokens,
        top_p=settings.top_p,
        top_k=settings.top_k,
        frequency_penalty=settings.frequency_penalty,
        presence_penalty=settings.presence_penalty,
        stop=settings.stop,
        stop_sequences=settings.stop_sequences,
        seed=settings.seed,
    )


def _create_model_from_config(agent_config: AgentConfig) -> Any:
    """Create a model instance using the provider registry."""
    provider_config = _build_provider_config(agent_config)

    provider_factory = get_provider(agent_config.provider)
    return provider_factory(provider_config)


# Convenience functions for common agent types
def create_chat_agent(user_id: str, **kwargs) -> Agent:
    """Create a chat agent with default configuration."""
    return create_agent(user_id=user_id, agent_type="chat", **kwargs)


def create_conversation_title_agent(user_id: str, **kwargs) -> Agent:
    """Create a conversation title agent."""
    return create_agent(user_id=user_id, agent_type="conversation_title", **kwargs)


def create_grok_chat_agent(user_id: str, **kwargs) -> Agent:
    """Create a chat agent configured to use the Grok model.
    
    Args:
        user_id: The ID of the user
        **kwargs: Additional arguments to pass to create_agent
        
    Environment Variables:
        GROK_API_KEY: Your Grok API key
        GROK_BASE_URL: The base URL for the Grok API endpoint
        GROK_DEPLOYMENT_NAME: The deployment name for the Grok model (default: grok-4-fast-reasoning)
    """
    config = AgentConfig(
        agent_type="chat",
        provider="grok",
        **{k: v for k, v in kwargs.items() if k != 'agent_config'}
    )
    
    return create_agent(user_id=user_id, agent_config=config)
