"""
Instagram User Analysis Agent

This module provides functionality to analyze Instagram user profiles and their content.
"""

import json
import string
from agno.agent import Agent
from agno.models.google import Gemini
from app.config import GOOGLE_PROJECT_ID, GOOGLE_LOCATION
from app.models.instagram_models import UserDataAnalysis as UserAnalysis
from app.agents.gemini_flash_utils import get_gemini_flash_client
from app.utility.util_functions import load_prompts

# Load prompt templates for agent description and instructions
user_prompts = load_prompts("instagram_user")

# Initialize Gemini client for Vertex AI
client = get_gemini_flash_client()

# Create and configure the Instagram user analysis agent
instagram_user_agent = Agent(
    name="Instagram User Analysis Agent",
    model=Gemini(
        id="gemini-2.0-flash-exp",
        vertexai=True,
        project_id=GOOGLE_PROJECT_ID,
        location=GOOGLE_LOCATION,
        client=client
    ),
    response_model=UserAnalysis,
    description=user_prompts["description"],
    instructions=user_prompts["instructions"],
    add_datetime_to_instructions=True,
    debug_mode=False,
    parse_response=True
)
