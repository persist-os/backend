from typing import Dict, Any
from app.instagram_toolkit.fetch_ig_data import fetch_ig_data

async def fetch_user_data() -> Dict[str, Any]:
    """Fetch user data from Instagram Graph API using a long-lived access token."""
    endpoint = "me"
    params = {
        "fields": "id,username,account_type,profile_picture_url,followers_count,follows_count,media_count",
    }
    return await fetch_ig_data(endpoint, params)