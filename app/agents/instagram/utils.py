"""
Instagram Agents Utils

This module contains utility functions for Instagram agents.
"""

import json
import logging
from datetime import datetime
from typing import Dict, Any, List, Optional
from agno.agent import Agent
from agno.models.google import Gemini
from app.config import GOOGLE_PROJECT_ID, GOOGLE_LOCATION
from app.agents.gemini_flash_utils import get_gemini_flash_client
from app.utility.util_functions import load_prompts
from app.models.instagram_models import BatchAnalysisResponse, InsightCardData, RelatedItem

# Initialize Gemini client
client = get_gemini_flash_client()

# Set up logger
logger = logging.getLogger(__name__)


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


def log_activity_data(activity_data: Dict[str, Any], stage: str = "Received"):
    """Log activity data for debugging."""
    logger.debug(f"{stage} activity data: {activity_data}")


def create_fallback_insight(analyses_count: int) -> InsightCardData:
    """
    Create a fallback insight when parsing fails.
    
    Args:
        analyses_count: Number of analyses that were processed
        
    Returns:
        InsightCardData: A fallback insight
    """
    return InsightCardData(
        platform="instagram",
        title="Content Analysis Complete",
        impact="Impact: medium",
        highlightColor="bg-heycontent-light-yellow",
        whyNow=["Analysis of your Instagram content has been completed"],
        actionSteps=["Review the individual post analyses for specific recommendations"],
        expectedOutcome="Better understanding of your content performance",
        outcomeColor="bg-heycontent-light-green",
        sourceDetails=["Based on analysis of your Instagram posts"],
        relatedItems=[RelatedItem(label="Posts Analyzed", value=str(analyses_count))]
    )


def parse_insight_data(insight_data: Dict[str, Any]) -> InsightCardData:
    """
    Parse a single insight data dictionary into an InsightCardData object.
    
    Args:
        insight_data: Dictionary containing insight data
        
    Returns:
        InsightCardData: Parsed insight data
    """
    # Ensure all required fields are present
    insight_data.setdefault('platform', 'instagram')
    insight_data.setdefault('highlightColor', 'bg-heycontent-light-yellow')
    insight_data.setdefault('outcomeColor', 'bg-heycontent-light-green')
    insight_data.setdefault('relatedItems', [])
    insight_data.setdefault('whyNow', [])
    insight_data.setdefault('actionSteps', [])
    insight_data.setdefault('sourceDetails', [])
    insight_data.setdefault('expectedOutcome', 'Improved content performance and engagement')
    
    # Convert relatedItems to RelatedItem objects
    related_items = []
    for item in insight_data.get('relatedItems', []):
        if isinstance(item, dict):
            related_items.append(RelatedItem(
                label=item.get('label', ''),
                value=item.get('value', '')
            ))
    
    return InsightCardData(
        platform=insight_data.get('platform', 'instagram'),
        title=insight_data.get('title', 'Content Insight'),
        impact=insight_data.get('impact', 'Impact: medium'),
        highlightColor=insight_data.get('highlightColor', 'bg-heycontent-light-yellow'),
        whyNow=insight_data.get('whyNow', []),
        actionSteps=insight_data.get('actionSteps', []),
        expectedOutcome=insight_data.get('expectedOutcome', 'Improved content performance and engagement'),
        outcomeColor=insight_data.get('outcomeColor', 'bg-heycontent-light-green'),
        sourceDetails=insight_data.get('sourceDetails', []),
        relatedItems=related_items
    )


def format_insights_for_display(insights: BatchAnalysisResponse) -> List[Dict[str, Any]]:
    """
    Format insights for display as a direct array (frontend standard format).
    
    Args:
        insights: BatchAnalysisResponse containing the insights
        
    Returns:
        List of insights ready for UI display (direct array format)
    """
    return [
        {
            "platform": insight.platform,
            "title": insight.title,
            "impact": insight.impact,
            "highlightColor": insight.highlightColor,
            "whyNow": insight.whyNow,
            "actionSteps": insight.actionSteps,
            "expectedOutcome": insight.expectedOutcome,
            "outcomeColor": insight.outcomeColor,
            "sourceDetails": insight.sourceDetails,
            "relatedItems": [{"label": item.label, "value": item.value} for item in insight.relatedItems]
        }
        for insight in insights.insights
    ] 