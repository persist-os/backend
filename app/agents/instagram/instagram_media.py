"""
Instagram Media Analysis Agent

This module provides functionality to analyze Instagram media content.
"""

import json
from agno.agent import Agent
from agno.models.google import Gemini
from app.config import GOOGLE_PROJECT_ID, GOOGLE_LOCATION
from app.models.instagram_models import MediaDataAnalysis
from app.agents.gemini_flash_utils import get_gemini_flash_client
from app.utility.util_functions import load_prompts

# Load prompt templates for agent description and instructions
media_prompts = load_prompts("instagram_media")

# Initialize Gemini client for Vertex AI
client = get_gemini_flash_client()

# Create and configure the Instagram media analysis agent
instagram_media_agent = Agent(
    name="Instagram Media Analysis Agent",
    model=Gemini(
        id="gemini-2.0-flash-exp",
        vertexai=True,
        project_id=GOOGLE_PROJECT_ID,
        location=GOOGLE_LOCATION,
        client=client
    ),
    response_model=MediaDataAnalysis,
    description=media_prompts["description"],
    instructions=media_prompts["instructions"],
    add_datetime_to_instructions=True,
    debug_mode=False,
    parse_response=True
)