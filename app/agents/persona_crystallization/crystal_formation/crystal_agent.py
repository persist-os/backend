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
    from app.agents.agent_factory import create_agent, AIModelConfig
    
    # Configure model with limited max_tokens to prevent excessive responses
    model_config = AIModelConfig(
        max_tokens=4000,  # Limit response size to prevent malformed JSON
        temperature=0.7   # Balanced creativity vs consistency
    )
    
    crystal_agent = create_agent(
        user_id=user_id,
        agent_type="crystal",
        response_model=CrystalListResponse,  # Use wrapper model instead of List[Crystal]
        parse_response=True,
        model_config=model_config
    )
    return crystal_agent

async def crystal_agent_runner(user_id: str):
    crystal_agent = create_crystal_agent(user_id)
    # run the agent
    response = crystal_agent.run(user_id)
    # Use batch operation for atomicity
    if response.crystals:
        crystal_operations = [
            {"type": "create", "data": {**crystal.dict(), "userId": user_id}}
            for crystal in response.crystals
        ]
        # TODO: Implement batch_create_crystals function
        # For now, use individual creates but log the need for batch operation
        logger.warning(f"[CRYSTAL AGENT] Using individual creates - should implement batch operation for {len(response.crystals)} crystals")
        for crystal in response.crystals:
            await create_crystal(
                crystal_data={**crystal.dict(), "userId": user_id}
            )
    return response