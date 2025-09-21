"""
Factory for creating shard extraction agents.

This module provides utilities for creating and configuring AI agents
specifically for shard extraction tasks.
"""

from typing import Optional

from app.agents.agent_factory import create_agent
from app.models.crystal_models import ShardResponseAI
from app.user_persona_toolkit.user_info_fetcher import get_user_info_and_crystals


async def create_shard_agent(user_id: str, user_info: Optional[str] = None):
    """
    Create a shard agent for extracting AI-generated crystal shard content.
    
    Args:
        user_id: User identifier
        user_info: Optional user information. If None, will be fetched automatically.
        
    Returns:
        Configured agent instance ready for shard extraction
    """
    if user_info is None:
        user_info = await get_user_info_and_crystals(user_id)
    
    return create_agent(
        user_id=user_id,
        user_info=user_info,
        agent_type="shard",
        response_model=ShardResponseAI,  # Use AI-only model
        parse_response=True
    )
