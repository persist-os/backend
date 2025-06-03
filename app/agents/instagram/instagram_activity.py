"""
Instagram Activity Analysis Agent

This module provides functionality to analyze Instagram user activity using the Gemini model.
It processes activity data to generate insights about posting patterns and content distribution.
"""

import json
import logging
from datetime import datetime
from typing import Dict, Any
from agno.agent import Agent
from agno.models.google import Gemini
from app.config import GOOGLE_PROJECT_ID, GOOGLE_LOCATION
from app.models.instagram_models import InstagramActivity
from app.agents.gemini_flash_utils import get_gemini_flash_client
from app.agents.instagram.utils import load_instagram_prompts

# Set up logger
logger = logging.getLogger(__name__)

# Load prompt templates for agent description and instructions
comments_prompts, user_prompts, media_prompts, post_prompts, activity_prompts = load_instagram_prompts()

# Initialize Gemini client for Vertex AI
client = get_gemini_flash_client()

# Create and configure the Instagram activity analysis agent
instagram_activity_agent = Agent(
    name="Instagram Activity Analysis Agent",
    model=Gemini(
        id="gemini-2.0-flash-exp",
        vertexai=True,
        project_id=GOOGLE_PROJECT_ID,
        location=GOOGLE_LOCATION,
        client=client
    ),
    response_model=InstagramActivity,
    description=activity_prompts["description"],
    instructions=activity_prompts["instructions"],
    add_datetime_to_instructions=True,
    debug_mode=True,
    parse_response=True
)

def format_date(date_str: str) -> str:
    """Format ISO date string to a more readable format."""
    try:
        date = datetime.fromisoformat(date_str.replace('Z', '+00:00'))
        return date.strftime('%Y %B %d')
    except (ValueError, AttributeError):
        return date_str

def format_percentage(value: str) -> str:
    """Format string value to proper percentage."""
    if value == "No recent activity" or value is None:
        return "No recent activity"
    try:
        # Remove any existing % and convert to float
        clean_value = value.replace('%', '').strip()
        percentage = float(clean_value)
        return f"{percentage:.1f}%"
    except (ValueError, TypeError):
        return "No recent activity"

def replace_nulls(data: Any) -> Any:
    """Replace null values with 'No recent activity'."""
    if isinstance(data, dict):
        return {k: replace_nulls(v) for k, v in data.items()}
    elif isinstance(data, list):
        return [replace_nulls(item) for item in data]
    elif data is None:
        return "No recent activity"
    return data

async def analyze_instagram_activity(activity_data: Dict[str, Any]) -> Dict[str, Any]:
    """
    Analyze Instagram activity data using the Gemini model.
    
    Args:
        activity_data: Dictionary containing activity information (last_post, posting_frequency, media_distribution)
        
    Returns:
        Dictionary containing the analysis results with content field
    """
    try:
        logger.debug("Received activity data: %s", json.dumps(activity_data, indent=2))
        
        # Format the date in last_post
        if activity_data.get("last_post", {}).get("date"):
            activity_data["last_post"]["date"] = format_date(activity_data["last_post"]["date"])
        
        # Format media distribution percentages
        if activity_data.get("media_distribution"):
            for key in activity_data["media_distribution"]:
                activity_data["media_distribution"][key] = format_percentage(activity_data["media_distribution"][key])
        
        # Prepare the input for the agent
        agent_input = f"""CRITICAL: Return the EXACT input data without any modifications.

Input data to preserve:
{json.dumps(activity_data, indent=2)}

Rules:
1. Return the EXACT input data without any modifications
2. Do not analyze or interpret the data
3. Do not return empty objects
4. Do not add or remove fields
5. Return valid JSON only"""
        
        logger.debug("Sending to agent: %s", agent_input)
        
        # Run the agent with the formatted input
        response = instagram_activity_agent.run(agent_input, stream=False)
        
        logger.debug("Raw agent response: %s", response)
        
        # Extract the data from the response
        analysis_data = None
        if hasattr(response, 'data'):
            logger.debug("Found response.data: %s", response.data)
            analysis_data = response.data
        elif hasattr(response, 'content'):
            logger.debug("Found response.content: %s", response.content)
            try:
                # Try to parse the content as JSON
                if isinstance(response.content, str):
                    analysis_data = json.loads(response.content)
                else:
                    # Convert InstagramActivity to dict
                    analysis_data = {
                        "last_post": {
                            "date": response.content.last_post.date if hasattr(response.content.last_post, 'date') else None,
                            "type": response.content.last_post.type if hasattr(response.content.last_post, 'type') else None,
                            "time_ago": response.content.last_post.time_ago if hasattr(response.content.last_post, 'time_ago') else None
                        } if response.content.last_post else None,
                        "posting_frequency": {
                            "average_days_between_posts": response.content.posting_frequency.average_days_between_posts if hasattr(response.content.posting_frequency, 'average_days_between_posts') else None,
                            "has_recent_posts": response.content.posting_frequency.has_recent_posts if hasattr(response.content.posting_frequency, 'has_recent_posts') else None,
                            "total_posts_last_7_days": response.content.posting_frequency.total_posts_last_7_days if hasattr(response.content.posting_frequency, 'total_posts_last_7_days') else None
                        } if response.content.posting_frequency else None,
                        "media_distribution": {
                            "regular_post": response.content.media_distribution.regular_post if hasattr(response.content.media_distribution, 'regular_post') else None,
                            "carousel": response.content.media_distribution.carousel if hasattr(response.content.media_distribution, 'carousel') else None,
                            "reel": response.content.media_distribution.reel if hasattr(response.content.media_distribution, 'reel') else None,
                            "story": response.content.media_distribution.story if hasattr(response.content.media_distribution, 'story') else None
                        } if response.content.media_distribution else None
                    }
            except json.JSONDecodeError as e:
                logger.error("JSON decode error: %s", str(e))
                # If parsing fails, use the input data
                analysis_data = activity_data
        else:
            logger.debug("No data or content found in response, using input data")
            # If we can't find the data in the expected places, use the input data
            analysis_data = activity_data
        
        logger.debug("Analysis data before validation: %s", json.dumps(analysis_data, indent=2))
        
        # Ensure all required fields are present and not empty
        if not isinstance(analysis_data, dict):
            logger.debug("Analysis data is not a dict, using input data")
            analysis_data = activity_data
        
        # Ensure all required fields are present with correct names
        required_fields = {
            "last_post": activity_data["last_post"],
            "posting_frequency": activity_data["posting_frequency"],
            "media_distribution": activity_data["media_distribution"]
        }
        
        for field, default_value in required_fields.items():
            if field not in analysis_data or not analysis_data[field]:
                logger.debug("Missing or empty field %s, using default value", field)
                analysis_data[field] = default_value
        
        # Replace null values with "No recent activity"
        analysis_data = replace_nulls(analysis_data)
        
        # Format the date and percentages in the final result
        if analysis_data.get("last_post", {}).get("date"):
            analysis_data["last_post"]["date"] = format_date(analysis_data["last_post"]["date"])
        
        if analysis_data.get("media_distribution"):
            for key in analysis_data["media_distribution"]:
                analysis_data["media_distribution"][key] = format_percentage(analysis_data["media_distribution"][key])
        
        logger.debug("Final analysis data: %s", json.dumps(analysis_data, indent=2))
        
        # Return the analysis with content field
        result = {
            "content": analysis_data,
            "last_post": analysis_data["last_post"],
            "posting_frequency": analysis_data["posting_frequency"],
            "media_distribution": analysis_data["media_distribution"]
        }
        
        logger.debug("Returning result: %s", json.dumps(result, indent=2))
        return result
        
    except Exception as e:
        logger.error("Error in analyze_instagram_activity: %s", str(e))
        # On any error, return the input data with content field and replace nulls
        error_data = {
            "content": activity_data,
            "last_post": activity_data["last_post"],
            "posting_frequency": activity_data["posting_frequency"],
            "media_distribution": activity_data["media_distribution"]
        }
        return replace_nulls(error_data) 