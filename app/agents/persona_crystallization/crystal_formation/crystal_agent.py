""" Agent for crystallizing a shard into a crystal """

from app.agents.agent_factory import create_agent
from app.convex_toolkit.api.crystal_convex import create_crystal
from app.models.crystal_models import Crystal
from typing import List
from pydantic import BaseModel

# Create a wrapper model for the list of crystals to avoid subscripted generics issues
class CrystalListResponse(BaseModel):
    crystals: List[Crystal]

# Create an agent and run it to crystallize a shard into a crystal

def create_crystal_agent(user_id: str):
    crystal_agent = create_agent(
        user_id = user_id,
        agent_type="crystal",
        response_model=CrystalListResponse,  # Use wrapper model instead of List[Crystal]
        parse_response=True
    )
    return crystal_agent

async def crystal_agent_runner(user_id: str):
    crystal_agent = create_crystal_agent(user_id)
    # run the agent
    response = crystal_agent.run(user_id)
    # save each crystal to the database
    for crystal in response.crystals:
        await create_crystal(
            crystal_data={**crystal.dict(), "userId": user_id}
        )
    return response