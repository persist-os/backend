"""
Agent Factory - Multi-provider agent creation with clean abstractions.

Usage Examples:

    # Google (default)
    agent = create_agent(user_id="user123", agent_type="chat")
    
    # Azure
    config = AgentConfig(
        agent_type="chat",
        provider=ModelProvider.AZURE,
        azure_api_key="your-key",
        azure_endpoint="https://your-endpoint.azure.com"
    )
    agent = create_agent(user_id="user123", agent_config=config)
    
    # Custom model
    config = AgentConfig(
        agent_type="chat",
        provider=ModelProvider.GOOGLE,
        model_id="gemini-1.5-pro"
    )
    agent = create_agent(user_id="user123", agent_config=config)

Defaults:
    - Google: gemini-2.0-flash
    - Azure: gpt-4o
"""
import json
from typing import Optional, Union, Dict, Any, List
from enum import Enum

from agno.agent import Agent
from agno.models.google import Gemini
from agno.models.azure import AzureOpenAI
from pydantic import BaseModel

from app.config import (
    GOOGLE_PROJECT_ID,
    GOOGLE_LOCATION,
    AZURE_API_KEY,
    AZURE_ENDPOINT,
    AZURE_API_VERSION,
    AZURE_DEPLOYMENT_NAME,
    AZURE_MODEL_NAME,
)
from app.utility import load_prompt
from app.agents.gemini_flash_utils import get_gemini_flash_client
import logging
logger = logging.getLogger(__name__)


class ModelProvider(str, Enum):
    """Supported model providers."""
    GOOGLE = "google"
    AZURE = "azure"


class AgentConfig(BaseModel):
    """Configuration for agent creation."""
    agent_type: str
    provider: ModelProvider = ModelProvider.GOOGLE
    model_id: Optional[str] = None  # Auto-selected based on provider if None
    debug_mode: bool = False
    add_datetime_to_context: bool = True
    required_prompts: List[str] = ["description", "instructions"]
    custom_prompts: Optional[Dict[str, str]] = None
    additional_context: Optional[Dict[str, Any]] = None
    # Azure-specific configuration
    azure_api_key: Optional[str] = None
    azure_endpoint: Optional[str] = None
    azure_api_version: Optional[str] = None
    # Optional: allow passing an explicit Azure deployment/model
    azure_deployment: Optional[str] = None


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
    Creates a configured agent with the specified provider (Google or Azure).
    
    Parameters:
        user_id: User identifier for agent context.
        session_id: Optional session identifier.
        user_info: Optional user metadata.
        agent_type: Agent type for prompt loading (e.g., "chat", "conversation_title").
        agent_config: Full configuration (takes precedence over agent_type).
        notepad_context: Current notepad content and title for context.
        response_model: Optional Pydantic model for structured output.
        additional_context: Additional context to include in dependencies.
        **kwargs: Additional parameters passed to Agent constructor.

    Returns:
        Configured Agno Agent instance.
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
    
    # Create model and build agent
    return Agent(
        model=_create_model(agent_config),
        user_id=user_id,
        session_id=session_id,
        description=prompts.get('description', ''),
        instructions=prompts.get('instructions', ''),
        debug_mode=agent_config.debug_mode,
        add_datetime_to_context=agent_config.add_datetime_to_context,
        dependencies=dependencies,
        output_schema=response_model,
        **kwargs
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
            # Only try to parse JSON if the string is not empty and looks like JSON
            if user_info.strip() and user_info.strip().startswith('{'):
                try:
                    context["user_info"] = json.loads(user_info)
                except (json.JSONDecodeError, ValueError):
                    # If JSON parsing fails, treat as plain text
                    context["user_info"] = {"raw_text": user_info}
            else:
                # Empty string or non-JSON text, treat as plain text
                context["user_info"] = {"raw_text": user_info}
        else:
            context["user_info"] = user_info
    
    if notepad_context:
        context["notepad_context"] = notepad_context
    
    if additional_context:
        context.update(additional_context)
    
    return context


# Model defaults per provider
_MODEL_DEFAULTS = {
    ModelProvider.GOOGLE: "gemini-2.5-flash-lite",
    ModelProvider.AZURE: "gpt-4o"
}


def _create_google_model(model_id: str):
    """Create a Gemini model instance."""
    return Gemini(
        id=model_id,
        vertexai=True,
        project_id=GOOGLE_PROJECT_ID,
        location=GOOGLE_LOCATION,
        client=get_gemini_flash_client()
    )


def _create_azure_model(config: AgentConfig):
    """Create an Azure OpenAI model instance using .env-backed defaults.

    Prefers AgentConfig values when provided; otherwise falls back to app.config globals
    loaded from .env. The `id`/`azure_deployment` should match your Azure deployment name
    per docs: https://docs.agno.com/concepts/models/azure-openai
    """
    api_key = config.azure_api_key or AZURE_API_KEY
    endpoint = config.azure_endpoint or AZURE_ENDPOINT
    api_version = config.azure_api_version or AZURE_API_VERSION

    # Deployment selection: must be an Azure deployment name
    # Prefer explicit azure_deployment; fall back to AZURE_DEPLOYMENT_NAME from .env
    deployment = config.azure_deployment or AZURE_DEPLOYMENT_NAME

    if not api_key or not endpoint:
        raise ValueError("Azure provider requires AZURE_API_KEY and AZURE_ENDPOINT (loaded from .env)")
    if not deployment:
        raise ValueError(
            "AzureOpenAI requires a deployment name. Set AgentConfig.azure_deployment or AZURE_DEPLOYMENT_NAME in .env."
        )

    # Log configuration context (no secrets)
    try:
        logger.info(
            f"[AgentFactory] Using Azure OpenAI - endpoint='{endpoint}', deployment='{deployment}', api_version='{api_version}'"
        )
    except Exception:
        pass

    return AzureOpenAI(
        id=deployment,
        azure_deployment=deployment,
        azure_endpoint=endpoint,
        api_key=api_key,
        api_version=api_version,
    )


def _create_model(agent_config: AgentConfig):
    """Create a model instance based on the configured provider."""
    model_id = agent_config.model_id or _MODEL_DEFAULTS[agent_config.provider]
    
    if agent_config.provider == ModelProvider.GOOGLE:
        return _create_google_model(model_id)
    elif agent_config.provider == ModelProvider.AZURE:
        return _create_azure_model(agent_config)
    else:
        raise ValueError(f"Unsupported provider: {agent_config.provider}")


# Convenience functions for common agent types
def create_chat_agent(user_id: str, **kwargs) -> Agent:
    """Create a chat agent with default configuration."""
    return create_agent(user_id=user_id, agent_type="chat", **kwargs)


def create_conversation_title_agent(user_id: str, **kwargs) -> Agent:
    """Create a conversation title agent."""
    return create_agent(user_id=user_id, agent_type="conversation_title", **kwargs)
