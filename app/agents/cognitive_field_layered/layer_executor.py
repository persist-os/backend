"""
Layer Executor - Clean, resilient four-layer cognitive field formation.

ALL PROMPTS LOADED FROM CONVEX - Universal Prompt System always enabled.

Each layer is independent and optional (except Layer 1).
Failed layers don't cascade - subsequent layers work with what's available.
"""

import logging
import time
from typing import Dict, List, Any, Optional
from dataclasses import dataclass

from agno.utils.string import parse_response_model_str
from app.agents.agent_factory import run_agent

from app.agents.cognitive_field_layered.layer_configs import ALL_LAYERS
from app.agents.cognitive_field_layered.layer_models import (
    Layer1ResponseAI,
    Layer2ResponseAI,
    Layer3ResponseAI,
    Layer4ResponseAI,
    Layer5ResponseAI,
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
    4: Layer4ResponseAI,
    5: Layer5ResponseAI
}

# Safe extractors that handle missing attributes
LAYER_EXTRACTORS = {
    1: lambda r: getattr(r, 'core_field', None),
    2: lambda r: getattr(r, 'semantic_enrichment', None),
    3: lambda r: getattr(r, 'transparency', None),
    4: lambda r: getattr(r, 'cross_domain', None),
    5: lambda r: getattr(r, 'user_preferences', None)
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
        logger.info(f"[FORMATION] Complete in {total_time:.1f}s - {len(layer_outputs)}/5 layers succeeded")
        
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
            
            # Execute with unified run_agent() - ALL prompts from Convex
            agent_config = layer_config.agent_config
            model_settings = agent_config.model_settings
            
            result = await run_agent(
                user_id=user_id,
                input=context,
                agent_type=agent_config.agent_type,
                provider=agent_config.provider,
                model_id=agent_config.model_id,
                temperature=model_settings.temperature if model_settings else None,
                max_tokens=model_settings.max_tokens if model_settings else None,
                output_schema=agent_config.output_schema
            )
            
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
            
            # Log detailed output for inspection
            from app.agents.cognitive_field_layered.formation_utils import model_to_dict
            import json
            output_dict = model_to_dict(output)
            
            logger.info(f"[LAYER{num}] ✅ LLM OUTPUT DETAILS:")
            
            if num == 1:
                # Layer 1: Core field
                node_count = len(output_dict.get('field_nodes', []))
                crosslink_count = len(output_dict.get('crosslinks', []))
                logger.info(f"[LAYER{num}]   - Generated {node_count} field nodes")
                logger.info(f"[LAYER{num}]   - Generated {crosslink_count} crosslinks")
                logger.info(f"[LAYER{num}]   - Human label: {output_dict.get('human_label', 'N/A')}")
                logger.info(f"[LAYER{num}]   - Node IDs: {[n.get('node_id') for n in output_dict.get('field_nodes', [])]}")
                
            elif num == 2:
                # Layer 2: Semantic enrichment
                dim_count = len(output_dict.get('abstract_dimensions', []))
                logger.info(f"[LAYER{num}]   - Generated {dim_count} abstract dimensions")
                logger.info(f"[LAYER{num}]   - Dimensions: {[d.get('name') for d in output_dict.get('abstract_dimensions', [])]}")
                logger.info(f"[LAYER{num}]   - Formation confidence: {output_dict.get('formation_confidence', 'N/A')}")
                meta_summary = output_dict.get('meta_inference_summary', '')
                logger.info(f"[LAYER{num}]   - Meta-inference: {meta_summary[:100]}..." if len(meta_summary) > 100 else f"[LAYER{num}]   - Meta-inference: {meta_summary}")
                
            elif num == 3:
                # Layer 3: Transparency
                trace_count = len(output_dict.get('trace_links', []))
                logger.info(f"[LAYER{num}]   - Generated {trace_count} trace links")
                metadata = output_dict.get('formation_metadata', {})
                sources = metadata.get('sources_used', {})
                logger.info(f"[LAYER{num}]   - Sources: {sources.get('shards', 0)} shards, {sources.get('stardust', 0)} stardust")
                logger.info(f"[LAYER{num}]   - Temporal span: {metadata.get('temporal_span_days', 0)} days")
                
            elif num == 4:
                # Layer 4: Cross-domain discovery
                pattern_count = len(output_dict.get('cross_domain_patterns', []))
                crosslink_count = len(output_dict.get('field_crosslinks', []))
                theme_count = len(output_dict.get('emergent_themes', []))
                logger.info(f"[LAYER{num}]   - Generated {pattern_count} cross-domain patterns")
                logger.info(f"[LAYER{num}]   - Generated {crosslink_count} field crosslinks")
                logger.info(f"[LAYER{num}]   - Generated {theme_count} emergent themes")
                if pattern_count > 0:
                    patterns = output_dict.get('cross_domain_patterns', [])
                    logger.info(f"[LAYER{num}]   - Patterns: {[p.get('name') for p in patterns]}")
                drift = output_dict.get('temporal_drift', {})
                logger.info(f"[LAYER{num}]   - Temporal drift: {drift.get('direction', 'N/A')}")
            
            # Log full JSON output for deep inspection (debug level)
            logger.debug(f"[LAYER{num}] FULL OUTPUT JSON:\n{json.dumps(output_dict, indent=2)}")
            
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
            layer_5_user_preferences=layer_outputs.get(5),
            success=1 in layer_outputs,  # Success if Layer 1 worked
            errors_by_layer=errors,
            processing_time_seconds=total_time
        )


# Global instance
layer_executor = LayerExecutor()
