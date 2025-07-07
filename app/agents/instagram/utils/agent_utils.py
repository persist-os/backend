"""
Instagram Agent Utilities

This module contains shared utilities for Instagram agents including
agent creation and response parsing.
"""

import json
from typing import Dict, Any, Optional
from agno.agent import Agent
from agno.models.google import Gemini
from app.config import GOOGLE_PROJECT_ID, GOOGLE_LOCATION
from app.agents.gemini_flash_utils import get_gemini_flash_client
from app.utility.util_functions import load_prompts

# Initialize Gemini client
client = get_gemini_flash_client()


def create_instagram_agent(
    name: str,
    prompt_key: str,
    response_model: Optional[Any] = None,
    parse_response: bool = True,
    debug_mode: bool = False
) -> Agent:
    """
    Create and configure an Instagram agent with common settings.
    
    Args:
        name: Agent name
        prompt_key: Key for loading prompts
        response_model: Optional response model
        parse_response: Whether to parse response
        debug_mode: Whether to enable debug mode
        
    Returns:
        Agent: Configured agent
    """
    # Load prompts
    prompts = load_prompts(prompt_key)
    
    # Create the agent
    agent_config = {
        "name": name,
        "model": Gemini(
            id="gemini-2.5-flash",
            vertexai=True,
            project_id=GOOGLE_PROJECT_ID,
            location=GOOGLE_LOCATION,
            client=client
        ),
        "description": prompts["description"],
        "instructions": prompts["instructions"],
        "parse_response": parse_response,
        "debug_mode": debug_mode
    }
    
    if response_model:
        agent_config["response_model"] = response_model
    
    return Agent(**agent_config)


def clean_response_data(data: Dict[str, Any]) -> Dict[str, Any]:
    """
    Clean response data by removing additionalProperties fields that cause validation errors.
    """
    if not isinstance(data, dict):
        return data
    
    cleaned = {}
    for key, value in data.items():
        # Skip additionalProperties fields
        if key == "additionalProperties":
            continue
        # Recursively clean nested dictionaries
        if isinstance(value, dict):
            cleaned[key] = clean_response_data(value)
        elif isinstance(value, list):
            cleaned[key] = [clean_response_data(item) if isinstance(item, dict) else item for item in value]
        else:
            cleaned[key] = value
    
    return cleaned


def extract_json_from_response(response_text: str) -> Dict[str, Any]:
    """
    Extract JSON from agent response text.
    
    Args:
        response_text: Raw response text from agent
        
    Returns:
        Dict: Parsed JSON data or empty dict if parsing fails
    """
    if not isinstance(response_text, str):
        return {}
    
    try:
        # Look for JSON in the response
        start_idx = response_text.find('{')
        end_idx = response_text.rfind('}') + 1
        if start_idx >= 0 and end_idx > start_idx:
            json_str = response_text[start_idx:end_idx]
            return json.loads(json_str)
        else:
            # If no JSON found, try parsing the whole string
            return json.loads(response_text)
    except json.JSONDecodeError:
        return {}


def get_agent_response_content(response: Any) -> str:
    """
    Extract content from agent response.
    
    Args:
        response: Agent response object
        
    Returns:
        str: Response content as string
    """
    if hasattr(response, 'content'):
        return response.content
    else:
        return str(response) 