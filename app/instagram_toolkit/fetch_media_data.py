from typing import Dict, Any
from app.instagram_toolkit.fetch_ig_data import fetch_ig_data

async def fetch_media_data() -> Dict[str, Any]:
    """Fetch media data from Instagram Graph API using a long-lived access token."""
    endpoint = "me/media"
    params = {
        "fields": "id,caption,media_type,media_url,permalink,thumbnail_url,username",
    }
    return await fetch_ig_data(endpoint, params)