"""
Ambient Insight Agent Factory

Creates standardized Agno Agent instances for ambient insights following established patterns.
Based on the Smart Notes pattern and Instagram agent utilities.
"""

from typing import Optional, Any
from agno.agent import Agent
from agno.models.google import Gemini
from app.config import GOOGLE_PROJECT_ID, GOOGLE_LOCATION
from app.agents.gemini_flash_utils import get_gemini_flash_client
from app.utility.util_functions import load_prompt
from app.models.ambient_insights_models import AmbientInsightsResponse
from app.agents.ambient_insights.tools.convex_tools import CONVEX_TOOLS

# Initialize shared Gemini client
client = get_gemini_flash_client()


def create_ambient_insight_agent(
    name: str,
    prompt_path: str,
    response_model: Optional[Any] = AmbientInsightsResponse,
    parse_response: bool = True,
    debug_mode: bool = True
) -> Agent:
    """
    Create a standardized ambient insight agent with Convex tools integration.
    
    Args:
        name: Agent display name
        prompt_path: Path to prompts (e.g., "ambient_insights/agents/connection")
        response_model: Pydantic response model
        parse_response: Whether to parse responses
        debug_mode: Whether to enable debug mode
        
    Returns:
        Agent: Configured Agno Agent with Convex tools
    """
    # Load prompts
    description = load_prompt(f"{prompt_path}/description")
    instructions = load_prompt(f"{prompt_path}/instructions")
    
    # Create agent configuration
    agent_config = {
        "name": name,
        "model": Gemini(
            id="gemini-2.0-flash",
            vertexai=True,
            project_id=GOOGLE_PROJECT_ID,
            location=GOOGLE_LOCATION,
            client=client
        ),
        "description": description,
        "instructions": instructions,
        "tools": CONVEX_TOOLS,  # Add Convex tools for data access
        "parse_response": parse_response,
        "debug_mode": debug_mode
    }
    
    if response_model:
        agent_config["response_model"] = response_model
    
    return Agent(**agent_config)
