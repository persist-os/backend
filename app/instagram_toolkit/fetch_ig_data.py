import httpx
from typing import Dict, Any
import os

INSTAGRAM_API_BASE = "https://graph.instagram.com"

async def fetch_ig_data(endpoint: str, params: Dict[str, Any]) -> Dict[str, Any]:
    """Fetch data from Instagram Graph API using a long-lived access token."""
    access_token = os.environ.get("INSTAGRAM_ACCESS_TOKEN")
    if not access_token:
        raise RuntimeError("INSTAGRAM_ACCESS_TOKEN not set in .env file!")
    params["access_token"] = access_token
    async with httpx.AsyncClient() as client:
        response = await client.get(f"{INSTAGRAM_API_BASE}/{endpoint}", params=params)
        response.raise_for_status()
        return response.json()