from typing import Dict, Any
import httpx
import os
import logging
from app.instagram_toolkit.fetch_ig_data import fetch_ig_data

logger = logging.getLogger(__name__)

CONVEX_HTTP_URL = os.getenv("CONVEX_HTTP_URL")

async def fetch_user_data(user_id: str) -> Dict[str, Any]:
    """
    Fetch user data from Convex using user_id.
    Args:
        user_id: The user's ID to fetch data for
    Returns:
        Dictionary containing user profile data
    """
    try:
        # Get Instagram tokens from Convex HTTP endpoint
        async with httpx.AsyncClient() as client:
            response = await client.get(f"{CONVEX_HTTP_URL}/api/users/{user_id}/instagram/tokens")
            
            if response.status_code != 200:
                logger.error(f"Failed to fetch Instagram tokens from Convex: {response.status_code}")
                return {"error": f"Failed to fetch Instagram tokens: {response.status_code}"}
            
            token_data = response.json()
            if not token_data.get("success"):
                return {"error": "Failed to fetch Instagram tokens"}
            
            tokens = token_data.get("tokens", [])
            if not tokens or len(tokens) == 0:
                return {"error": "No Instagram tokens found"}
            
            access_token = tokens[0].get("accessToken")
            if not access_token:
                return {"error": "No access token found in token data"}
            
            # Set up the access token for downstream fetches
            os.environ["INSTAGRAM_ACCESS_TOKEN"] = access_token
            
            # Fetch user data from Instagram Graph API
            endpoint = "me"
            params = {
                "fields": "id,username,account_type,profile_picture_url,followers_count,follows_count,media_count",
            }
            
            user_data = await fetch_ig_data(endpoint, params, access_token)
            return user_data
            
    except Exception as e:
        logger.error(f"Error fetching user data: {str(e)}")
        return {"error": f"Error fetching user data: {str(e)}"}