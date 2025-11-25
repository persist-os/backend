"""
Agent Factory Utilities - Helper functions for agent creation.

Extracted utilities for:
- Context building and enrichment
- Provider configuration management

NOTE: All prompts now loaded from Convex via Universal Prompt System.
No more .txt file loading.
"""
import json
from typing import Optional, Union, Dict, Any, TYPE_CHECKING
import logging

from app.agents.model_providers import get_provider, ProviderConfig

if TYPE_CHECKING:
    from app.agents.agent_registry import AIModelConfig

logger = logging.getLogger(__name__)


def build_agent_context(
    user_id: str,
    session_id: Optional[str] = None,
    user_info: Optional[Union[str, Dict[str, Any]]] = None,
    notepad_context: Optional[Dict[str, Any]] = None,
    additional_context: Optional[Dict[str, Any]] = None
) -> Dict[str, Any]:
    """Build the context dictionary for the agent.
    
    Args:
        user_id: User identifier
        session_id: Optional session identifier
        user_info: Optional user metadata (dict or JSON string)
        notepad_context: Current notepad content and title
        additional_context: Additional context to merge
        
    Returns:
        Complete context dictionary for agent dependencies
    """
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
    
    return context


def build_provider_config(
    provider: str,
    model_id: Optional[str] = None,
    model_settings: Optional['AIModelConfig'] = None,
    api_key: Optional[str] = None,
    endpoint: Optional[str] = None,
    api_version: Optional[str] = None,
    deployment: Optional[str] = None,
    project_id: Optional[str] = None,
    location: Optional[str] = None,
    aws_access_key: Optional[str] = None,
    aws_secret_key: Optional[str] = None,
    aws_region: Optional[str] = None,
) -> ProviderConfig:
    """Create ProviderConfig from parameters without instantiating the model.
    
    Args:
        provider: Provider name (e.g., "google", "azure")
        model_id: Specific model ID (uses provider default if None)
        model_settings: Optional AIModelConfig with generation parameters
        api_key: Provider API key
        endpoint: Provider endpoint URL
        api_version: API version string
        deployment: Deployment name (Azure)
        project_id: GCP project ID
        location: GCP location
        aws_access_key: AWS access key
        aws_secret_key: AWS secret key
        aws_region: AWS region
        
    Returns:
        Complete ProviderConfig ready for model instantiation
    """
    # model_id should already be resolved from agent registry before this function is called
    # For credential probing (resolve_provider_config), we allow None and use simple provider defaults
    if not model_id:
        # Simple provider-level defaults for credential probing only (not agent creation)
        provider_defaults = {
            "google": "gemini-2.0-flash",
            "azure": "gpt-4o",
            "aws": "claude-3-5-sonnet-20241022-v2:0",
            "grok": "grok-4-fast-reasoning",
        }
        resolved_model_id = provider_defaults.get(provider)
        if not resolved_model_id:
            raise ValueError(
                f"model_id is required for provider '{provider}'. "
                f"Defaults should come from agent_registry for agent creation."
            )
    else:
        resolved_model_id = model_id
    
    # Import here to avoid circular dependency
    from app.agents.agent_registry import AIModelConfig
    settings = model_settings or AIModelConfig()
    
    return ProviderConfig(
        model_id=resolved_model_id,
        api_key=api_key,
        endpoint=endpoint,
        api_version=api_version,
        deployment=deployment,
        project_id=project_id,
        location=location,
        aws_access_key=aws_access_key,
        aws_secret_key=aws_secret_key,
        aws_region=aws_region,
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


def create_model_from_provider_config(provider: str, provider_config: ProviderConfig) -> Any:
    """Create a model instance using the provider registry.
    
    Args:
        provider: Provider name (e.g., "google", "azure")
        provider_config: Complete ProviderConfig with all parameters
        
    Returns:
        Instantiated model ready for agent use
    """
    provider_factory = get_provider(provider)
    return provider_factory(provider_config)

