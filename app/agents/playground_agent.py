from agno.agent import Agent
from agno.models.google import Gemini
from app.config import GOOGLE_PROJECT_ID, GOOGLE_LOCATION
from app.agents.gemini_flash_utils import get_gemini_flash_client
from pydantic import BaseModel

# Try to import RunResponse for robust type checking
try:
    from agno.run.response import RunResponse
except ImportError:
    RunResponse = None

class PlaygroundAgentResponse(BaseModel):
    output: str


def create_playground_agent(description: str, instructions: str) -> Agent:
    """
    Factory for a Playground Agent that uses dynamic prompts.
    Args:
        description (str): Agent description (from API input)
        instructions (str): Agent instructions (from API input)
    Returns:
        Agent: Configured Agent instance
    """
    client = get_gemini_flash_client()
    base_agent = Agent(
        name="Prompt Playground Agent",
        model=Gemini(
            id="gemini-2.0-flash-exp",
            vertexai=True,
            project_id=GOOGLE_PROJECT_ID,
            location=GOOGLE_LOCATION,
            client=client
        ),
        description=description,
        instructions=instructions,
        add_datetime_to_instructions=True,
        response_model=PlaygroundAgentResponse,
        parse_response=True
    )

    # Wrap the agent's run method to always return only the output/content
    class PlaygroundAgentWrapper:
        def __init__(self, agent):
            self.agent = agent
        def run(self, message):
            result = self.agent.run(message)
            # If result is a RunResponse, extract .content or .output
            if RunResponse and isinstance(result, RunResponse):
                # Try .content, fallback to .output, else str
                return getattr(result, 'content', getattr(result, 'output', str(result)))
            # If it has .output, return that
            if hasattr(result, 'output'):
                return result.output
            # If it has .content, return that
            if hasattr(result, 'content'):
                return result.content
            return str(result)

    return PlaygroundAgentWrapper(base_agent)
