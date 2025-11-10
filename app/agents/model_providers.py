"""
Model Provider Registry - Clean abstraction for multi-provider agent models.

This module implements a registry pattern for AI model providers, making it trivial
to add new providers without modifying core factory logic.

Usage - Adding a new provider:

    @register_provider("openai")
    def create_openai_model(config: ProviderConfig) -> Any:
        return OpenAI(
            id=config.model_id,
            api_key=config.api_key
        )

Usage - Using providers:

    provider = get_provider("google")
    model = provider.create(config)
"""
from typing import Dict, Callable, Any, Optional, Protocol
from dataclasses import dataclass
from enum import Enum
import os
import logging

from agno.models.google import Gemini
from agno.models.azure.ai_foundry import AzureAIFoundry
from agno.models.azure.openai_chat import AzureOpenAI
from agno.models.aws.claude import Claude as AWSClaude

from app.config import (
    GOOGLE_PROJECT_ID,
    GOOGLE_LOCATION,
)
from .azure_registry import azure_registry, get_azure_deployment_name, get_azure_model_config
from app.agents.gemini_flash_utils import get_gemini_flash_client

logger = logging.getLogger(__name__)


# ============================================================================
# CONFIGURATION
# ============================================================================

@dataclass
class ProviderConfig:
    """Unified configuration for all model providers."""
    model_id: str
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
    # Model generation settings
    temperature: Optional[float] = None
    max_tokens: Optional[int] = None
    top_p: Optional[float] = None
    top_k: Optional[int] = None
    frequency_penalty: Optional[float] = None
    presence_penalty: Optional[float] = None
    stop: Optional[Any] = None
    stop_sequences: Optional[list] = None
    seed: Optional[int] = None


class ModelProviderProtocol(Protocol):
    """Protocol defining the interface for model provider factories."""
    def create(self, config: ProviderConfig) -> Any:
        """Create a model instance from configuration."""
        ...


# ============================================================================
# PROVIDER REGISTRY
# ============================================================================

_PROVIDER_REGISTRY: Dict[str, Callable[[ProviderConfig], Any]] = {}
_PROVIDER_DEFAULTS: Dict[str, str] = {}


def register_provider(
    provider_name: str, 
    default_model: Optional[str] = None
):
    """
    Decorator to register a model provider factory function.
    
    Args:
        provider_name: Unique identifier for the provider (e.g., "google", "azure")
        default_model: Default model ID to use if none specified
    
    Example:
        @register_provider("google", default_model="gemini-2.5-flash-lite")
        def create_google_model(config: ProviderConfig) -> Any:
            return Gemini(id=config.model_id, ...)
    """
    def decorator(factory_func: Callable[[ProviderConfig], Any]):
        _PROVIDER_REGISTRY[provider_name] = factory_func
        if default_model:
            _PROVIDER_DEFAULTS[provider_name] = default_model
        return factory_func
    return decorator


def get_provider(provider_name: str) -> Callable[[ProviderConfig], Any]:
    """Get a registered provider factory by name."""
    if provider_name not in _PROVIDER_REGISTRY:
        available = ", ".join(_PROVIDER_REGISTRY.keys())
        raise ValueError(
            f"Unknown provider: {provider_name}. "
            f"Available providers: {available}"
        )
    return _PROVIDER_REGISTRY[provider_name]


def get_default_model(provider_name: str) -> Optional[str]:
    """Get the default model ID for a provider."""
    return _PROVIDER_DEFAULTS.get(provider_name)


def list_providers() -> list[str]:
    """List all registered providers."""
    return list(_PROVIDER_REGISTRY.keys())


# ============================================================================
# PROVIDER IMPLEMENTATIONS
# ============================================================================

@register_provider("google", default_model="gemini-2.0-flash")
def create_google_model(config: ProviderConfig) -> Gemini:
    """Create a Google Gemini model instance."""
    return Gemini(
        id=config.model_id,
        vertexai=True,
        project_id=config.project_id or GOOGLE_PROJECT_ID,
        location=config.location or GOOGLE_LOCATION,
        client=get_gemini_flash_client()
    )


def _create_azure_foundry_model(
    config: ProviderConfig,
    provider_name: str,
    env_api_key: Optional[str],
    env_endpoint: Optional[str],
    model_id: str,
) -> AzureAIFoundry:
    """
    Shared helper for Azure AI Foundry-based providers.
    
    This helper reduces code duplication for providers that use Azure AI Foundry
    infrastructure (Azure, Grok, etc.).
    
    Args:
        config: Provider configuration
        provider_name: Display name of the provider (for logging)
        env_api_key: API key from environment variables (fallback)
        env_endpoint: Endpoint from environment variables (fallback)
        model_id: The model ID to look up in the registry
    """
    # Get model configuration from registry
    try:
        model_config = azure_registry.get_model_config(model_id)
    except ValueError as e:
        raise ValueError(f"{provider_name} model '{model_id}' not found in registry") from e
    
    # Use config values or fall back to environment variables
    api_key = config.api_key or env_api_key
    endpoint = config.endpoint or env_endpoint
    api_version = config.api_version or "2024-06-01"
    
    # Get the deployment name from the registry
    deployment = model_config.deployment_name
    
    if not api_key or not endpoint:
        raise ValueError(
            f"{provider_name} requires api_key and endpoint to be provided either "
            "through config or environment variables"
        )

    # Format the endpoint if needed
    endpoint = _format_azure_endpoint(endpoint, deployment)

    logger.info(
        f"Initializing {provider_name} model with deployment: {deployment}"
    )
    
    # Use model-specific max_tokens if not overridden in config
    max_tokens = config.max_tokens or model_config.max_tokens

    return AzureAIFoundry(
        id=deployment,
        api_key=api_key,
        azure_endpoint=endpoint,
        api_version=api_version,
        temperature=config.temperature,
        max_tokens=max_tokens,
        top_p=config.top_p,
        frequency_penalty=config.frequency_penalty,
        presence_penalty=config.presence_penalty,
        stop=config.stop,
        seed=config.seed,
    )


@register_provider("azure", default_model="gpt-4o")
def create_azure_model(config: ProviderConfig) -> AzureAIFoundry:
    """Create an Azure AI Foundry model instance.
    
    This uses the model_id from the config to look up the model configuration
    in the Azure model registry.
    """
    from app.config import AZURE_API_KEY, AZURE_ENDPOINT
    
    model_id = config.model_id or "gpt-4o"  # Default to gpt-4o if not specified
    return _create_azure_foundry_model(
        config=config,
        provider_name="Azure AI",
        env_api_key=AZURE_API_KEY,
        env_endpoint=AZURE_ENDPOINT,
        model_id=model_id
    )


@register_provider("grok", default_model="grok-4-fast-reasoning")
def create_grok_model(config: ProviderConfig) -> AzureAIFoundry:
    """Create a Grok model instance via Azure AI Foundry."""
    from app.config import AZURE_API_KEY, AZURE_ENDPOINT
    
    return _create_azure_foundry_model(
        config=config,
        provider_name="Grok",
        env_api_key=AZURE_API_KEY,
        env_endpoint=AZURE_ENDPOINT,
        model_id="grok-4-fast-reasoning"
    )


@register_provider("gpt41nano", default_model="gpt-4.1-nano")
def create_gpt41nano_model(config: ProviderConfig) -> AzureAIFoundry:
    """Create a GPT-4.1-Nano model instance via Azure AI Foundry."""
    from app.config import AZURE_API_KEY, AZURE_ENDPOINT
    
    return _create_azure_foundry_model(
        config=config,
        provider_name="GPT-4.1-Nano",
        env_api_key=AZURE_API_KEY,
        env_endpoint=AZURE_ENDPOINT,
        model_id="gpt-4.1-nano"
    )


@register_provider("gpt41mini", default_model="gpt-4.1-mini")
def create_gpt41mini_model(config: ProviderConfig) -> AzureAIFoundry:
    """Create a GPT-4.1-Mini model instance via Azure AI Foundry."""
    from app.config import AZURE_API_KEY, AZURE_ENDPOINT
    
    return _create_azure_foundry_model(
        config=config,
        provider_name="GPT-4.1-Mini",
        env_api_key=AZURE_API_KEY,
        env_endpoint=AZURE_ENDPOINT,
        model_id="gpt-4.1-mini"
    )


@register_provider("phi4", default_model="phi-4")
def create_phi4_model(config: ProviderConfig) -> AzureAIFoundry:
    """Create a Phi-4 model instance via Azure AI Foundry."""
    from app.config import AZURE_API_KEY, AZURE_ENDPOINT, PHI4_DEPLOYMENT
    
    return _create_azure_foundry_model(
        config=config,
        provider_name="Phi-4",
        env_api_key=AZURE_API_KEY,
        env_endpoint=AZURE_ENDPOINT,
        model_id="phi-4"
    )


@register_provider("llama4scout", default_model="llama-4-scout-17b-16e")
def create_llama4scout_model(config: ProviderConfig) -> AzureAIFoundry:
    """Create a Llama-4-Scout 17B 16E model instance via Azure AI Foundry."""
    from app.config import AZURE_API_KEY, AZURE_ENDPOINT
    
    return _create_azure_foundry_model(
        config=config,
        provider_name="Llama-4-Scout",
        env_api_key=AZURE_API_KEY,
        env_endpoint=AZURE_ENDPOINT,
        model_id="llama-4-scout-17b-16e"
    )


@register_provider("aws", default_model="anthropic.claude-3-5-sonnet-20240620-v1:0")
def create_aws_claude_model(config: ProviderConfig) -> AWSClaude:
    """Create an AWS Bedrock Claude model instance."""
    aws_access_key = config.aws_access_key or os.getenv("AWS_ACCESS_KEY")
    aws_secret_key = config.aws_secret_key or os.getenv("AWS_SECRET_KEY")
    aws_region = config.aws_region or os.getenv("AWS_REGION", "us-east-1")
    
    if not aws_access_key or not aws_secret_key:
        raise ValueError(
            "AWS provider requires aws_access_key and aws_secret_key. "
            "Set AWS_ACCESS_KEY and AWS_SECRET_KEY environment variables."
        )
    
    logger.info(
        f"[ModelProvider] AWS Bedrock Claude - model={config.model_id}, "
        f"region={aws_region}, temp={config.temperature}"
    )
    
    return AWSClaude(
        id=config.model_id,
        aws_access_key=aws_access_key,
        aws_secret_key=aws_secret_key,
        aws_region=aws_region,
        max_tokens=config.max_tokens or 4096,
        temperature=config.temperature,
        top_p=config.top_p,
        top_k=config.top_k,
        stop_sequences=config.stop_sequences,
    )


# ============================================================================
# UTILITIES
# ============================================================================

def _format_azure_endpoint(endpoint: str, deployment: str) -> str:
    """Format Azure endpoint URL for different service types."""
    if "/deployments/" in endpoint:
        return endpoint

    # Azure OpenAI style endpoints
    if any(domain in endpoint for domain in ["openai.azure.com", "cognitiveservices.azure.com"]):
        if not endpoint.endswith("/"):
            endpoint = endpoint.rstrip("/") + "/"
        if not endpoint.endswith("openai/"):
            endpoint += "openai/"
        if not endpoint.endswith("deployments/"):
            endpoint += "deployments/"
        endpoint += deployment
    
    # Azure AI Foundry endpoints - .models.ai.azure.com needs /models appended
    elif ".models.ai.azure.com" in endpoint and not endpoint.endswith("/models"):
        if not endpoint.endswith("/"):
            endpoint += "/"
        endpoint += "models"
    
    # Azure AI Foundry .services.ai.azure.com endpoints - use as-is
    # These don't need /models appended
    
    return endpoint

