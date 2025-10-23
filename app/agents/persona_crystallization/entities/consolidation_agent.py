"""
Consolidation Agent - Semantic similarity analysis for entity deduplication.

This agent uses LLM reasoning with user context to make nuanced decisions about
whether two intelligence entities (crystals or stardust) represent the same concept.
"""

import logging
from typing import Optional
from app.agents.agent_factory import create_agent, AgentConfig, AIModelConfig
from app.models.entity_models import ConsolidationResult

logger = logging.getLogger(__name__)


class ConsolidationAgent:
    """
    Agent for determining if two intelligence entities should be consolidated.
    
    Uses gemini-2.0-flash with user context enrichment for high-quality semantic analysis.
    """
    
    def __init__(self, user_id: str):
        """
        Initialize the consolidation agent.
        
        Args:
            user_id: User ID for context enrichment
        """
        self.user_id = user_id
        logger.info(f"[ConsolidationAgent] Initialized for user: {user_id}")
    
    async def check_similarity(
        self,
        candidate_name: str,
        candidate_description: str,
        candidate_confidence: float,
        candidate_stage: str,
        existing_name: str,
        existing_description: str,
        existing_confidence: float,
        existing_stage: str,
        entity_type: str = "intelligence"
    ) -> ConsolidationResult:
        """
        Check if two entities represent the same concept using LLM reasoning.
        
        Args:
            candidate_name: Name of the new entity
            candidate_description: Description of the new entity
            candidate_confidence: Confidence score of new entity
            candidate_stage: Lifecycle stage of new entity
            existing_name: Name of the existing entity
            existing_description: Description of existing entity
            existing_confidence: Confidence score of existing entity
            existing_stage: Lifecycle stage of existing entity
            entity_type: Type of entity being compared (for context)
            
        Returns:
            ConsolidationResult with similarity decision and consolidation guidance
        """
        try:
            # Create agent with context enrichment enabled
            agent_config = AgentConfig(
                agent_type="consolidation",
                provider="google",
                model_id="gemini-2.0-flash-exp",
                model_settings=AIModelConfig(temperature=0.0),  # Deterministic for consistency
                required_prompts=["description", "instructions"]
            )
            
            agent = create_agent(
                user_id=self.user_id,
                agent_config=agent_config,
                response_model=ConsolidationResult,
                additional_context={
                    "entity_type": entity_type,
                    "candidate_name": candidate_name,
                    "candidate_description": candidate_description,
                    "candidate_confidence": f"{candidate_confidence:.2f}",
                    "candidate_stage": candidate_stage,
                    "existing_name": existing_name,
                    "existing_description": existing_description,
                    "existing_confidence": f"{existing_confidence:.2f}",
                    "existing_stage": existing_stage
                }
            )
            
            # Run agent (prompts are loaded automatically from instructions.txt)
            response = await agent.arun("")
            
            # Extract content using established pattern
            from app.utils.runoutput_utils import extract_content_from_runoutput
            content = extract_content_from_runoutput(response)
            
            # Parse structured response
            import json
            if isinstance(content, ConsolidationResult):
                result = content
            elif isinstance(content, dict):
                result = ConsolidationResult(**content)
            else:
                result = ConsolidationResult(**json.loads(content))
            
            logger.debug(
                f"[ConsolidationAgent] Comparison: '{candidate_name}' vs '{existing_name}' | "
                f"is_duplicate: {result.is_duplicate} | confidence: {result.confidence:.2f}"
            )
            
            return result
            
        except Exception as e:
            logger.error(
                f"[ConsolidationAgent] Error checking similarity: {str(e)}",
                exc_info=True
            )
            # Return safe default on error (not duplicate)
            return ConsolidationResult(
                is_duplicate=False,
                confidence=0.0,
                reasoning=f"Error during analysis: {str(e)}"
            )

