import logging
from typing import Dict, Any, Optional, List
import httpx
from app.instagram_toolkit.fetch_user_data import fetch_user_data
from app.instagram_toolkit.fetch_media_data import fetch_media_data
import os

logger = logging.getLogger(__name__)

async def fetch_instagram_profile(credentials: Dict[str, Any]) -> Dict[str, Any]:
    """
    Fetches Instagram profile data using the provided credentials.
    
    Args:
        credentials: Dictionary containing Instagram access_token and other auth data
        
    Returns:
        Dictionary containing user profile data
    """
    try:
        if "access_token" not in credentials:
            raise ValueError("Missing required access_token in credentials")
        
        # Use the access token for API calls
        access_token = credentials["access_token"]
        
        # Fetch user data (profile information)
        user_data = await fetch_user_data(access_token)
        
        logger.info(f"Successfully fetched Instagram profile for user ID: {user_data.get('id')}")
        return user_data
        
    except Exception as e:
        logger.error(f"Error fetching Instagram profile: {str(e)}")
        raise 


async def fetch_instagram_profile_and_media(credentials: Dict[str, Any]) -> Dict[str, Any]:
    """
    Fetches Instagram profile data and media using the provided credentials.
    
    Args:
        credentials: Dictionary containing Instagram access_token and other auth data
        
    Returns:
        Dictionary containing user profile data and media posts
    """
    try:
        if "access_token" not in credentials:
            raise ValueError("Missing required access_token in credentials")
        
        # Use the access token for API calls
        access_token = credentials["access_token"]
        
        # Fetch user data (profile information)
        user_data = await fetch_user_data(access_token)
        
        # Fetch media data (posts)
        media_data = await fetch_media_data(access_token)
        
        # Combine into a single response
        profile_data = {
            "user": user_data,
            "media": media_data
        }
        
        logger.info(f"Successfully fetched Instagram profile for user ID: {user_data.get('id')}")
        return profile_data
        
    except Exception as e:
        logger.error(f"Error fetching Instagram profile: {str(e)}")
        raise 