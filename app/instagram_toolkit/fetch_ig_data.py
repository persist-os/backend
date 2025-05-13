import httpx
from typing import Dict, Any
import os

INSTAGRAM_API_BASE = "https://graph.instagram.com"

async def fetch_ig_data(endpoint: str, params: Dict[str, Any], access_token: str) -> Dict[str, Any]:
    """
    Fetch data from Instagram Graph API using the provided access token.
    Args:
        endpoint: Instagram Graph API endpoint (e.g., 'me', 'me/media')
        params: Query parameters for the API call
        access_token: The user's Instagram access token
    Returns:
        The JSON response from the API as a dictionary.
    """
    if not access_token:
        raise RuntimeError("Access token must be provided to fetch_ig_data!")
    params["access_token"] = access_token
    async with httpx.AsyncClient() as client:
        response = await client.get(f"{INSTAGRAM_API_BASE}/{endpoint}", params=params)
        response.raise_for_status()
        return response.json()