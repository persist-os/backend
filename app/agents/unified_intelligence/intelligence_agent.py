"""
Intelligence Agent V2 - Using Unified Agent Execution Pipeline
Centralized AI Agent for Intelligence Processing with 70%+ code reduction.

Handles all LLM interactions for intelligence entity creation:
- Shard extraction (psychological insights from content)
- Crystal formation (personality patterns from shards)
- Stardust detection (project opportunities from content)
- Cognitive field formation (dynamic cognitive state containers)
- Dual-species extraction (shards + stardust in one efficient LLM call)

ALL PROMPTS LOADED FROM CONVEX - Universal Prompt System always enabled.

PARSING ARCHITECTURE:
- Uses run_agent() with output_schema for structured output
- Manually parses JSON using parse_response_model_str (with fallback)
- Resilient to Azure response format variations
- Same pattern as working metadata_agent.py
"""

import logging
import time
from typing import Dict, List, Any, Optional
from dataclasses import dataclass

from app.agents.agent_factory import run_agent
from app.agents.shared.precision_context_system import PrecisionContextSystem
from app.agents.agent_registry import get_agent_type_config
from app.agents.unified_intelligence.intelligence_configs import INTELLIGENCE_CONFIGS, get_intelligence_config
from app.services.agent_output_parser import get_agent_output_parser

logger = logging.getLogger(__name__)


@dataclass
class IntelligenceResult:
    """Standardized result container for intelligence operations."""
    entities: List[Dict[str, Any]]
    success: bool
    error: Optional[str] = None
    processing_time: Optional[float] = None
    metadata: Optional[Dict[str, Any]] = None


class IntelligenceAgent:
    """
    Simplified intelligence agent using unified run_agent() pipeline.
    
    Replaces 475+ lines with ~150 lines by leveraging:
    - Unified run_agent() API (no manual config creation)
    - Universal Prompt System (all prompts from Convex)
    - Reusable post actions
    - Declarative configuration
    - Built-in telemetry and error handling
    """
    
    def __init__(self):
        self.configs = INTELLIGENCE_CONFIGS
    
    async def process_content(
        self,
        user_id: str,
        content: str,
        entity_type: str,
        provider: Optional[str] = None,
        model_id: Optional[str] = None,
        model_settings: Optional[Dict[str, Any]] = None,  # Optional overrides
        **kwargs
    ) -> IntelligenceResult:
        """
        Process content to create intelligence entities using run_agent().
        
        ALL PROMPTS LOADED FROM CONVEX - No .txt files.
        
        Args:
            user_id: User identifier
            content: Content to process
            entity_type: Type of entity to extract (shard, cognitive_field, stardust)
            provider: Model provider (google/gemini, azure, aws, grok, etc.)
            model_id: Specific model to use (e.g., "gemini-2.5-pro", "gpt-4o")
            model_settings: Model parameters (temperature, max_tokens, etc.)
            **kwargs: Additional context parameters
            
        Returns:
            IntelligenceResult with extracted entities
        """
        start_time = time.time()
        
        try:
            # Validate entity type
            if entity_type not in self.configs:
                return IntelligenceResult(
                    entities=[],
                    success=False,
                    error=f"Unsupported entity type: {entity_type}",
                    processing_time=time.time() - start_time
                )
            
            config = self.configs[entity_type]
            
            # Validate response model is available
            response_model = config.get("response_model")
            if not response_model:
                logger.error(
                    f"[IntelligenceV2] No response model found for {entity_type}. "
                    f"Available config keys: {list(config.keys())}"
                )
                return IntelligenceResult(
                    entities=[],
                    success=False,
                    error=f"No response model found for entity type: {entity_type}",
                    processing_time=time.time() - start_time
                )
            
            logger.debug(
                f"[IntelligenceV2] Using response model {response_model.__name__} "
                f"for entity type {entity_type}"
            )
            
            # Get config for entity type  
            config = get_intelligence_config(entity_type)
            response_model = config["response_model"]
            post_actions = config.get("post_actions", [])
            
            # Get model settings with defaults
            temperature = model_settings.get("temperature", 0.7) if model_settings else 0.7
            max_tokens = model_settings.get("max_tokens", 20000) if model_settings else 20000
            
            logger.info(
                f"[IntelligenceV2] Processing {entity_type} - "
                f"model={provider}/{model_id or 'default'}, "
                f"temp={temperature}, "
                f"max_tokens={max_tokens}, "
                f"content_length={len(content)}"
            )
            
            # Execute with unified run_agent() - ALL prompts from Convex
            # Resolve defaults from registry if not provided
            # CRITICAL: Use default_provider/default_model (not provider/model_id) per AgentType dataclass definition
            # Pattern: PT:11 (Function Signature Verification) - verify attribute names match dataclass fields
            if provider is None:
                agent_cfg = get_agent_type_config(entity_type)
                provider = agent_cfg.default_provider
                model_id = model_id or agent_cfg.default_model
                # Use provided model_settings or fallback to registry settings
                if model_settings is None:
                    model_settings = agent_cfg.model_settings
            # Prepare model settings for run_agent
            temperature = model_settings.temperature if model_settings else None
            max_tokens = model_settings.max_tokens if model_settings else None

            result = await run_agent(
                user_id=user_id,
                input=content,
                agent_type=entity_type,
                provider=provider,
                model_id=model_id,
                temperature=temperature,
                max_tokens=max_tokens,
                output_schema=response_model,
                context_profile=PrecisionContextSystem.get_default_context_profile(
                    agent_type=f"cognitive_field_{entity_type}",
                    project_id=None  # Intelligence agents don't use project_id
                ) if entity_type == "cognitive_field" else None,
                post_actions=post_actions
            )
            
            # Parse response manually with response_model (same as metadata_agent.py line 116)
            # PHASE 5: Use centralized AgentOutputParser service
            output_parser = get_agent_output_parser()
            raw_output = result.run_output.content if hasattr(result.run_output, 'content') else result.run_output
            if hasattr(raw_output, 'get_content_as_string'):
                raw_output = raw_output.get_content_as_string()
            elif not isinstance(raw_output, str):
                raw_output = str(raw_output)
            
            parsed_response_dict = output_parser.parse_llm_output(
                raw_output=raw_output,
                artifact_model=response_model,
                artifact_type=entity_type,
                context=f"intelligence_{entity_type}"
            )
            
            # Convert dict to Pydantic model if needed
            if parsed_response_dict and isinstance(parsed_response_dict, dict):
                if isinstance(parsed_response_dict, response_model):
                    parsed_response = parsed_response_dict
                else:
                    parsed_response = response_model.model_validate(parsed_response_dict)
            else:
                parsed_response = None
            
            # Extract entities from parsed response
            entities = self._extract_entities_from_response(
                parsed_response,
                entity_type,
                user_id,
                **kwargs
            )
            
            processing_time = time.time() - start_time
            
            logger.info(
                f"[IntelligenceV2] Created {len(entities)} {entity_type} "
                f"entities in {processing_time:.2f}s using {provider}/{model_id or 'default'}"
            )
            
            return IntelligenceResult(
                entities=entities,
                success=True,
                processing_time=processing_time,
                metadata={
                    "provider": provider,
                    "model_id": model_id,
                    "entity_type": entity_type
                }
            )
            
        except Exception as e:
            logger.error(
                f"[IntelligenceV2] Failed to process {entity_type}: {e}",
                exc_info=True
            )
            return IntelligenceResult(
                entities=[],
                success=False,
                error=str(e),
                processing_time=time.time() - start_time
            )
    
    # PHASE 5: _parse_raw_response() removed - now uses AgentOutputParser service
    # See: get_agent_output_parser().parse_llm_output() for centralized parsing logic
    
    def _get_post_actions_for_entity(self, entity_type: str) -> List[str]:
        """Determine which post actions to run based on entity type."""
        
        # Common actions for all entity types
        base_actions = [
            "ConvergenceFeedback",
            "TrackIntelligenceMetrics"  # New action for intelligence-specific metrics
        ]
        
        # Entity-specific actions
        if entity_type == "cognitive_field":
            return base_actions + [
                "TriggerChaosGeneration",  # Trigger chaos after cognitive field
                "PersistCognitiveField"    # Save to storage
            ]
        elif entity_type == "shard":
            return base_actions + [
                "PersistShards",           # Save shards
                "PersistStardust"          # Save stardust from dual extraction
            ]
        elif entity_type == "stardust":
            return base_actions + [
                "PersistStardust",         # Save stardust
                "NotifyProjectOpportunity" # Notify about new opportunities
            ]
        
        return base_actions
    
    async def process_content_minimal(
        self,
        user_id: str,
        content: str = "",
        **kwargs
    ) -> IntelligenceResult:
        """
        REVOLUTIONARY MINIMAL APPROACH for cognitive field formation.
        
        ALL PROMPTS LOADED FROM CONVEX - No .txt files.
        
        Key innovations:
        1. Fetch sources BEFORE LLM call (with real Convex IDs)
        2. Pass content to LLM (not IDs - LLM doesn't know them)
        3. LLM generates minimal field (only semantic insights)
        4. Factory computes everything else (embeddings, crosslinks, metadata)
        5. SAVES TO CONVEX
        
        Args:
            user_id: User identifier
            content: Optional content to process (if not provided, uses existing shards)
            **kwargs: Additional context
            
        Returns:
            IntelligenceResult with created cognitive field
        """
        start_time = time.time()
        
        try:
            # STEP 1: Fetch sources BEFORE LLM call
            from app.convex_toolkit.api.shard_convex import get_shards
            from app.convex_toolkit.api.stardust_convex import get_stardust
            
            shards_response = await get_shards(user_id)
            stardust_response = await get_stardust(user_id)
            
            # Handle different response types (ConvexResponse object vs dict)
            if hasattr(shards_response, 'success'):
                source_shard_ids = [s["_id"] for s in shards_response.data] if shards_response.success else []
            else:
                source_shard_ids = [s["_id"] for s in shards_response.get("data", [])] if shards_response.get("success") else []
            
            if hasattr(stardust_response, 'success'):
                source_stardust_ids = [s["_id"] for s in stardust_response.data] if stardust_response.success else []
            else:
                source_stardust_ids = [s["_id"] for s in stardust_response.get("data", [])] if stardust_response.get("success") else []
            
            logger.debug(
                f"[IntelligenceV2:Minimal] Fetched {len(source_shard_ids)} shards, "
                f"{len(source_stardust_ids)} stardust"
            )
            
            if not source_shard_ids:
                logger.warning("[IntelligenceV2:Minimal] No shards found - cannot form cognitive field")
                return IntelligenceResult(
                    entities=[],
                    success=False,
                    error="No shards found to form cognitive field",
                    processing_time=time.time() - start_time
                )
            
            # STEP 2: Build prompt with shard CONTENT (not IDs)
            shard_content_list = []
            # Get shard data (handle both ConvexResponse and dict)
            shard_data = shards_response.data if hasattr(shards_response, 'data') else shards_response.get("data", [])
            
            for i, s in enumerate(shard_data[:10]):  # Limit to 10 most recent
                exact_quote = s.get('exact_quote', '')
                what_it_reveals = s.get('what_it_reveals', '')
                if exact_quote or what_it_reveals:
                    shard_content_list.append(f"Shard {i+1}: {exact_quote} - {what_it_reveals}")
            
            shard_content = "\n".join(shard_content_list) if shard_content_list else content
            
            if not shard_content.strip():
                logger.warning("[IntelligenceV2:Minimal] No shard content available")
                return IntelligenceResult(
                    entities=[],
                    success=False,
                    error="No content available for cognitive field formation",
                    processing_time=time.time() - start_time
                )
            
            logger.debug(f"[IntelligenceV2:Minimal] Prompt length: {len(shard_content)} chars")
            
            # STEP 3: Call LLM with minimal prompt - ALL prompts from Convex
            from app.models.cognitive_field_models import CognitiveFieldResponseAI
            
            result = await run_agent(
                user_id=user_id,
                input=shard_content,
                agent_type="cognitive_field_minimal",
                provider="google",
                model_id="gemini-2.0-flash-exp",
                temperature=0.7,
                max_tokens=2000,
                output_schema=CognitiveFieldResponseAI
            )
            
            # STEP 4: Parse response
            from app.utility.util_functions import extract_agent_output
            from agno.utils.string import parse_response_model_str
            
            raw_output = extract_agent_output(result.run_output)
            
            # Check if already parsed (agent auto-parsed)
            if isinstance(raw_output, CognitiveFieldResponseAI):
                logger.debug(f"[IntelligenceV2:Minimal] Agent auto-parsed response")
                parsed = raw_output
            elif isinstance(raw_output, str):
                logger.debug(f"[IntelligenceV2:Minimal] Raw output length: {len(raw_output)} chars")
                parsed = parse_response_model_str(raw_output, CognitiveFieldResponseAI)
            else:
                logger.error(f"[IntelligenceV2:Minimal] Unexpected output type: {type(raw_output)}")
                parsed = None
            
            if not parsed:
                logger.error("[IntelligenceV2:Minimal] Failed to parse minimal cognitive field")
                return IntelligenceResult(
                    entities=[],
                    success=False,
                    error="Parse failed",
                    processing_time=time.time() - start_time
                )
            
            # STEP 5: Create via minimal factory
            from app.agents.unified_intelligence.entity_factories import CognitiveFieldFactory
            
            factory_result = await CognitiveFieldFactory.create_from_ai_field_minimal(
                user_id=user_id,
                ai_field=parsed.cognitive_field,
                source_shard_ids=source_shard_ids,
                source_stardust_ids=source_stardust_ids
            )
            
            processing_time = time.time() - start_time
            
            if factory_result.success:
                logger.info(
                    f"[IntelligenceV2:Minimal] Cognitive field saved - "
                    f"{len(factory_result.created_ids)} created in {processing_time:.2f}s"
                )
                return IntelligenceResult(
                    entities=[{"_id": id, "type": "cognitive_field"} for id in factory_result.created_ids],
                    success=True,
                    processing_time=processing_time,
                    metadata={"method": "minimal_revolutionary"}
                )
            else:
                logger.error(f"[IntelligenceV2:Minimal] Factory failed: {factory_result.error}")
                return IntelligenceResult(
                    entities=[],
                    success=False,
                    error=factory_result.error,
                    processing_time=processing_time
                )
                
        except Exception as e:
            logger.error(
                f"[IntelligenceV2:Minimal] Failed to process minimal cognitive field: {e}",
                exc_info=True
            )
            return IntelligenceResult(
                entities=[],
                success=False,
                error=str(e),
                processing_time=time.time() - start_time
            )
    
    def _extract_entities_from_response(
        self,
        parsed_response: Any,
        entity_type: str,
        user_id: str,
        **kwargs
    ) -> List[Dict[str, Any]]:
        """
        Extract and format entities from parsed response.
        
        Args:
            parsed_response: Already parsed Pydantic model from _parse_raw_response
            entity_type: Type of entity to extract
            user_id: User identifier
            **kwargs: Additional context
            
        Returns:
            List of entity dictionaries ready for post actions
        """
        entities = []
        
        # Validate we have a parsed response
        if parsed_response is None:
            logger.error(f"[IntelligenceV2] No parsed response for {entity_type}")
            return []
        
        # Handle dual-species response (shards + stardust)
        if entity_type == "shard" and hasattr(parsed_response, 'shards') and hasattr(parsed_response, 'stardust_candidates'):
            # For dual species, we return the raw AI models
            # The post actions will handle storage via entity factories
            dual_entity = {
                "shards": parsed_response.shards,  # Keep as AI models, don't dump to dict
                "stardust_candidates": parsed_response.stardust_candidates  # Keep as AI models
            }
            entities.append(dual_entity)
            logger.debug(
                f"[IntelligenceV2] Extracted {len(parsed_response.shards)} shards "
                f"and {len(parsed_response.stardust_candidates)} stardust"
            )
        
        # Handle cognitive field response
        elif entity_type == "cognitive_field" and hasattr(parsed_response, 'cognitive_field'):
            # For cognitive fields, we return the AI model
            # The post action will handle storage via CognitiveFieldFactory
            field = parsed_response.cognitive_field
            entities.append(field)  # Keep as AI model, don't dump to dict
            logger.debug(f"[IntelligenceV2] Extracted cognitive field")
        
        # Handle stardust response
        elif entity_type == "stardust" and hasattr(parsed_response, 'stardust_candidates'):
            # For stardust, we return the AI models
            # The post action will handle storage via StardustFactory
            entities.extend(parsed_response.stardust_candidates)  # Keep as AI models
            logger.debug(f"[IntelligenceV2] Extracted {len(parsed_response.stardust_candidates)} stardust")
        
        return entities


# Global instance
intelligence_agent = IntelligenceAgent()
