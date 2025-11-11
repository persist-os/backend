"""
Azure Model Registry - Centralized configuration for Azure AI Foundry models.

This module provides a registry for all Azure AI Foundry model deployments,
allowing for easy management and switching between different models.
"""
from typing import Dict, Optional, TypedDict
from dataclasses import dataclass
import os


@dataclass
class AzureModelConfig:
    """Configuration for an Azure AI Foundry model deployment."""
    # Display name of the model (e.g., "GPT-4.1 Nano")
    display_name: str
    # The deployment name in Azure AI Foundry
    deployment_name: str
    # Optional: Specific API version for this model
    api_version: Optional[str] = None
    # Optional: Model family for grouping related models
    model_family: Optional[str] = None
    # Optional: Context window size in tokens
    context_window: Optional[int] = None
    # Optional: Maximum tokens to generate
    max_tokens: Optional[int] = None
    # Optional: Whether this is the default model for its family
    is_default: bool = False


import threading

class AzureModelRegistry:
    """Registry for Azure AI Foundry model configurations."""
    _instance = None
    _instance_lock = threading.Lock()
    _models: Dict[str, AzureModelConfig] = {}
    
    def __new__(cls):
        if cls._instance is None:
            with cls._instance_lock:
                if cls._instance is None:
                    cls._instance = super(AzureModelRegistry, cls).__new__(cls)
                    cls._instance._initialized = False
        return cls._instance
    
    def __init__(self):
        if self._initialized:
            return
            
        self._initialized = True
        self._default_models: Dict[str, str] = {}
        self._register_default_models()
    
    def _register_default_models(self):
        """Register default model configurations."""
        # GPT-4.1 Family
        self.register_model(
            "gpt-4.1-nano",
            AzureModelConfig(
                display_name="GPT-4.1 Nano",
                deployment_name="gpt-4.1-nano",
                model_family="gpt-4.1",
                context_window=8192,
                max_tokens=2048,
                is_default=True
            )
        )
        
        self.register_model(
            "gpt-4.1-mini",
            AzureModelConfig(
                display_name="GPT-4.1 Mini",
                deployment_name="gpt-4.1-mini",
                model_family="gpt-4.1",
                context_window=16384,
                max_tokens=4096
            )
        )

        self.register_model(
            "gpt-4.1",
            AzureModelConfig(
                display_name="GPT-4.1",
                deployment_name="gpt-4.1",
                model_family="gpt-4.1",
                context_window=128000,
                max_tokens=4096
            )
        )
        
        # GPT-4 Family
        self.register_model(
            "gpt-4o",
            AzureModelConfig(
                display_name="GPT-4o",
                deployment_name="gpt-4o",
                model_family="gpt-4",
                context_window=128000,
                max_tokens=2000
            )
        )
        
        # Grok Family
        self.register_model(
            "grok-4-fast-reasoning",
            AzureModelConfig(
                display_name="Grok-4 Fast Reasoning",
                deployment_name="grok-4-fast-reasoning",
                model_family="grok",
                context_window=128000,
                max_tokens=4096,
                is_default=True
            )
        )
        
        # Phi-4 Family
        self.register_model(
            "phi-4",
            AzureModelConfig(
                display_name="Phi-4",
                deployment_name="phi-4",
                model_family="phi",
                context_window=128000,
                max_tokens=4096,
                is_default=True
            )
        )
        
        # Llama Family
        self.register_model(
            "llama-4-scout-17b-16e",
            AzureModelConfig(
                display_name="Llama-4-Scout 17B 16E",
                deployment_name="Llama-4-Scout-17B-16E-Instruct",
                model_family="llama",
                context_window=131072,
                max_tokens=4096,
                is_default=True
            )
        )
        
        # DeepSeek Family
        self.register_model(
            "deepseek-r1-0528",
            AzureModelConfig(
                display_name="DeepSeek R1 0528",
                deployment_name="DeepSeek-R1-0528",
                model_family="deepseek",
                context_window=128000,
                max_tokens=4096,
                is_default=True
            )
        )
        
        # Mistral Family
        self.register_model(
            "mistral-medium-2505",
            AzureModelConfig(
                display_name="Mistral Medium 2505",
                deployment_name="mistral-medium-2505",
                model_family="mistral",
                context_window=32000,
                max_tokens=4096,
                is_default=True
            )
        )
        
        # GPT-OSS Family
        self.register_model(
            "gpt-oss-120b",
            AzureModelConfig(
                display_name="GPT-OSS 120B",
                deployment_name="gpt-oss-120b",
                model_family="gpt-oss",
                context_window=128000,
                max_tokens=4096,
                is_default=True
            )
        )
    
    def register_model(self, model_id: str, config: AzureModelConfig) -> None:
        """Register a new model configuration.
        
        Args:
            model_id: Unique identifier for the model (e.g., "gpt-4.1-nano")
            config: AzureModelConfig instance with model configuration
        """
        self._models[model_id] = config
        
        # Update default model for this model family if needed
        if config.is_default and config.model_family:
            self._default_models[config.model_family] = model_id
    
    def get_model_config(self, model_id: str) -> AzureModelConfig:
        """Get configuration for a specific model.
        
        Args:
            model_id: The model ID to look up
            
        Returns:
            AzureModelConfig for the specified model
            
        Raises:
            ValueError: If model_id is not found
        """
        if model_id not in self._models:
            raise ValueError(f"Model '{model_id}' not found in registry")
        return self._models[model_id]
    
    def get_deployment_name(self, model_id: str) -> str:
        """Get the deployment name for a model.
        
        Args:
            model_id: The model ID to look up
            
        Returns:
            The deployment name in Azure AI Foundry
        """
        return self.get_model_config(model_id).deployment_name
    
    def get_default_model(self, family: Optional[str] = None) -> str:
        """Get the default model ID for a model family.
        
        Args:
            family: Optional model family (e.g., "gpt-4.1"). If None, returns the global default.
            
        Returns:
            The default model ID for the specified family
            
        Raises:
            ValueError: If no default model is found for the family
        """
        if family and family in self._default_models:
            return self._default_models[family]
        
        # Return the first default model if no family specified
        for model_id, config in self._models.items():
            if config.is_default:
                return model_id
        
        raise ValueError("No default model found in registry")
    
    def list_models(self, family: Optional[str] = None) -> Dict[str, AzureModelConfig]:
        """List all registered models, optionally filtered by family.
        
        Args:
            family: Optional model family to filter by
            
        Returns:
            Dictionary mapping model IDs to their configurations
        """
        if family is None:
            return self._models.copy()
        return {k: v for k, v in self._models.items() 
                if v.model_family == family}


# Global registry instance
azure_registry = AzureModelRegistry()

# Convenience functions
def get_azure_deployment_name(model_id: str) -> str:
    """Get the deployment name for a model ID."""
    return azure_registry.get_deployment_name(model_id)

def get_azure_model_config(model_id: str) -> AzureModelConfig:
    """Get the configuration for a model ID."""
    return azure_registry.get_model_config(model_id)

def register_azure_model(model_id: str, config: AzureModelConfig) -> None:
    """Register a new model configuration."""
    azure_registry.register_model(model_id, config)
