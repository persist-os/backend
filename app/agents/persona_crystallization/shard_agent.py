""" Agent for extracting shards from a conversation """

from app.agents.agent_factory import create_agent
from app.convex_toolkit.api.crystal_convex import save_shard_response
# Load in models
from app.models.crystal_models import CrystalShard
from app.user_persona_toolkit.user_info_fetcher import get_user_info_and_persona

# Create an agent and run it to extract shards from a conversation

def create_shard_agent(user_id: str, user_info: str):
    shard_agent = create_agent(
        user_id = user_id,
        user_info=user_info,
        agent_type="shard",
        response_model=CrystalShard,
        parse_response=True
    )
    return shard_agent

def shard_agent_runner(user_id: str):
    user_info = get_user_info_and_persona(user_id)
    shard_agent = create_shard_agent(user_id, user_info)
    # run the agent
    response = shard_agent.run(user_id)
    # save the response to the database
    save_shard_response(user_id, response)
    return response

