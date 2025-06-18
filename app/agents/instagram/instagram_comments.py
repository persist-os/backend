"""
Instagram Comments Analysis Agent

This module provides functionality to analyze Instagram comments.
"""

import json
import string
from agno.agent import Agent
from agno.models.google import Gemini
from app.config import GOOGLE_PROJECT_ID, GOOGLE_LOCATION
from app.models.instagram_models import CommentAnalysis
from app.agents.gemini_flash_utils import get_gemini_flash_client
from app.utility.util_functions import load_prompts

# Load prompt templates for agent description and instructions
comments_prompts = load_prompts("instagram_comments")

# Initialize Gemini client for Vertex AI
client = get_gemini_flash_client()

# Create and configure the Instagram comments analysis agent
instagram_comments_agent = Agent(
    name="Instagram Comments Analysis Agent",
    model=Gemini(
        id="gemini-2.0-flash-exp",
        vertexai=True,
        project_id=GOOGLE_PROJECT_ID,
        location=GOOGLE_LOCATION,
        client=client
    ),
    response_model=CommentAnalysis,
    description=comments_prompts["description"],
    instructions=comments_prompts["instructions"],
    add_datetime_to_instructions=True,
    debug_mode=False,
    parse_response=True
)
