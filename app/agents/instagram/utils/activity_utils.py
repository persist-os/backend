"""
Instagram Activity Utilities

This module contains utility functions for Instagram activity analysis.
"""

import logging
from datetime import datetime
from typing import Dict, Any

# Set up logger
logger = logging.getLogger(__name__)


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