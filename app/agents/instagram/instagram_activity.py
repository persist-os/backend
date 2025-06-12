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

def validate_activity_data(data: Dict[str, Any]) -> Dict[str, Any]:
    """Validate and ensure all required fields are present in the activity data."""
    validated_data = {
        "last_post": data.get("last_post", {
            "date": "No recent posts",
            "type": "N/A",
            "time_ago": "N/A"
        }),
        "posting_frequency": data.get("posting_frequency", {
            "has_recent_posts": False,
            "average_days_between_posts": "0",
            "total_posts_last_7_days": "0"
        }),
        # Preserve the original media distribution data
        "media_distribution": data.get("media_distribution", {
            "regular_post": "0%",
            "carousel": "0%",
            "reel": "0%",
            "story": "0%"
        })
    }
    
    # Format the date in last_post if it exists
    if validated_data["last_post"].get("date"):
        validated_data["last_post"]["date"] = format_date(validated_data["last_post"]["date"])
    
    # Only validate and update media_distribution if it's not already in percentage format
    if validated_data["media_distribution"]:
        for key in validated_data["media_distribution"]:
            if validated_data["media_distribution"][key] == "No recent activity":
                validated_data["media_distribution"][key] = "0%"
    
    return validated_data

async def analyze_instagram_activity(activity_data: Dict[str, Any]) -> Dict[str, Any]:
    """Analyze Instagram activity data and return insights."""
    logger.debug(f"Received activity data: {json.dumps(activity_data, indent=2)}")
    
    # Validate the data while preserving media distribution
    validated_data = validate_activity_data(activity_data)
    logger.debug(f"Validated activity data: {json.dumps(validated_data, indent=2)}")
    
    # Return the analysis with data only under content key
    return {
        "content": validated_data
    } 