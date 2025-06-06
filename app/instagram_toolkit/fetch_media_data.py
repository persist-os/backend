from typing import Dict, Any
from app.instagram_toolkit.fetch_ig_data import fetch_ig_data

async def fetch_media_data(access_token: str) -> Dict[str, Any]:
    """
    Fetch media data from Instagram Graph API using the provided access token.
    Args:
        access_token: The user's Instagram access token
    Returns:
        Dictionary containing media data including timestamps
    """
    endpoint = "me/media"
    params = {
        "fields": "id,caption,media_type,media_url,permalink,thumbnail_url,timestamp,username,like_count,comments_count,children{media_type,media_url,thumbnail_url}",
    }
    return await fetch_ig_data(endpoint, params, access_token)