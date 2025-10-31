"""
Cognitive Field Layered Architecture

Four-layer optimized cognitive field formation with:
- Layer 1: Core patterns (deterministic, low temp)
- Layer 2: Semantic enrichment (balanced reasoning)
- Layer 3: Transparency & traceability (factual, very low temp)
- Layer 4: Cross-domain discovery (creative, high temp)

Each layer uses optimized LLM parameters for its specific cognitive task.
"""

from app.agents.cognitive_field_layered.layer_executor import layer_executor, LayerExecutor
from app.agents.cognitive_field_layered.quality_gates import quality_gate, QualityGate
from app.agents.cognitive_field_layered.layer_configs import (
    LAYER_1_CORE_FIELD,
    LAYER_2_SEMANTIC,
    LAYER_3_TRANSPARENCY,
    LAYER_4_CROSS_DOMAIN,
    ALL_LAYERS
)

__all__ = [
    "layer_executor",
    "LayerExecutor",
    "quality_gate",
    "QualityGate",
    "LAYER_1_CORE_FIELD",
    "LAYER_2_SEMANTIC",
    "LAYER_3_TRANSPARENCY",
    "LAYER_4_CROSS_DOMAIN",
    "ALL_LAYERS",
]
