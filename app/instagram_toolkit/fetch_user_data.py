from typing import Dict, Any
import httpx
import os
import logging
from app.instagram_toolkit.fetch_ig_data import fetch_ig_data

logger = logging.getLogger(__name__)

async def fetch_user_data(access_token: str) -> Dict[str, Any]:
    """
    Fetch user data from Instagram Graph API using the provided access token.
    Args:
        access_token: The Instagram access token to use for the API call
    Returns:
        Dictionary containing user profile data
    """
    try:
        if not access_token:
            logger.error("No access token provided to fetch_user_data")
            return {"error": "No access token provided"}

        # Fetch user data from Instagram Graph API with expanded fields
        endpoint = "me"
        params = {
            "fields": "id,username,account_type,profile_picture_url,media_count,name,followers_count,follows_count,biography,website",
        }
        
        user_data = await fetch_ig_data(endpoint, params, access_token)
        
        # Handle case where optional fields might not be returned by Instagram
        optional_fields = ["profile_picture_url", "name", "biography", "website"]
        for field in optional_fields:
            if isinstance(user_data, dict) and field not in user_data:
                logger.info(f"{field} not returned by Instagram API for user {user_data.get('username', 'unknown')}")
                # Don't add a default value - let it be missing and handled as optional by Convex
        
        logger.info(f"[fetch_user_data.py] Successfully fetched user data from Instagram API.")
        return user_data
            
    except Exception as e:
        logger.error(f"Error fetching user data: {str(e)}")
        return {"error": f"Error fetching user data: {str(e)}"}
