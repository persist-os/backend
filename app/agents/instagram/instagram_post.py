"""
Instagram Post Analysis Agent

This module provides functionality to analyze Instagram posts using the Gemini model.
It processes post data and metrics to generate insights about the post's performance.
"""

import json
from typing import Dict, Any, Optional
from agno.agent import Agent
from agno.models.google import Gemini
from app.config import GOOGLE_PROJECT_ID, GOOGLE_LOCATION
from app.models.instagram import MediaDataAnalysis
from app.agents.gemini_flash_utils import get_gemini_flash_client
from app.agents.instagram.utils import load_instagram_prompts

# Load prompt templates for agent description and instructions
_, _, media_prompts = load_instagram_prompts()

# Initialize Gemini client for Vertex AI
client = get_gemini_flash_client()

# Create and configure the Instagram post analysis agent
instagram_post_agent = Agent(
    name="Instagram Post Analysis Agent",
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

async def analyze_instagram_post(post_data: Dict[str, Any], metrics: Dict[str, Any]) -> MediaDataAnalysis:
    """
    Analyze an Instagram post using the Gemini model.
    
    Args:
        post_data: Dictionary containing post information (caption, media_type, etc.)
        metrics: Dictionary containing post metrics (likes, comments, reach, etc.)
        
    Returns:
        MediaDataAnalysis: Analysis of the Instagram post
    """
    # Prepare the context for the agent
    context = {
        "post": post_data,
        "metrics": metrics
    }
    
    # Run the agent with the context
    analysis = await instagram_post_agent.run(context=context)
    
    return analysis
