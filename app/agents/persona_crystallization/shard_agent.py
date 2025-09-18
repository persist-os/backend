""" Agent for extracting shards from a conversation """

import asyncio
import json
from typing import List
from app.agents.agent_factory import create_agent
from app.convex_toolkit.api.crystal_convex import save_shard_response
from app.models.crystal_models import CrystalShard, CrystalShardCreate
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
    if isinstance(content, CrystalShard):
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
        return [CrystalShard(**content)]
    elif isinstance(content, str):
        # Try to parse JSON
        try:
            parsed = json.loads(content)
            if isinstance(parsed, list):
                return [CrystalShard(**item) for item in parsed]
            else:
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
        response_model=CrystalShard,
        parse_response=True
    )


async def process_content_to_shards(user_id: str, content: str) -> tuple[str, CrystalShard]:
    """Process content and return a tuple of (convex_id, CrystalShard)."""
    shard_agent = await create_shard_agent(user_id)
    response = shard_agent.run(content)
    shards = _extract_content_from_runoutput(response)
    
    # Save the first shard (should only be one for single content processing)
    if shards:
        response = await save_shard_response(user_id, shards[0])
        if not response.success:
            raise ValueError(f"Failed to save shard: {response.error}")
        # Return the Convex ID and the shard
        return response.data, shards[0]
    else:
        raise ValueError("No shards extracted from agent response")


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


