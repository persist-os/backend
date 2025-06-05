"""
Instagram Post Analysis Agent

This module provides functionality to analyze Instagram posts using the Gemini model.
It processes post data and metrics to generate insights about the post's performance.
"""

import json
import string
from typing import Dict, Any, Optional
from agno.agent import Agent
from agno.models.google import Gemini
from app.config import GOOGLE_PROJECT_ID, GOOGLE_LOCATION
from app.models.instagram_models import MediaDataAnalysis
from app.agents.gemini_flash_utils import get_gemini_flash_client
from app.agents.instagram.utils import load_instagram_prompts

# Load prompt templates for agent description and instructions
comments_prompts, user_prompts, media_prompts, post_prompts, activity_prompts = load_instagram_prompts()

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
    description=post_prompts["description"],
    instructions=post_prompts["instructions"],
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
    # Prepare the input for the agent
    agent_input = f"""Analyze this Instagram post and provide insights in a clear, structured format.

Post Data: {json.dumps(post_data, indent=2)}
Metrics: {json.dumps(metrics, indent=2)}

Please provide your analysis in JSON format with these sections:
1. Content Themes (list of themes)
2. Engagement Patterns (object with patterns and descriptions)
3. Key Messages and Hashtags (list of phrases and hashtags)
4. Summary (overall analysis)

Format the response as a clean JSON object without markdown formatting."""
    
    # Run the agent with the formatted input (synchronous call)
    response = instagram_post_agent.run(agent_input, stream=False)
    
    # Extract just the data we need from the response
    if hasattr(response, 'data'):
        return response.data
    elif hasattr(response, 'content'):
        return response.content
    else:
        # If we can't find the data in the expected places, return the response as is
        # but first convert it to a dict to remove any non-serializable objects
        return MediaDataAnalysis(
            content_type="unknown",
            engagement_metrics={},
            performance_insights=[],
            recommendations=[],
            summary=str(response)
        )
