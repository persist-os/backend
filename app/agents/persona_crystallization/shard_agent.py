""" Agent for extracting shards from a conversation """

from typing import List
from app.agents.agent_factory import create_agent
from app.convex_toolkit.api.crystal_convex import save_shard_response
from app.models.crystal_models import CrystalShard, CrystalShardCreate
from app.user_persona_toolkit.user_info_fetcher import get_user_info_and_persona


def create_shard_agent(user_id: str, user_info: str = None):
    """Create a shard agent for extracting crystal shards from content."""
    if user_info is None:
        user_info = get_user_info_and_persona(user_id)
    
    return create_agent(
        user_id=user_id,
        user_info=user_info,
        agent_type="shard",
        response_model=CrystalShard,
        parse_response=True
    )


def process_content_to_shards(user_id: str, content: str) -> CrystalShard:
    """Process content and return a CrystalShard."""
    shard_agent = create_shard_agent(user_id)
    response = shard_agent.run(content)
    save_shard_response(user_id, response)
    return response


def process_batch_to_shards(user_id: str, batch_content: str) -> List[CrystalShard]:
    """Process batch content and return multiple CrystalShards."""
    shard_agent = create_shard_agent(user_id)
    response = shard_agent.run(batch_content)
    
    # Handle both single shard and multiple shards
    if isinstance(response, list):
        shards = response
    else:
        shards = [response]
    
    # Save all shards
    for shard in shards:
        save_shard_response(user_id, shard)
    
    return shards


