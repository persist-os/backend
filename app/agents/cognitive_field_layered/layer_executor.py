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

from app.agents.agent_factory import run_agent
from app.agents.agent_registry import get_agent_type_config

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
        stardust: List[Dict[str, Any]],
        existing_field: Optional[Dict[str, Any]] = None,
        force_all_layers: bool = False,
        conversation_id: Optional[str] = None,
        project_id: Optional[str] = None
    ) -> LayeredFormationResult:
        """
        Execute layer formation with INTELLIGENT layer selection (staggered approach).
        
        Uses select_layers_to_update() to determine which 0-1 layers need updating.
        This is the staggered system - quality over speed, only update when meaningful.
        
        Each layer is independent - failures don't cascade.
        Layers 2-4 work with whatever previous layers succeeded.
        
        Args:
            force_all_layers: If True, execute all 5 layers regardless of existing state (for first formation)
        """
        start = time.time()
        
        logger.info(f"[FORMATION] Starting for {user_id}: {len(shards)} shards, {len(stardust)} stardust")
        
        # Determine which layers to update
        if force_all_layers:
            # Force all 5 layers (for first formation after widget execution)
            layers_to_update = [1, 2, 3, 4, 5]
            logger.info(f"[FORMATION] Force all layers: will update all 5 layers")
        else:
            # Use intelligent layer selection (staggered approach - 0-1 layers per run)
            from app.background_jobs.executors.cognitive_field_formation import select_layers_to_update
            
            layers_to_update = select_layers_to_update(
                cognitive_field=existing_field,
                shards=shards,
                stardust=stardust,
                force_all=False  # NEVER force all - always staggered
            )
            
            if not layers_to_update:
                logger.info(f"[FORMATION] No layers need updating (staggered system)")
                return self._build_result({}, {}, time.time() - start)
            
            logger.info(f"[FORMATION] Staggered update: will update layers {layers_to_update}")
        
        # Execute ONLY the selected layers
        layer_outputs = {}
        errors = {}
        
        for layer_config in ALL_LAYERS:
            # Skip layers that don't need updating (staggered approach)
            if layer_config.layer_number not in layers_to_update:
                logger.debug(f"[FORMATION] Skipping Layer {layer_config.layer_number} (not selected)")
                continue
            
            result = await self._execute_layer(
                layer_config=layer_config,
                user_id=user_id,
                shards=shards,
                stardust=stardust,
                layer_outputs=layer_outputs,
                conversation_id=conversation_id,
                project_id=project_id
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
        logger.info(f"[FORMATION] Complete in {total_time:.1f}s - {len(layer_outputs)} layers updated")
        
        return self._build_result(layer_outputs, errors, total_time)
    
    async def _execute_layer(
        self,
        layer_config: Any,
        user_id: str,
        shards: List[Dict],
        stardust: List[Dict],
        layer_outputs: Dict[int, Any],
        conversation_id: Optional[str] = None,
        project_id: Optional[str] = None
    ) -> LayerResult:
        """Execute single layer with error handling."""
        start = time.time()
        num = layer_config.layer_number
        
        try:
            # Build context from previous successful layers
            context = await build_layer_context(
                num, shards, stardust, layer_outputs, 
                user_id=user_id,
                conversation_id=conversation_id,
                project_id=project_id
            )
            
            logger.debug(f"[LAYER{num}] Context: {len(context)} chars")
            
            # Retrieve agent configuration from registry
            # CRITICAL: Use default_provider/default_model (not provider/model_id) per AgentType dataclass definition
            # Pattern: PT:11 (Function Signature Verification) - verify attribute names match dataclass fields
            agent_cfg = get_agent_type_config(layer_config.agent_type)
            provider = agent_cfg.default_provider
            model_id = agent_cfg.default_model
            model_settings = agent_cfg.model_settings
            output_schema = agent_cfg.output_schema
            
            result = await run_agent(
                user_id=user_id,
                input=context,
                agent_type=layer_config.agent_type,
                provider=provider,
                model_id=model_id,
                temperature=model_settings.temperature if model_settings else None,
                max_tokens=model_settings.max_tokens if model_settings else None,
                output_schema=output_schema
            )
            
            # Validate result
            if not result or not result.run_output:
                raise ValueError(f"Agent returned no output for layer {num}")
            
            # Parse and extract
            response_model = LAYER_RESPONSE_MODELS[num]
            extractor = LAYER_EXTRACTORS[num]
            
            # Extract structured output using centralized function
            from app.utils.structured_output import get_structured_output
            parsed = get_structured_output(result, response_model)
            
            if parsed:
                # Already parsed by Agno via output_schema
                logger.info(f"[LAYER{num}] ✅ Got structured output directly from LLM")
            else:
                # PHASE 5: Use centralized AgentOutputParser service
                output_parser = get_agent_output_parser()
                content = result.run_output.content if hasattr(result.run_output, 'content') else result.run_output
                
                if isinstance(content, str):
                    parsed_dict = output_parser.parse_llm_output(
                        raw_output=content,
                        artifact_model=response_model,
                        artifact_type=f"layer_{num}",
                        context=f"layer_{num}"
                    )
                    if parsed_dict and isinstance(parsed_dict, dict):
                        # Convert dict to Pydantic model if needed
                        if isinstance(parsed_dict, response_model):
                            parsed = parsed_dict
                        else:
                            parsed = response_model.model_validate(parsed_dict)
                    else:
                        logger.error(f"[LAYER{num}] Failed to parse output. Full content: {content[:500]}...")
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
