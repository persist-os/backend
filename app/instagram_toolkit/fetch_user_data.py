from typing import Dict, Any
from app.instagram_toolkit.fetch_ig_data import fetch_ig_data

async def fetch_user_data(access_token: str) -> Dict[str, Any]:
    """
    Fetch user data from Instagram Graph API using the provided access token.
    Args:
        access_token: The user's Instagram access token
    Returns:
        Dictionary containing user profile data
    """
    endpoint = "me"
    params = {
        "fields": "id,username,account_type,profile_picture_url,followers_count,follows_count,media_count",
    }
    return await fetch_ig_data(endpoint, params, access_token)