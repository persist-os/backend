"""
Smart Note Agent orchestration and pipeline logic.

Coordinates the full analysis workflow, including data fetching, agent execution, response parsing, and result storage for Smart Note analysis.
"""
import time
import json
from typing import Dict, Any, Optional
from agno.team import Team
from agno.models.google import Gemini
from app.config import GOOGLE_PROJECT_ID, GOOGLE_LOCATION
from app.agents.gemini_flash_utils import get_gemini_flash_client
from app.agents.smart_notes.agent import brainstorm_agent, summary_agent, action_agent
from app.utility.util_functions import load_prompts

# Load team prompts from files
team_prompts = load_prompts("smart_note_team")
TEAM_DESCRIPTION = team_prompts["description"]
TEAM_INSTRUCTIONS = team_prompts["instructions"]

# Explicitly set Gemini as the Team's model for routing
team_gemini_model = Gemini(
    id="gemini-2.0-flash-exp",
    vertexai=True,
    project_id=GOOGLE_PROJECT_ID,
    location=GOOGLE_LOCATION,
    client=get_gemini_flash_client()
)

# Set up the team with all agents
smart_note_team = Team(
    members=[brainstorm_agent, summary_agent, action_agent],
    mode="route",
    name="Smart Note Team",
    description=TEAM_DESCRIPTION,
    instructions=TEAM_INSTRUCTIONS,
    model=team_gemini_model,
)

# The note parameter must be a dict with at least 'content' key.
async def run_smart_note_agent(note: Dict[str, Any]) -> Dict[str, Any]:
    """
    Run the smart note team on the provided note dict (must include 'content').
    The note is wrapped as a user message and passed to the Team for LLM-based routing.
    """
    import traceback
    if not isinstance(note, dict) or "content" not in note:
        return {"success": False, "error": "Note must be a dict with 'content'."}
    try:
        # Wrap the note as a user message for the LLM
        message = {"role": "user", "content": note["content"]}
        result = smart_note_team.run(message, stream=False)
        # Extract .content if present
        if hasattr(result, 'content'):
            agent_content = result.content
        else:
            agent_content = result
        # If agent_content is a Pydantic model, convert to dict
        if hasattr(agent_content, 'model_dump'):
            agent_content = agent_content.model_dump()
        return {"success": True, "data": agent_content}
    except Exception as e:
        return {"success": False, "error": str(e), "trace": traceback.format_exc()}
    