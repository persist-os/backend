"""
Smart Note Agent orchestration and pipeline logic.

Coordinates the full analysis workflow, including data fetching, agent execution, response parsing, 
and result storage for Smart Note analysis using the 7-agent architecture.
"""
import time
import json
from typing import Dict, Any, Optional
from agno.team import Team
from agno.models.google import Gemini
from app.config import GOOGLE_PROJECT_ID, GOOGLE_LOCATION
from app.agents.gemini_flash_utils import get_gemini_flash_client
from app.agents.smart_notes.agent import (
    audience_platform_agent,
    pillar_intent_agent,
    style_format_agent,
    timing_trend_agent,
    brand_optimization_agent,
    content_remix_agent,
    clarity_friction_agent,
)
from app.utility.util_functions import load_prompt

# Load team prompts directly from files
TEAM_DESCRIPTION = load_prompt("smart_note_team/description")
TEAM_INSTRUCTIONS = load_prompt("smart_note_team/instructions")

# Explicitly set Gemini as the Team's model for routing
team_gemini_model = Gemini(
    id="gemini-2.0-flash-exp",
    vertexai=True,
    project_id=GOOGLE_PROJECT_ID,
    location=GOOGLE_LOCATION,
    client=get_gemini_flash_client(),
)

# Set up the team with all 7 agents
smart_note_team = Team(
    members=[
        audience_platform_agent,
        pillar_intent_agent, 
        style_format_agent,
        timing_trend_agent,
        brand_optimization_agent,
        content_remix_agent,
        clarity_friction_agent
    ],
    mode="route",
    name="Smart Note Team",
    description=TEAM_DESCRIPTION,
    instructions=TEAM_INSTRUCTIONS,
    model=team_gemini_model,
    enable_agentic_context=True,
    get_member_information_tool=True,
)

# The note parameter must be a dict with at least 'content' key.
async def run_smart_note_agent(note: Dict[str, Any]) -> Dict[str, Any]:
    """
    Run the smart note team on the provided note dict (must include 'content').
    The note is wrapped as a user message and passed to the Team for LLM-based routing.
    Includes enhanced error handling and response validation.
    """
    import traceback
    import logging
    import json
    from pydantic import ValidationError
    
    logger = logging.getLogger(__name__)
    
    if not isinstance(note, dict) or "content" not in note:
        return {"success": False, "error": "Note must be a dict with 'content'."}
    
    try:
        # Ensure note content is not empty
        if not note["content"].strip():
            return {"success": False, "error": "Note content cannot be empty."}
            
        # Wrap the note as a user message for the LLM with clear formatting instructions
        message = {
            "role": "user", 
            "content": f"""Please analyze this note and provide structured feedback:

{note['content']}

IMPORTANT: Your response MUST be valid JSON that matches the expected output format."""
        }
        
        # Run the team with explicit error handling
        result = smart_note_team.run(message, stream=False)
        
        # Extract content from result
        if hasattr(result, 'content'):
            agent_content = result.content
        else:
            agent_content = result
            
        # Handle different response formats
        if isinstance(agent_content, str):
            # Try to parse string as JSON if it's not already a dict
            try:
                # Extract JSON from the response, handling preamble text
                json_start = agent_content.find('{')
                json_end = agent_content.rfind('}')
                
                if json_start >= 0 and json_end > json_start:
                    # Extract just the JSON part
                    json_str = agent_content[json_start:json_end+1]
                    try:
                        agent_content = json.loads(json_str)
                        logger.info(f"Successfully extracted JSON from response with preamble")
                    except json.JSONDecodeError as e2:
                        logger.error(f"Failed to parse extracted JSON: {str(e2)}")
                        # Fall through to the next handler
                else:
                    # If no JSON-like structure found, create a fallback response
                    logger.warning(f"Agent returned non-JSON string: {agent_content[:100]}...")
                    return {
                        "success": True, 
                        "data": {
                            "rewritten_note": note["content"],
                            "error_message": "Agent response format error",
                            "original_response": agent_content[:500]  # Truncate long responses
                        }
                    }
            except json.JSONDecodeError as e:
                logger.error(f"JSON parse error: {str(e)} in response: {agent_content[:100]}...")
                return {
                    "success": False, 
                    "error": f"Failed to parse agent response as JSON: {str(e)}",
                    "data": {
                        "rewritten_note": note["content"],
                        "error_message": f"JSON parsing error: {str(e)}"
                    }
                }
        
        # If agent_content is a Pydantic model, convert to dict
        if hasattr(agent_content, 'model_dump'):
            agent_content = agent_content.model_dump()
            
        # Ensure required fields are present
        if isinstance(agent_content, dict) and "rewritten_note" not in agent_content:
            agent_content["rewritten_note"] = note["content"]
            logger.warning("Added missing required field 'rewritten_note' to response")
            
        return {"success": True, "data": agent_content}
        
    except ValidationError as ve:
        logger.error(f"Validation error: {str(ve)}")
        return {
            "success": False, 
            "error": f"Response validation failed: {str(ve)}",
            "data": {"rewritten_note": note["content"]}
        }
    except Exception as e:
        logger.error(f"Error in run_smart_note_agent: {str(e)}\n{traceback.format_exc()}")
        return {
            "success": False, 
            "error": str(e), 
            "trace": traceback.format_exc(),
            "data": {"rewritten_note": note["content"]}
        }
    