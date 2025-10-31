"""
Layer Executor - Clean, resilient four-layer cognitive field formation.

Each layer is independent and optional (except Layer 1).
Failed layers don't cascade - subsequent layers work with what's available.
"""

import logging
import time
from typing import Dict, List, Any, Optional
from dataclasses import dataclass

from agno.utils.string import parse_response_model_str
from app.agents.agent_factory import create_agent_invocation
from app.models.agent_invocation_models import AgentInvocationConfig

from app.agents.cognitive_field_layered.layer_configs import ALL_LAYERS
from app.agents.cognitive_field_layered.layer_models import (
    Layer1ResponseAI,
    Layer2ResponseAI,
    Layer3ResponseAI,
    Layer4ResponseAI,
    LayeredFormationResult
)
from app.agents.cognitive_field_layered.formation_utils import build_layer_context
from app.agents.cognitive_field_layered.quality_gates import quality_gate

logger = logging.getLogger(__name__)

# Layer configuration mapping
LAYER_RESPONSE_MODELS = {
    1: Layer1ResponseAI,
    2: Layer2ResponseAI,
    3: Layer3ResponseAI,
    4: Layer4ResponseAI
}

# Safe extractors that handle missing attributes
LAYER_EXTRACTORS = {
    1: lambda r: getattr(r, 'core_field', None),
    2: lambda r: getattr(r, 'semantic_enrichment', None),
    3: lambda r: getattr(r, 'transparency', None),
    4: lambda r: getattr(r, 'cross_domain', None)
}


@dataclass
class LayerResult:
    """Result from a single layer execution."""
    success: bool
    output: Optional[Any] = None
    error: Optional[str] = None
    time_seconds: float = 0.0


class LayerExecutor:
    """Executes four-layer formation with graceful degradation."""
    
    async def execute_full_formation(
        self,
        user_id: str,
        shards: List[Dict[str, Any]],
        stardust: List[Dict[str, Any]]
    ) -> LayeredFormationResult:
        """
        Execute all four layers with resilience.
        
        Each layer is independent - failures don't cascade.
        Layers 2-4 work with whatever previous layers succeeded.
        """
        start = time.time()
        
        logger.info(f"[FORMATION] Starting for {user_id}: {len(shards)} shards, {len(stardust)} stardust")
        
        # # Gate: Check readiness
        # ready, reason = quality_gate.check_formation_readiness(user_id, shards, stardust)
        # if not ready:
        #     logger.warning(f"[FORMATION] Not ready: {reason}")
        #     return self._build_result({}, {0: reason}, time.time() - start)
        
        # Execute layers sequentially, building on successes
        layer_outputs = {}
        errors = {}
        
        for layer_config in ALL_LAYERS:
            result = await self._execute_layer(
                layer_config=layer_config,
                user_id=user_id,
                shards=shards,
                stardust=stardust,
                layer_outputs=layer_outputs
            )
            
            if result.success:
                layer_outputs[layer_config.layer_number] = result.output
                logger.info(f"[FORMATION] ✅ Layer {layer_config.layer_number} ({result.time_seconds:.1f}s)")
            else:
                errors[layer_config.layer_number] = result.error
                logger.warning(f"[FORMATION] ❌ Layer {layer_config.layer_number}: {result.error}")
                
                # Layer 1 is critical - abort if it fails
                if layer_config.layer_number == 1:
                    break
        
        total_time = time.time() - start
        logger.info(f"[FORMATION] Complete in {total_time:.1f}s - {len(layer_outputs)}/4 layers succeeded")
        
        return self._build_result(layer_outputs, errors, total_time)
    
    async def _execute_layer(
        self,
        layer_config: Any,
        user_id: str,
        shards: List[Dict],
        stardust: List[Dict],
        layer_outputs: Dict[int, Any]
    ) -> LayerResult:
        """Execute single layer with error handling."""
        start = time.time()
        num = layer_config.layer_number
        
        try:
            # Build context from previous successful layers
            context = build_layer_context(num, shards, stardust, layer_outputs)
            
            logger.debug(f"[LAYER{num}] Context: {len(context)} chars")
            
            # Create agent with layer's optimized config
            invocation = create_agent_invocation(
                user_id=user_id,
                agent_config=layer_config.agent_config,
                invocation_config=AgentInvocationConfig(
                    user_id=user_id,
                    telemetry_context={
                        "layer": num,
                        "stage": f"layer_{num}"
                    }
                )
            )
            
            # Execute
            result = await invocation.execute(input=context)
            
            # Validate result
            if not result or not result.run_output:
                raise ValueError(f"Agent returned no output for layer {num}")
            
            # Parse and extract
            response_model = LAYER_RESPONSE_MODELS[num]
            extractor = LAYER_EXTRACTORS[num]
            
            # Extract content from RunOutput
            # If output_schema was set, content is already a Pydantic object!
            content = result.run_output.content if hasattr(result.run_output, 'content') else result.run_output
            
            # Check if already parsed (Pydantic model) or needs parsing (string)
            if isinstance(content, response_model):
                # Already parsed by Agno via output_schema
                parsed = content
                logger.info(f"[LAYER{num}] ✅ Got structured output directly from LLM")
            elif isinstance(content, str):
                # Need to parse JSON string
                logger.info(f"[LAYER{num}] Raw output length: {len(content)} chars")
                logger.debug(f"[LAYER{num}] Raw output preview: {content[:500]}")
                parsed = parse_response_model_str(content, response_model)
                if not parsed:
                    logger.error(f"[LAYER{num}] Failed to parse output. Full content: {content}")
                    raise ValueError(f"Failed to parse response for layer {num}")
            else:
                raise ValueError(f"Unexpected content type: {type(content)}")
            
            output = extractor(parsed)
            if output is None:
                raise ValueError(f"Extractor returned None for layer {num}")
            
            return LayerResult(
                success=True,
                output=output,
                time_seconds=time.time() - start
            )
            
        except Exception as e:
            logger.error(f"[LAYER{num}] Failed: {e}", exc_info=True)
            return LayerResult(
                success=False,
                error=str(e),
                time_seconds=time.time() - start
            )
    
    def _build_result(
        self,
        layer_outputs: Dict[int, Any],
        errors: Dict[int, str],
        total_time: float
    ) -> LayeredFormationResult:
        """Build final result from layer outputs."""
        return LayeredFormationResult(
            layer_1_core=layer_outputs.get(1),
            layer_2_semantic=layer_outputs.get(2),
            layer_3_transparency=layer_outputs.get(3),
            layer_4_cross_domain=layer_outputs.get(4),
            success=1 in layer_outputs,  # Success if Layer 1 worked
            errors_by_layer=errors,
            processing_time_seconds=total_time
        )


# Global instance
layer_executor = LayerExecutor()
