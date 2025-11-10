"""
⚙️ Intelligence Configurations - Beautiful Dynamic Config System

The beautiful truth: All entity types use the same pattern.
No hardcoded types. Dynamic discovery. Universal configuration.

This system eliminates hardcoded configurations by:
- Auto-discovering entity types from Convex API modules
- Auto-discovering response models from model files
- Providing universal configuration patterns
- Making the system truly extensible without code changes

Pattern:
- Response model (Pydantic)
- Prompt template
- Storage location
- Evolution settings
- MAB arms for optimization
"""

from typing import List, Dict, Any, Tuple
import os
import importlib
import logging

logger = logging.getLogger(__name__)

# Simple, honest list of supported entity types (immutable)
SUPPORTED_ENTITY_TYPES = ("shard", "cognitive_field", "stardust")


def _discover_response_models() -> Dict[str, Any]:
    """
    Dynamically discover response models from model files.
    
    This function scans the models directory for *_models.py files and
    extracts ResponseAI classes from them. This makes the system truly
    extensible - adding a new response model only requires creating a
    new model file, no code changes needed.
    
    Returns:
        Dictionary mapping entity types to their response model classes
    """
    models = {}
    
    try:
        # Scan models directory for model files
        models_dir = "app/models"
        if os.path.exists(models_dir):
            for filename in os.listdir(models_dir):
                if filename.endswith("_models.py"):
                    # Import the model module dynamically
                    module_name = f"app.models.{filename.replace('.py', '')}"
                    module = importlib.import_module(module_name)
                    
                    # Look for ResponseAI classes in the module
                    for attr_name in dir(module):
                        attr = getattr(module, attr_name)
                        if (isinstance(attr, type) and 
                            hasattr(attr, '__name__') and 
                            attr.__name__.endswith('ResponseAI')):
                            
                            # Extract entity type from class name
                            # e.g., "CognitiveFieldResponseAI" → "cognitive_field"
                            # e.g., "DualSpeciesResponseAI" → "dual_species"
                            entity_type = attr.__name__.lower().replace('responseai', '')
                            
                            # Handle special cases for multi-word entity types
                            if entity_type == 'cognitivefield':
                                entity_type = 'cognitive_field'
                            elif entity_type == 'dualspecies':
                                entity_type = 'dual_species'
                            
                            models[entity_type] = attr
        
        return models
        
    except Exception as e:
        logger.error(f"[CONFIG_DISCOVERY] Could not discover models: {e}")
        return {}


def _get_default_config(entity_type: str) -> Dict[str, Any]:
    """
    Get default configuration for any entity type.
    
    This function provides a universal configuration template that works
    for any entity type. It eliminates the need for hardcoded configurations
    and makes the system truly extensible.
    
    Args:
        entity_type: Type of entity to configure
        
    Returns:
        Dictionary with default configuration for the entity type
    """
    return {
        "response_model": None,  # Will be discovered dynamically
        "prompt_template": f"{entity_type}.txt",
        "storage": entity_type,
        "evolution_enabled": True,
        "default_params": {
            "model": "gemini-2.0-flash",
            "temperature": 0.3,
            "max_tokens": 8000  # INCREASED: Complex JSON needs more tokens
        },
        "description": f"Intelligence processing for {entity_type} entities"
    }


def get_intelligence_config(entity_type: str) -> Dict[str, Any]:
    """
    Get configuration for any entity type - dynamic discovery.
    
    This function combines default configuration with dynamic model discovery
    to provide a complete configuration for any entity type. It makes the
    system truly extensible - adding a new entity type requires no code changes.
    
    Args:
        entity_type: Type of entity to get configuration for
        
    Returns:
        Complete configuration dictionary for the entity type
    """
    config = _get_default_config(entity_type)
    
    # Try to discover response model dynamically
    models = _discover_response_models()
    
    # ALWAYS use dual-species model for shard extraction - never just shards
    if entity_type == "shard":
        if "dual_species" in models:
            config["response_model"] = models["dual_species"]
            logger.info(f"[CONFIG] ✅ Using dual-species model for shard extraction")
        else:
            logger.error(f"[CONFIG] ❌ Dual-species model not found! Available: {list(models.keys())}")
            # Fallback to regular shard model but this should never happen
            config["response_model"] = models.get(entity_type)
    elif entity_type in models:
        config["response_model"] = models[entity_type]
    
    return config


def get_all_entity_types() -> Tuple[str, ...]:
    """Get all supported entity types - immutable tuple."""
    return SUPPORTED_ENTITY_TYPES


def is_entity_type_supported(entity_type: str) -> bool:
    """Check if entity type is supported - simple list validation."""
    return entity_type in SUPPORTED_ENTITY_TYPES


def get_evolution_config(entity_type: str) -> Dict[str, Any]:
    """
    Get evolution configuration for entity type.
    
    This function provides evolution settings for natural selection system.
    Returns default config if entity type not found in evolution configs.
    
    Args:
        entity_type: Type of entity to get evolution config for
        
    Returns:
        Evolution configuration dictionary
    """
    return EVOLUTION_CONFIGS.get(entity_type, {
        "population_size": 10,
        "generation_size": 5,
        "survival_rate": 0.5,
        "mutation_rate": 0.2,
        "fitness_weights": {
            "usage_frequency": 0.6,
            "relevance_score": 0.4
        },
        "trigger_thresholds": {
            "dam_overflows": 3,
            "new_entities": 20,
            "time_window_days": 7
        }
    })


# Evolution configurations for natural selection system
EVOLUTION_CONFIGS = {
    "cognitive_field": {
        "population_size": 20,           # Reasonable default for cognitive field population
        "generation_size": 10,          # Evolve top 10 each time
        "survival_rate": 0.4,           # Keep top 40% (8 fields)
        "mutation_rate": 0.2,            # 20% mutation chance
        "fitness_weights": {
            "usage_frequency": 0.4,      # Most important - how often used
            "relevance_score": 0.3,      # Context relevance score
            "engagement_score": 0.3      # User satisfaction score
        },
        "trigger_thresholds": {
            "dam_overflows": 3,          # Trigger after 3 dam overflows
            "new_entities": 20,          # OR after 20 new entities per week
            "time_window_days": 7        # Check last 7 days
        }
    },
    "stardust": {
        "population_size": 10,           # Smaller population for stardust
        "generation_size": 5,            # Evolve top 5 each time
        "survival_rate": 0.5,            # Keep top 50% (5 stardust)
        "mutation_rate": 0.15,           # 15% mutation chance (more conservative)
        "fitness_weights": {
            "usage_frequency": 0.5,      # Usage is most important for stardust
            "promotion_readiness": 0.5   # Readiness to become crystal
        },
        "trigger_thresholds": {
            "dam_overflows": 3,          # Same trigger as crystals
            "new_entities": 20,          # Same trigger as crystals
            "time_window_days": 7        # Same time window
        }
    }
}


# Global configuration cache for all entity types
INTELLIGENCE_CONFIGS = {
    entity_type: get_intelligence_config(entity_type)
    for entity_type in get_all_entity_types()
}