""" 
Agent for extracting multiple crystal shards from a conversation.

This agent processes conversations and extracts multiple psychological insights
as crystal shards in a single pass, making it more efficient than processing
individual insights one at a time.
"""

import asyncio
import json
from typing import List
from app.agents.agent_factory import create_agent
from app.convex_toolkit.api.crystal_convex import save_shard_response
from app.models.crystal_models import CrystalShard, CrystalShardCreate, ShardResponse
from app.user_persona_toolkit.user_info_fetcher import get_user_info_and_persona


def _extract_content_from_runoutput(result) -> List[CrystalShard]:
    """
    Extract CrystalShard objects from agent RunOutput result.
    
    Args:
        result: RunOutput object from agent.run()
        
    Returns:
        List of CrystalShard objects
    """
    # Handle RunOutput object
    if hasattr(result, 'content'):
        content = result.content
    else:
        content = result
    
    # Handle different content types
    if isinstance(content, ShardResponse):
        # New structured response with shards field
        return content.shards
    elif isinstance(content, CrystalShard):
        return [content]
    elif isinstance(content, list):
        # Validate all items are CrystalShard objects
        shards = []
        for item in content:
            if isinstance(item, CrystalShard):
                shards.append(item)
            elif isinstance(item, dict):
                shards.append(CrystalShard(**item))
            else:
                raise ValueError(f"Unexpected item type in list: {type(item)}")
        return shards
    elif isinstance(content, dict):
        # Check if it's a ShardResponse dict with shards field
        if 'shards' in content:
            shard_data = content['shards']
            if isinstance(shard_data, list):
                return [CrystalShard(**item) for item in shard_data]
            else:
                raise ValueError(f"Expected 'shards' to be a list, got: {type(shard_data)}")
        else:
            # Single shard dict
            return [CrystalShard(**content)]
    elif isinstance(content, str):
        # Try to parse JSON
        try:
            parsed = json.loads(content)
            if isinstance(parsed, dict) and 'shards' in parsed:
                # Structured response
                return [CrystalShard(**item) for item in parsed['shards']]
            elif isinstance(parsed, list):
                # Array of shards
                return [CrystalShard(**item) for item in parsed]
            else:
                # Single shard
                return [CrystalShard(**parsed)]
        except json.JSONDecodeError:
            raise ValueError(f"Could not parse JSON from string content: {content}")
    else:
        raise ValueError(f"Unexpected content type: {type(content)}")


async def create_shard_agent(user_id: str, user_info: str = None):
    """Create a shard agent for extracting crystal shards from content."""
    if user_info is None:
        user_info = await get_user_info_and_persona(user_id)
    
    return create_agent(
        user_id=user_id,
        user_info=user_info,
        agent_type="shard",
        response_model=ShardResponse,
        parse_response=True
    )


async def process_content_to_shards(user_id: str, content: str) -> List[tuple[str, CrystalShard]]:
    """Process content and return multiple tuples of (convex_id, CrystalShard)."""
    shard_agent = await create_shard_agent(user_id)
    response = shard_agent.run(content)
    shards = _extract_content_from_runoutput(response)
    
    # Save all shards and collect results
    results = []
    for shard in shards:
        response = await save_shard_response(user_id, shard)
        if not response.success:
            raise ValueError(f"Failed to save shard: {response.error}")
        # Collect the Convex ID and shard
        results.append((response.data, shard))
    
    if not results:
        raise ValueError("No shards extracted from agent response")
    
    return results


async def process_content_to_single_shard(user_id: str, content: str) -> tuple[str, CrystalShard]:
    """
    Legacy function: Process content and return the first shard only.
    
    This function is provided for backward compatibility.
    Use process_content_to_shards() for the new multi-shard behavior.
    """
    results = await process_content_to_shards(user_id, content)
    if not results:
        raise ValueError("No shards extracted from agent response")
    return results[0]  # Return just the first shard for backward compatibility


async def process_batch_to_shards(user_id: str, batch_content: str) -> List[tuple[str, CrystalShard]]:
    """Process batch content and return multiple tuples of (convex_id, CrystalShard)."""
    shard_agent = await create_shard_agent(user_id)
    response = shard_agent.run(batch_content)
    shards = _extract_content_from_runoutput(response)
    
    # Save all shards and collect results
    results = []
    for shard in shards:
        response = await save_shard_response(user_id, shard)
        if not response.success:
            raise ValueError(f"Failed to save shard: {response.error}")
        # Collect the Convex ID and shard
        results.append((response.data, shard))
    
    return results


