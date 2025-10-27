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
            # Create agent configuration
            agent_config = AgentConfig(
                agent_type=entity_type,
                debug_mode=False,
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
            
            # Execute the agent with the full context
            maybe_result = agent.run(
                input=input_prompt + full_context,
                context={"user_id": user_id, **kwargs}
            )
            
            # Handle both sync and async RunOutput
            try:
                import inspect
                response = await maybe_result if inspect.isawaitable(maybe_result) else maybe_result
            except Exception as e:
                logger.error(f"[INTELLIGENCE_AGENT] Error executing agent: {e}", exc_info=True)
                return []
            
            # Extract structured response using proven utility
            from app.utility.util_functions import extract_agent_output
            try:
                structured_response = extract_agent_output(response)
                
                # Validate response structure
                if not structured_response:
                    logger.error("[INTELLIGENCE_AGENT] Empty response from agent")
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
        if entity_type == "shard" and isinstance(response, DualSpeciesResponseAI):
            # Process shards from the dual-species response
            for shard in response.shards:
                entity = shard.model_dump()
                # Ensure userId is explicitly set (not just updated)
                entity["userId"] = user_id
                entity["source_type"] = kwargs.get("source_type", "chat")
                entity["createdAt"] = int(time.time() * 1000)
                entity["updatedAt"] = int(time.time() * 1000)
                entities.append(entity)
            
            # Process stardust candidates from the dual-species response
            for stardust in response.stardust_candidates:
                entity = stardust.model_dump()
                # Ensure userId is explicitly set (not just updated)
                entity["userId"] = user_id
                entity["source_type"] = kwargs.get("source_type", "chat")
                entity["createdAt"] = int(time.time() * 1000)
                entity["updatedAt"] = int(time.time() * 1000)
                entities.append(entity)
            
            logger.info(f"[INTELLIGENCE_AGENT] Generated {len(response.shards)} shards and {len(response.stardust_candidates)} stardust candidates")
        
        elif entity_type == "crystal":
            # Handle crystal response structure using Pydantic model_dump()
            if hasattr(response, 'crystals'):
                for crystal in response.crystals:
                    entity = crystal.model_dump()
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


# Global instance for singleton pattern
intelligence_agent = IntelligenceAgent()
