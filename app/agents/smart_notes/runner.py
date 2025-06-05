"""
Smart Note Agent orchestration and pipeline logic.

Coordinates the full analysis workflow, including data fetching, agent execution, response parsing, 
and result storage for Smart Note analysis using the 7-agent architecture.
"""
import time
import json
import traceback
import logging
from typing import Dict, Any, Optional
from agno.team import Team
from agno.models.google import Gemini
from app.config import GOOGLE_PROJECT_ID, GOOGLE_LOCATION
from app.agents.gemini_flash_utils import get_gemini_flash_client
from app.agents.chat_engine.user_info_fetcher import get_user_info, format_user_info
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
    share_member_interactions=True,
)

# The note parameter must be a dict with at least 'content' key.
async def run_smart_note_agent(note: Dict[str, Any], user_id: Optional[str] = None) -> Dict[str, Any]:
    """
    Run the smart note team on the provided note dict (must include 'content').
    The note is wrapped as a user message and passed to the Team for LLM-based routing.
    Returns markdown-formatted analysis from the selected agent.
    
    Args:
        note: Dictionary containing note content and metadata
        user_id: Optional user ID for persona context
    """
    # Logger already imported at module level
    
    logger = logging.getLogger(__name__)
    
    if not isinstance(note, dict) or "content" not in note:
        return {"success": False, "error": "Note must be a dict with 'content'."}
    
    try:
        # Ensure note content is not empty
        if not note["content"].strip():
            return {"success": False, "error": "Note content cannot be empty."}
        
        # Prepare the base message content
        base_message = f"""Please analyze this note and provide structured feedback:

{note['content']}"""
        
        # Add persona context if user_id is provided
        message_content = base_message
        if user_id:
            try:
                user_info = await get_user_info(user_id)
                if user_info:
                    message_content = format_user_info(base_message, user_info)
                    logger.info(f"Added persona context for user {user_id}")
            except Exception as e:
                logger.warning(f"Failed to fetch persona context for user {user_id}: {str(e)}")
                # Continue without persona context
        
        # Wrap the note as a user message for the LLM
        message = {
            "role": "user", 
            "content": message_content
        }
        
        # Run the team with explicit error handling
        result = smart_note_team.run(message, stream=False)
        
        # Extract content from result
        if hasattr(result, 'content'):
            agent_content = result.content
        else:
            agent_content = result
            
        # Handle the response - we expect markdown content
        if isinstance(agent_content, str):
            # Clean up any potential preamble text
            markdown_start = agent_content.find('#')
            if markdown_start > 0:
                agent_content = agent_content[markdown_start:]
                logger.info("Cleaned up preamble text from markdown response")
            
            # Return the markdown content directly
            return {
                "success": True, 
                "data": {
                    "markdown_content": agent_content,
                    "original_note": note["content"]
                }
            }
        else:
            # If we somehow got a non-string response, convert it
            logger.warning(f"Unexpected non-string response type: {type(agent_content)}")
            return {
                "success": True, 
                "data": {
                    "markdown_content": str(agent_content),
                    "original_note": note["content"]
                }
            }
            
    except Exception as e:
        logger.error(f"Error in run_smart_note_agent: {str(e)}\n{traceback.format_exc()}")
        return {
            "success": False, 
            "error": str(e), 
            "trace": traceback.format_exc(),
            "data": {
                "original_note": note["content"]
            }
        }
    