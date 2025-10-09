"""
Factory for creating shard extraction agents.

This module provides utilities for creating and configuring AI agents
specifically for shard extraction tasks.
"""

import logging
from typing import Optional

from app.agents.agent_factory import create_agent
from app.models.crystal_models import ShardResponseAI, DualSpeciesResponseAI
from app.agents.shared.context_enrichment_service import ContextEnrichmentService

logger = logging.getLogger(__name__)


async def create_shard_agent(user_id: str, user_info: Optional[str] = None, use_dual_species: bool = True):
    """
    Create a shard agent for extracting AI-generated crystal shard content.
    
    Args:
        user_id: User identifier
        user_info: Optional user information. If None, will be fetched via ContextEnrichmentService.
        use_dual_species: If True, uses DualSpeciesResponseAI (extracts shards + stardust). 
                         If False, uses legacy ShardResponseAI (shards only). Default True.
        
    Returns:
        Configured agent instance ready for shard extraction
    """
    if user_info is None:
        logger.info(f"💎 [SHARD AGENT] Fetching user context for {user_id}")
        
        # Get user context via enrichment service (no vector search for shard formation)
        user_context_result = await ContextEnrichmentService.enrich_context(
            user_id=user_id,
            user_message="",  # No specific message for shard formation
            use_vector_search=False,  # Don't use vector search for shard formation
            include_user_info=True
        )
        
        user_info = user_context_result.get("user_info_formatted", "")
        
        if user_info:
            logger.info(f"✅ [SHARD AGENT] User context fetched successfully for {user_id}")
        else:
            logger.warning(f"⚠️ [SHARD AGENT] No user context available for {user_id}")
    
    # Choose response model based on dual_species flag
    response_model = DualSpeciesResponseAI if use_dual_species else ShardResponseAI
    model_name = "DualSpecies" if use_dual_species else "Shards-only"
    
    logger.info(f"🌟 [SHARD AGENT] Creating agent with {model_name} extraction")
    
    return create_agent(
        user_id=user_id,
        user_info=user_info,
        agent_type="shard",
        response_model=response_model,  # DualSpeciesResponseAI or ShardResponseAI
        parse_response=True
    )
