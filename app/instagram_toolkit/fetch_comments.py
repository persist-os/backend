from typing import Dict, Any
from app.instagram_toolkit.fetch_ig_data import fetch_ig_data

async def fetch_comments_for_media(media_id: str, access_token: str) -> Dict[str, Any]:
    """
    Fetch comments for a given media ID from Instagram Graph API using the provided access token.
    Args:
        media_id: The ID of the media to fetch comments for
        access_token: The user's Instagram access token
    Returns:
        List of comments as dictionaries
    """
    endpoint = f"{media_id}/comments"
    params = {
        "fields": "id,text,username,timestamp,replies{id,text,username,timestamp}",
    }
    data = await fetch_ig_data(endpoint, params, access_token)
    return data.get("data", [])