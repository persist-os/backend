"""
⚠️ DEPRECATED: PERSONA CONVEX API - SCHEDULED FOR REMOVAL

This entire persona Convex API has been deprecated and replaced by the crystal system.
These functions are kept for backwards compatibility only and will be removed in a future version.

TODO: Remove this entire file after confirming no active usage
TODO: Migrate any remaining persona Convex operations to crystal system
TODO: Update all imports to use crystal Convex functions instead

@deprecated Use crystal system Convex API instead
"""

from .base import call_convex_api
from typing import Union, List, Optional

async def create_persona_convex(
    user_id: str,
    current_name: str,
    current_description: str,
    experience_level: str,
    content_formats: List[str],
    content_tone: str,
    content_voice: str,
    content_pillars: List[str],
    unique_value: str,
    future_name: str,
    future_description: str,
    goals: List[str],
    desired_impact: str,
    primary_topics: List[str],
    secondary_topics: List[str],
    tone_descriptors: List[str],
    style_descriptors: List[str],
    audience_type: str,
    engagement_style: List[str],
) -> dict:
    """
    Create a new persona for a user by calling the Convex HTTP API.

    Args:
        user_id (str): The user ID
        current_name (str): Current persona name
        current_description (str): Current persona description
        experience_level (str): Experience level
        content_formats (list[str]): List of content formats
        content_tone (str): Content tone
        content_voice (str): Content voice
        content_pillars (list[str]): List of content pillars
        unique_value (str): Unique value proposition
        future_name (str): Future persona name
        future_description (str): Future persona description
        goals (list[str]): List of goals
        desired_impact (str): Desired impact
        primary_topics (list[str]): List of primary topics
        secondary_topics (list[str]): List of secondary topics
        tone_descriptors (list[str]): List of tone descriptors
        style_descriptors (list[str]): List of style descriptors
        audience_type (str): Audience type
        engagement_style (list[str]): List of engagement styles

    Returns:
        dict: API response
    """
    path = f"api/users/{user_id}/personas"
    payload = {
        "current_name": current_name,
        "current_description": current_description,
        "experience_level": experience_level,
        "content_formats": content_formats,
        "content_tone": content_tone,
        "content_voice": content_voice,
        "content_pillars": content_pillars,
        "unique_value": unique_value,
        "future_name": future_name,
        "future_description": future_description,
        "goals": goals,
        "desired_impact": desired_impact,
        "primary_topics": primary_topics,
        "secondary_topics": secondary_topics,
        "tone_descriptors": tone_descriptors,
        "style_descriptors": style_descriptors,
        "audience_type": audience_type,
        "engagement_style": engagement_style,
    }
    return await call_convex_api(path, method="POST", args=payload)

async def get_persona_convex(user_id: str) -> Optional[dict]:
    """
    Fetch the active persona for a user from Convex via the HTTP API.
    Args:
        user_id (str): The user ID
    Returns:
        dict | None: The active persona object, or None if not found
    """
    path = f"api/users/{user_id}/personas"
    response = await call_convex_api(path, method="GET")
    # The endpoint returns the persona object directly or null
    if response and response.get("success", True):
        data = response.get("data") if "data" in response else response
        if data and isinstance(data, dict):
            return data
        if data and isinstance(data, list) and len(data) > 0:
            return data[0]
        if data:
            return data
        # If the endpoint returns the persona directly
        if isinstance(response, dict) and response.get("current_name"):
            return response
    return None
