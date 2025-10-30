"""
🤖 Intelligence Agent - Centralized AI Agent for Intelligence Processing

This agent handles all LLM interactions for intelligence entity creation:
- Shard extraction (psychological insights from content)
- Crystal formation (personality patterns from shards)
- Stardust detection (project opportunities from content)
- Dual-species extraction (shards + stardust in one efficient LLM call)

Uses agent_factory for consistent agent creation and management.
This centralizes all AI processing logic in one place, eliminating duplication
across 15+ separate agent files.
"""

import logging
import time
from typing import Dict, List, Any, Optional
from dataclasses import dataclass

from pydantic import ValidationError

from agno.utils.string import parse_response_model_str

from app.agents.agent_factory import create_agent, AgentConfig, ModelProvider
from app.agents.unified_intelligence.intelligence_configs import INTELLIGENCE_CONFIGS
from app.models.shard_models import DualSpeciesResponseAI

logger = logging.getLogger(__name__)


@dataclass
class AgentResult:
    """
    Standardized result container for intelligence agent operations.
    
    This ensures consistent return format across all agent operations,
    making error handling and integration predictable.
    """
    entities: List[Dict[str, Any]]  # List of entities created by the agent
    success: bool  # Whether the agent operation succeeded
    error: Optional[str] = None  # Error message if operation failed
    processing_time: Optional[float] = None  # Time taken for processing


class IntelligenceAgent:
    """
    Centralized agent for all intelligence processing.
    
    This agent replaces 15+ separate agent files with one beautiful,
    centralized system that handles all LLM interactions for intelligence
    entity creation. It uses the agent_factory for consistent agent
    creation and management.
    """
    
    def __init__(self):
        # Load configurations for all entity types
        self.configs = INTELLIGENCE_CONFIGS
    
    async def process_content(
        self,
        user_id: str,
        content: str,
        entity_type: str,
        **kwargs
    ) -> AgentResult:
        """Process content to create intelligence entities.
        
        This is the main entry point for all intelligence processing.
        It uses the agent factory pattern for consistent agent creation.
        """
        start_time = time.time()
        
        try:
            # Validate entity type
            if entity_type not in self.configs:
                return AgentResult(
                    entities=[],
                    success=False,
                    error=f"Unsupported entity type: {entity_type}",
                    processing_time=time.time() - start_time
                )
            
            # Process based on entity type using centralized helper
            config = self.configs[entity_type]
            
            # Set appropriate prompt based on entity type
            if entity_type == "shard":
                input_prompt = ("Extract shards and stardust from the content below. "
                               "Focus on identifying psychological insights (shards) and "
                               "potential project opportunities (stardust).\n\n")
            elif entity_type == "cognitive_field":
                # Get chaos insight for cognitive field formation
                chaos_context = await self._get_chaos_context(user_id)
                input_prompt = (f"Form a cognitive field from the content below. "
                               f"A cognitive field is a dynamic cognitive state container "
                               f"that serves as a shared intelligence substrate between AIs and humans. "
                               f"Create field nodes, crosslinks, semantic metadata, and transparency layers. "
                               f"{chaos_context}\n\n")
            else:
                input_prompt = f"Extract {entity_type} entities from the content below.\n\n"
            
            entities = await self._execute_agent_extraction(
                user_id=user_id,
                content=content,
                entity_type=entity_type,
                response_model=config["response_model"],
                input_prompt=input_prompt,
                **kwargs
            )
            
            processing_time = time.time() - start_time
            logger.info(
                f"[INTELLIGENCE_AGENT] Created {len(entities)} {entity_type} "
                f"entities in {processing_time:.2f}s"
            )
            
            # Trigger chaos generation after cognitive field formation
            if entity_type == "cognitive_field" and entities:
                await self._trigger_chaos_generation(user_id, content, entities)
            
            return AgentResult(
                entities=entities,
                success=True,
                processing_time=processing_time
            )
            
        except Exception as e:
            logger.error(
                f"[INTELLIGENCE_AGENT] Failed to process {entity_type}: {e}", 
                exc_info=True
            )
            return AgentResult(
                entities=[],
                success=False,
                error=str(e),
                processing_time=time.time() - start_time
            )
    
    async def _execute_agent_extraction(
        self,
        user_id: str,
        content: str,
        entity_type: str,
        response_model: Any,
        input_prompt: str,
        **kwargs
    ) -> List[Dict[str, Any]]:
        """
        Centralized agent execution flow for all entity types.
        
        This helper function centralizes the common execution pattern:
        1. Create agent configuration
        2. Create agent with context
        3. Execute agent
        4. Handle async/sync response
        5. Extract structured response
        6. Validate response
        7. Convert to storage format
        
        Args:
            user_id: User identifier
            content: Content to process
            entity_type: Type of entity being extracted
            response_model: Pydantic model for response validation
            input_prompt: Prompt to send to the agent
            **kwargs: Additional parameters
            
        Returns:
            List of entities in storage format
        """
        
        try:
            # Create agent configuration with debug mode enabled
            agent_config = AgentConfig(
                agent_type=entity_type,
                debug_mode=True,  # Enable debug mode for full logging
                add_dependencies_to_context=True,
                add_datetime_to_context=True
            )
            
            # Create agent with context
            agent = create_agent(
                user_id=user_id,
                agent_config=agent_config,
                response_model=response_model,
                additional_context={"content": content, **kwargs}
            )
            
            # Build the full context with content and any additional context
            full_context = content
            if "additional_context" in kwargs:
                full_context = f"{kwargs['additional_context']}\n\n{content}"
            
            # Log what we're sending to the AI
            full_input = input_prompt + full_context
            logger.info(f"[INTELLIGENCE_AGENT] 🔍 Content Length: {len(full_input)} characters")
            
            run_events: List[Any] = []

            response_obj: Any

            # Execute the agent with full context, preferring the debug-friendly run_with_events helper
            if hasattr(agent, "run_with_events"):
                try:
                    response_obj, run_events = agent.run_with_events(
                        input=full_input,
                        context={"user_id": user_id, **kwargs}
                    )
                except Exception as run_events_error:
                    logger.warning(
                        "[INTELLIGENCE_AGENT] run_with_events failed (%s); falling back to agent.run",
                        run_events_error,
                        exc_info=True,
                    )
                    response_obj = agent.run(
                        input=full_input,
                        context={"user_id": user_id, **kwargs},
                        stream=False
                    )
            else:
                response_obj = agent.run(
                    input=full_input,
                    context={"user_id": user_id, **kwargs},
                    stream=False
                )
            
            # Handle both sync and async RunOutput (fallback safety)
            try:
                import inspect
                if inspect.isawaitable(response_obj):
                    response_obj = await response_obj
                elif inspect.isasyncgen(response_obj):
                    response_obj = [item async for item in response_obj]
                elif inspect.isgenerator(response_obj):
                    response_obj = list(response_obj)

                # If streaming yielded events, grab the final RunOutput element
                if isinstance(response_obj, list):
                    if not run_events:
                        run_events = [
                            chunk for chunk in response_obj
                            if hasattr(chunk, "eventType") or hasattr(chunk, "event_type")
                        ]
                    response = next(
                        (chunk for chunk in reversed(response_obj) if hasattr(chunk, "content")), 
                        response_obj[-1] if response_obj else None
                    )
                else:
                    response = response_obj
            except Exception as e:
                logger.error(f"[INTELLIGENCE_AGENT] Error executing agent: {e}", exc_info=True)
                return []
            
            # Emit run events when debug mode is enabled to assist troubleshooting
            if run_events and agent_config.debug_mode:
                for event in run_events:
                    try:
                        logger.debug(
                            "[INTELLIGENCE_AGENT] Event %s | %s",
                            getattr(event, "eventType", "UnknownEvent"),
                            getattr(event, "event", {})
                        )
                    except Exception:
                        logger.debug("[INTELLIGENCE_AGENT] Event payload: %s", event)
            
            # Extract structured response - check for parsed Pydantic model first
            try:
                # Check if agent parsed the response into the Pydantic model
                structured_response = None

                if response_model:
                    candidate_output = None

                    if hasattr(response, 'output_schema') and response.output_schema is not None:
                        candidate_output = response.output_schema
                        logger.info(f"[INTELLIGENCE_AGENT] ✅ Using output_schema instance: {type(candidate_output)}")
                    else:
                        from app.utility.util_functions import extract_agent_output
                        candidate_output = extract_agent_output(response)

                    if candidate_output is None:
                        raise ValueError("Empty response received from agent")

                    structured_response = self._coerce_to_response_model(candidate_output, response_model)
                else:
                    from app.utility.util_functions import extract_agent_output
                    structured_response = extract_agent_output(response)
                
                # Validate response structure
                if not structured_response:
                    logger.error("[INTELLIGENCE_AGENT] Empty structured response")
                    return []
                
            except Exception as e:
                logger.error(f"[INTELLIGENCE_AGENT] Failed to parse agent response: {e}", exc_info=True)
                return []
            
            # Convert to storage format
            entities = await self._convert_to_storage_format(
                user_id, entity_type, structured_response, **kwargs
            )
            
            logger.info(f"[INTELLIGENCE_AGENT] Generated {len(entities)} {entity_type} entities")
            return entities
            
        except Exception as e:
            logger.error(
                f"[INTELLIGENCE_AGENT] Failed to create {entity_type} entities: {e}", 
                exc_info=True
            )
            return []

    def _coerce_to_response_model(self, raw_content: Any, response_model: Any) -> Any:
        """
        Guarantee that the agent output conforms to the expected Pydantic response model.
        """
        if response_model is None:
            raise ValueError("Response model is required for structured intelligence outputs")

        try:
            # Already the desired model instance
            if isinstance(raw_content, response_model):
                return raw_content

            # Another Pydantic model instance -> convert with model_dump
            if hasattr(raw_content, "model_dump"):
                data = raw_content.model_dump()
                return response_model.model_validate(data)

            # Native dict payload -> validate directly
            if isinstance(raw_content, dict):
                return response_model.model_validate(raw_content)

            # String payload -> leverage Agno structured-output parser
            if isinstance(raw_content, str):
                parsed = parse_response_model_str(raw_content, response_model)
                if parsed is None:
                    preview = raw_content[:500] + ("..." if len(raw_content) > 500 else "")
                    logger.error(
                        "[INTELLIGENCE_AGENT] Parser returned None for raw string content preview: %s",
                        preview,
                    )
                    raise ValueError("Structured parser returned None")

                if isinstance(parsed, response_model):
                    return parsed

                if hasattr(parsed, "model_dump"):
                    return response_model.model_validate(parsed.model_dump())

                if isinstance(parsed, dict):
                    return response_model.model_validate(parsed)

                raise ValueError(f"Parser produced unsupported type: {type(parsed)}")

            raise ValueError(f"Unsupported agent output type: {type(raw_content)}")

        except ValidationError as validation_error:
            logger.error(
                "[INTELLIGENCE_AGENT] Response validation failed: %s",
                validation_error,
                exc_info=True,
            )
            raise
        except Exception:
            logger.error(
                "[INTELLIGENCE_AGENT] Failed to coerce agent output into %s",
                getattr(response_model, "__name__", repr(response_model)),
                exc_info=True,
            )
            raise

    async def _convert_to_storage_format(
        self,
        user_id: str,
        entity_type: str,
        response: Any,
        **kwargs
    ) -> List[Dict[str, Any]]:
        """
        Convert AI response to standardized storage format using Pydantic models.
        
        This method takes the structured AI response and converts it to the
        format expected by the storage system using Pydantic's model_dump()
        method for consistent field mapping.
        
        Args:
            user_id: User identifier
            entity_type: Type of entity being converted
            response: Structured AI response
            **kwargs: Additional parameters
            
        Returns:
            List of entities in storage format
        """
        
        entities = []
        
        # Handle dual-species response (shards + stardust)
        if entity_type == "shard" and hasattr(response, 'shards') and hasattr(response, 'stardust_candidates'):
            # Return the dual-species response as a single entity for the unified system to process
            dual_entity = {
                "shards": [shard.model_dump() for shard in response.shards],
                "stardust_candidates": [stardust.model_dump() for stardust in response.stardust_candidates]
            }
            entities.append(dual_entity)
            
            logger.info(f"[INTELLIGENCE_AGENT] ✅ Generated {len(response.shards)} shards and {len(response.stardust_candidates)} stardust candidates")
            logger.info(f"[INTELLIGENCE_AGENT] 🔍 Full AI Response: {response}")
        
        elif entity_type == "cognitive_field":
            # Handle cognitive field response structure using Pydantic model_dump()
            if hasattr(response, 'cognitive_field') or hasattr(response, 'cognitive_fields'):
                field = response.cognitive_field
                entity = field.model_dump()
                # Ensure userId is explicitly set (not just updated)
                entity["userId"] = user_id
                entity["source_type"] = kwargs.get("source_type", "chat")
                entity["createdAt"] = int(time.time() * 1000)
                entity["updatedAt"] = int(time.time() * 1000)
                entities.append(entity)
        
        elif entity_type == "stardust":
            # Handle stardust response structure using Pydantic model_dump()
            if hasattr(response, 'stardust_candidates'):
                for stardust in response.stardust_candidates:
                    entity = stardust.model_dump()
                    # Ensure userId is explicitly set (not just updated)
                    entity["userId"] = user_id
                    entity["source_type"] = kwargs.get("source_type", "chat")
                    entity["createdAt"] = int(time.time() * 1000)
                    entity["updatedAt"] = int(time.time() * 1000)
                    entities.append(entity)
        
        return entities

    async def _get_chaos_context(self, user_id: str) -> str:
        """Get chaos insight for cognitive field formation context."""
        try:
            from app.agents.chaos_engine.chaos_engine_service import chaos_engine_service
            
            chaos_context = await chaos_engine_service.get_chaos_for_agent(user_id)
            if chaos_context:
                logger.info(f"[INTELLIGENCE_AGENT] Injected chaos context for user {user_id}")
                return chaos_context
            else:
                logger.debug(f"[INTELLIGENCE_AGENT] No chaos context available for user {user_id}")
                return ""
                
        except Exception as e:
            logger.error(f"[INTELLIGENCE_AGENT] Failed to get chaos context: {e}", exc_info=True)
            return ""
    
    async def _trigger_chaos_generation(self, user_id: str, content: str, entities: List[Dict[str, Any]]) -> None:
        """Trigger chaos generation after cognitive field formation."""
        try:
            from app.agents.chaos_engine.chaos_engine_service import chaos_engine_service
            
            # Create trigger context from cognitive field formation
            trigger_context = {
                "user_message": content[:500],  # Truncate for context
                "trigger_source": "cognitive_field_formation",
                "entities_created": len(entities),
                "entity_type": "cognitive_field"
            }
            
            success = await chaos_engine_service.trigger_chaos_generation(user_id, trigger_context)
            if success:
                logger.info(f"[INTELLIGENCE_AGENT] Triggered chaos generation for user {user_id}")
            else:
                logger.warning(f"[INTELLIGENCE_AGENT] Failed to trigger chaos generation for user {user_id}")
                
        except Exception as e:
            logger.error(f"[INTELLIGENCE_AGENT] Error triggering chaos generation: {e}", exc_info=True)


# Global instance for singleton pattern
intelligence_agent = IntelligenceAgent()
