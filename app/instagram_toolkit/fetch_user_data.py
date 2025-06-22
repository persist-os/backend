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

        # Fetch user data from Instagram Graph API
        endpoint = "me"
        params = {
            "fields": "id,username,account_type,profile_picture_url,followers_count,follows_count,media_count",
        }
        
        user_data = await fetch_ig_data(endpoint, params, access_token)
        
        # Handle case where profile_picture_url might not be returned by Instagram
        if isinstance(user_data, dict) and "profile_picture_url" not in user_data:
            logger.info(f"profile_picture_url not returned by Instagram API for user {user_data.get('username', 'unknown')}")
            # Don't add a default value - let it be missing and handled as optional by Convex
        
        logger.info(f"Successfully fetched user data from Instagram API: {user_data}")
        return user_data
            
    except Exception as e:
        logger.error(f"Error fetching user data: {str(e)}")
        return {"error": f"Error fetching user data: {str(e)}"}