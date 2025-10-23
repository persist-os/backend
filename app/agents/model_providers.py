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
    AZURE_API_KEY,
    AZURE_ENDPOINT,
    AZURE_API_VERSION,
    AZURE_DEPLOYMENT_NAME,
    GROK_API_KEY,
    GROK_BASE_URL,
    GROK_DEPLOYMENT_NAME,
)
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

@register_provider("google", default_model="gemini-2.5-flash-lite")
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
    env_deployment: Optional[str],
) -> AzureAIFoundry:
    """
    Shared helper for Azure AI Foundry-based providers.
    
    This helper reduces code duplication for providers that use Azure AI Foundry
    infrastructure (Azure, Grok, etc.).
    """
    api_key = config.api_key or env_api_key
    endpoint = config.endpoint or env_endpoint
    api_version = config.api_version or AZURE_API_VERSION or "2024-06-01"
    deployment = config.deployment or env_deployment or config.model_id

    if not api_key or not endpoint:
        raise ValueError(
            f"{provider_name} provider requires api_key and endpoint. "
            f"Set environment variables (check documentation)."
        )

    endpoint = _format_azure_endpoint(endpoint, deployment)

    logger.info(
        f"[ModelProvider] {provider_name} - model={config.model_id}, "
        f"deployment={deployment}, temp={config.temperature}"
    )

    return AzureAIFoundry(
        id=deployment,
        api_key=api_key,
        azure_endpoint=endpoint,
        api_version=api_version,
        temperature=config.temperature,
        max_tokens=config.max_tokens,
        top_p=config.top_p,
        frequency_penalty=config.frequency_penalty,
        presence_penalty=config.presence_penalty,
        stop=config.stop,
        seed=config.seed,
    )


@register_provider("azure", default_model="gpt-4o")
def create_azure_model(config: ProviderConfig) -> AzureAIFoundry:
    """Create an Azure AI Foundry model instance."""
    return _create_azure_foundry_model(
        config, "Azure AI", AZURE_API_KEY, AZURE_ENDPOINT, AZURE_DEPLOYMENT_NAME
    )


@register_provider("grok", default_model="grok-4-fast-reasoning")
def create_grok_model(config: ProviderConfig) -> AzureAIFoundry:
    """Create a Grok model instance via Azure AI Foundry."""
    return _create_azure_foundry_model(
        config, "Grok", GROK_API_KEY, GROK_BASE_URL, GROK_DEPLOYMENT_NAME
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

