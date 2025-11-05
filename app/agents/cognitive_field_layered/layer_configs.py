"""
Layer-Specific Configurations for Cognitive Field Formation

Each layer has optimized LLM parameters based on its cognitive task:
- Layer 1 (Core): Deterministic pattern extraction (low temp)
- Layer 2 (Semantic): Balanced interpretation (medium temp)
- Layer 3 (Transparency): Factual traceability (very low temp)
- Layer 4 (Cross-Domain): Creative discovery (high temp)
"""

from dataclasses import dataclass
from typing import Optional, Dict, Any, Type
from pydantic import BaseModel

from app.agents.agent_config import AgentConfig, AIModelConfig
from app.agents.cognitive_field_layered.layer_models import (
    Layer1ResponseAI,
    Layer2ResponseAI,
    Layer3ResponseAI,
    Layer4ResponseAI,
    Layer5ResponseAI
)


@dataclass
class LayerConfig:
    """Configuration for a single cognitive field formation layer."""
    layer_name: str
    layer_number: int
    description: str
    
    # LLM Configuration
    agent_config: AgentConfig
    
    # Quality Requirements
    min_input_requirements: Dict[str, Any]
    expected_output_size: str  # "small" (< 500 tokens), "medium" (< 1500), "large" (< 3000)
    
    # Execution Settings
    timeout_seconds: int = 30
    retry_on_failure: bool = True
    max_retries: int = 2


# ==============================================================================
# LAYER 1: CORE FIELD FORMATION (Deterministic)
# ==============================================================================

LAYER_1_CORE_FIELD = LayerConfig(
    layer_name="core_field",
    layer_number=1,
    description="Extract fundamental cognitive patterns with high consistency",
    
    agent_config=AgentConfig(
        agent_type="cognitive_field_minimal",
        provider="azure",
        model_id="llama-4-scout-17b-16e",  # Fast, powerful for structured output
        output_schema=Layer1ResponseAI,  # CRITICAL: Tell LLM what structure to generate
        model_settings=AIModelConfig(
            temperature=0.2,            # LOW: Consistency over creativity
            top_p=0.8,                  # Focused sampling
            max_tokens=1500,            # Sufficient for 3-5 nodes + summary
            frequency_penalty=0.0,      # Allow pattern repetition when needed
            presence_penalty=0.0,       # Don't penalize core concepts
            seed=42                     # Deterministic results
        )
    ),
    
    min_input_requirements={
        "min_shards": 10,           # Need sufficient evidence
        "min_days_span": 7,         # Temporal diversity
        "min_content_types": 3      # Varied perspectives
    },
    
    expected_output_size="small",
    timeout_seconds=20,
    retry_on_failure=True,
    max_retries=2
)


# ==============================================================================
# LAYER 2: SEMANTIC ENRICHMENT (Balanced)
# ==============================================================================

LAYER_2_SEMANTIC = LayerConfig(
    layer_name="semantic_enrichment",
    layer_number=2,
    description="Add interpretive depth and abstract reasoning",
    
    agent_config=AgentConfig(
        agent_type="cognitive_field_semantic",
        provider="azure",
        model_id="llama-4-scout-17b-16e",  # Powerful for deeper reasoning
        output_schema=Layer2ResponseAI,  # CRITICAL: Tell LLM what structure to generate
        model_settings=AIModelConfig(
            temperature=0.5,            # BALANCED: Reasoning + creativity
            top_p=0.9,                  # Diverse but quality sampling
            max_tokens=2500,            # More space for interpretation
            frequency_penalty=0.3,      # Reduce repetition
            presence_penalty=0.2        # Encourage new perspectives
        )
    ),
    
    min_input_requirements={
        "requires_layer_1": True,       # Builds on core field
        "min_shards": 10,               # All source shards available
        "min_stardust": 2               # Cross-reference opportunities
    },
    
    expected_output_size="medium",
    timeout_seconds=30,
    retry_on_failure=True,
    max_retries=2
)


# ==============================================================================
# LAYER 3: TRANSPARENCY & TRACEABILITY (Factual)
# ==============================================================================

LAYER_3_TRANSPARENCY = LayerConfig(
    layer_name="transparency",
    layer_number=3,
    description="Build comprehensive audit trail and provenance",
    
    agent_config=AgentConfig(
        agent_type="cognitive_field_transparency",
        provider="azure",
        model_id="llama-4-scout-17b-16e",  # Fast, factual task
        output_schema=Layer3ResponseAI,  # CRITICAL: Tell LLM what structure to generate
        model_settings=AIModelConfig(
            temperature=0.1,            # VERY LOW: Factual accuracy critical
            top_p=0.7,                  # Conservative sampling
            max_tokens=3000,            # Space for complete trace links
            frequency_penalty=0.0,      # Facts should be consistent
            presence_penalty=0.0,       # Focus on completeness
            seed=42                     # Deterministic
        )
    ),
    
    min_input_requirements={
        "requires_layer_1": True,
        "requires_layer_2": True,
        "has_shard_metadata": True,
        "has_temporal_data": True
    },
    
    expected_output_size="large",
    timeout_seconds=30,
    retry_on_failure=True,
    max_retries=2
)


# ==============================================================================
# LAYER 4: CROSS-DOMAIN PATTERN DISCOVERY (Creative)
# ==============================================================================

LAYER_4_CROSS_DOMAIN = LayerConfig(
    layer_name="cross_domain",
    layer_number=4,
    description="Find novel connections and emergent patterns",
    
    agent_config=AgentConfig(
        agent_type="cognitive_field_cross_domain",
        provider="azure",
        model_id="llama-4-scout-17b-16e",  # Powerful for creative reasoning
        output_schema=Layer4ResponseAI,  # CRITICAL: Tell LLM what structure to generate
        model_settings=AIModelConfig(
            temperature=0.8,            # HIGH: Creativity for novel insights
            top_p=0.95,                 # Wide sampling for novelty
            max_tokens=3000,            # Space for creative exploration
            frequency_penalty=0.5,      # STRONG: Force novelty
            presence_penalty=0.4        # Encourage new topics
        )
    ),
    
    min_input_requirements={
        "requires_layer_1": True,
        "requires_layer_2": True,
        "requires_layer_3": True,
        "min_temporal_span": 7          # Need evolution data
    },
    
    expected_output_size="large",
    timeout_seconds=30,
    retry_on_failure=False,  # Creative layer - failures acceptable
    max_retries=1
)


# ==============================================================================
# LAYER 5: USER PREFERENCES (LLM-Generated Synthesis)
# ==============================================================================

LAYER_5_PREFERENCES = LayerConfig(
    layer_name="user_preferences",
    layer_number=5,
    description="Synthesize user preferences from interactions",
    
    agent_config=AgentConfig(
        agent_type="cognitive_field_preferences",
        provider="azure",
        model_id="llama-4-scout-17b-16e",  # Consistent for preference synthesis
        output_schema=Layer5ResponseAI,  # CRITICAL: Tell LLM what structure to generate
        model_settings=AIModelConfig(
            temperature=0.3,            # LOW: Consistency over creativity
            top_p=0.8,                  # Focused sampling
            max_tokens=2000,            # Space for preference synthesis
            frequency_penalty=0.0,      # Allow consistent patterns
            presence_penalty=0.0,       # Focus on established preferences
            seed=42                     # Deterministic results
        )
    ),
    
    min_input_requirements={
        "requires_layer_1": True,
        "requires_layer_2": True,
        "min_widget_executions": 5,     # Need interaction data
        "min_user_feedback": 2          # Need explicit feedback
    },
    
    expected_output_size="medium",
    timeout_seconds=20,
    retry_on_failure=True,
    max_retries=2
)


# ==============================================================================
# LAYER REGISTRY
# ==============================================================================

ALL_LAYERS = [
    LAYER_1_CORE_FIELD,
    LAYER_2_SEMANTIC,
    LAYER_3_TRANSPARENCY,
    LAYER_4_CROSS_DOMAIN,
    LAYER_5_PREFERENCES
]

LAYER_BY_NAME = {
    layer.layer_name: layer
    for layer in ALL_LAYERS
}

LAYER_BY_NUMBER = {
    layer.layer_number: layer
    for layer in ALL_LAYERS
}


# ==============================================================================
# FORMATION THRESHOLDS
# ==============================================================================

FORMATION_THRESHOLDS = {
    "min_shards": 5,               # TESTING: Reduced from 10
    "min_stardust": 1,             # TESTING: Reduced from 3
    "min_days_span": 0,            # TESTING: Disabled (was 7)
    "min_content_types": 1,        # TESTING: Reduced from 3
    "min_words_per_shard": 5,      # TESTING: Reduced from 20
    "max_days_since_last": 365,    # TESTING: Increased from 14
    "min_coherence_score": 0.6     # Quality gate per layer
}


# ==============================================================================
# HELPER FUNCTIONS
# ==============================================================================

def get_layer_config(layer_name: str) -> LayerConfig:
    """Get configuration for a specific layer."""
    if layer_name not in LAYER_BY_NAME:
        raise ValueError(f"Unknown layer: {layer_name}. Available: {list(LAYER_BY_NAME.keys())}")
    return LAYER_BY_NAME[layer_name]


def get_all_layer_configs() -> list[LayerConfig]:
    """Get all layer configurations in order."""
    return ALL_LAYERS


def estimate_total_cost() -> Dict[str, float]:
    """Estimate cost per cognitive field formation (4 layers)."""
    # Rough estimates based on model pricing (as of 2025-10)
    # Gemini 2.0 Flash: ~$0.00001 per 1K tokens
    # Gemini 2.5 Pro: ~$0.0001 per 1K tokens
    
    costs = {
        "layer_1_flash": 1500 * 0.00001 / 1000,  # ~$0.000015
        "layer_2_pro": 2500 * 0.0001 / 1000,     # ~$0.00025
        "layer_3_flash": 3000 * 0.00001 / 1000,  # ~$0.00003
        "layer_4_pro": 3000 * 0.0001 / 1000      # ~$0.0003
    }
    
    total = sum(costs.values())
    
    return {
        **costs,
        "total_per_formation": total,
        "monthly_cost_100_users": total * 100,  # If 100 users form fields
        "currency": "USD"
    }


def get_recommended_batch_size(user_activity_level: str) -> int:
    """
    Get recommended number of shards before forming field.
    
    Args:
        user_activity_level: "low" (< 5 shards/day), "medium" (5-20), "high" (> 20)
    
    Returns:
        Recommended minimum shards before formation
    """
    return {
        "low": 15,      # Wait longer for low-activity users
        "medium": 10,   # Standard threshold
        "high": 8       # Can form sooner for high-activity users
    }.get(user_activity_level, 10)

