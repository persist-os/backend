from typing import Dict, Any
from app.instagram_toolkit.fetch_ig_data import fetch_ig_data

async def fetch_comments_for_media(media_id: str) -> Dict[str, Any]:
    """Fetch comments for a given media ID from Instagram Graph API."""
    endpoint = f"{media_id}/comments"
    params = {
        "fields": "id,text,username,timestamp,replies{id,text,username,timestamp}",
    }
    data = await fetch_ig_data(endpoint, params)
    return data.get("data", [])