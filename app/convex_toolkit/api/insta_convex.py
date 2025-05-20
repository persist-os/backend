import os
import time
from typing import Dict, Any, List, Optional
from app.config import CONVEX_HTTP_URL
from .base import format_api_response, call_convex_api

CONVEX_HTTP_URL = os.getenv("CONVEX_HTTP_URL")

def save_instagram_token(
    user_id: str,
    instagram_id: str,
    username: str,
    access_token: str,
    refresh_token: str,
) -> Dict[str, Any]:
    if not CONVEX_HTTP_URL:
        return format_api_response(False, error="CONVEX_HTTP_URL environment variable not set")

    # Prepare the arguments for the mutation
    args = {
        "userId": user_id,
        "instagramId": instagram_id,
        "username": username,
        "accessToken": access_token,
        "refreshToken": refresh_token,
    }

    try:
        # Call the Convex API using the generic function
        response = call_convex_api("api/saveInstagramToken", method="POST", args=args)

        # Return the response
        return response

    except Exception as e:
        error_msg = f"Error calling Convex API: {str(e)}"
        return format_api_response(False, error=error_msg)
    
def get_instagram_tokens(
    user_id: str,
) -> Dict[str, Any]:
    """
    Get Instagram tokens for a user.
    
    Args:
        user_id: Convex user ID
        
    Returns:
        Response containing the Instagram tokens if successful
    """
    if not CONVEX_HTTP_URL:
        return format_api_response(False, error="CONVEX_HTTP_URL environment variable not set")

    # Prepare the arguments for the query
    args = {
        "userId": user_id,
    }

    try:
        # Call the Convex API using the generic function
        response = call_convex_api(f"api/users/{user_id}/instagram/tokens", method="GET", args=args)

        # Return the response
        return response

    except Exception as e:
        error_msg = f"Error calling Convex API: {str(e)}"
        return format_api_response(False, error=error_msg)

def update_instagram_token(
    user_id: str,
    access_token: str,
    refresh_token: str,
    expires_at: int,
    scope: List[str],
) -> Dict[str, Any]:
    """
    Update Instagram token for a user.
    
    Args:
        user_id: Convex user ID
        access_token: New Instagram access token
        refresh_token: New Instagram refresh token
        expires_at: Token expiration timestamp
        scope: List of permission scopes
        
    Returns:
        Response from Convex
    """
    if not CONVEX_HTTP_URL:
        return format_api_response(False, error="CONVEX_HTTP_URL environment variable not set")

    # Prepare the arguments for the mutation
    args = {
        "userId": user_id,
        "accessToken": access_token,
        "refreshToken": refresh_token,
        "expiresAt": expires_at,
        "scope": scope,
    }

    try:
        # Call the Convex API using the generic function
        response = call_convex_api(f"api/users/{user_id}/instagram/token", method="POST", args=args)

        # Return the response
        return response

    except Exception as e:
        error_msg = f"Error calling Convex API: {str(e)}"
        return format_api_response(False, error=error_msg)
    
def store_instagram_profile_data(
    user_id: str,
    profile_id: str,
    username: str,
    full_name: Optional[str] = None,
    biography: Optional[str] = None,
    profile_picture: Optional[str] = None,
    statistics: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Store Instagram profile data in Convex database.

    Args:
        user_id: Convex user ID
        profile_id: Instagram profile ID
        username: Instagram username
        full_name: Instagram user's full name
        biography: Instagram user's bio
        profile_picture: URL to profile picture
        statistics: Account statistics
        
    Returns:
        Response from Convex
    """
    if not CONVEX_HTTP_URL:
        return format_api_response(False, error="CONVEX_HTTP_URL environment variable not set")

    # Prepare the arguments for the mutation
    args = {
        "userId": user_id,
        "profileId": profile_id,
        "username": username,
        "fullName": full_name,
        "biography": biography,
        "profilePicture": profile_picture,
        "statistics": statistics,
        "updatedAt": int(time.time() * 1000)
    }

    try:
        # Call the Convex API using the generic function
        response = call_convex_api(f"api/users/{user_id}/instagram/profile", method="POST", args=args)

        # Return the response
        return response

    except Exception as e:
        error_msg = f"Error calling Convex API: {str(e)}"
        return format_api_response(False, error=error_msg)
    
async def store_instagram_full_profile(
    user_id: str,
    profile: Dict[str, Any],
    posts: Optional[List[Dict[str, Any]]] = None,
    stories: Optional[List[Dict[str, Any]]] = None,
    reels: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """
    Store full Instagram profile data including posts, stories, and reels.

    Args:
        user_id: Convex user ID
        profile: Instagram profile data
        posts: List of Instagram posts
        stories: List of Instagram stories
        reels: List of Instagram reels
        
    Returns:
        Response from Convex
    """
    if not CONVEX_HTTP_URL:
        return format_api_response(False, error="CONVEX_HTTP_URL environment variable not set")

    if not profile or "id" not in profile:
        return format_api_response(False, error="Valid profile data is required")

    # Prepare the arguments for the mutation
    args = {
        "userId": user_id,
        "profile": profile,
        "posts": posts or [],
        "stories": stories or [],
        "reels": reels or [],
    }

    try:
        # Call the Convex API using the generic function
        response = await call_convex_api(f"api/users/{user_id}/instagram/full_profile", method="POST", args=args)

        # Return the response
        return response

    except Exception as e:
        error_msg = f"Error calling Convex API: {str(e)}"
        return format_api_response(False, error=error_msg)  
    

async def get_instagram_tokens(
    user_id: str,
) -> Dict[str, Any]:
    """
    Get Instagram tokens for a user.
    
    Args:
        user_id: Convex user ID
        
    Returns:
        Response containing the Instagram tokens if successful
    """
    if not CONVEX_HTTP_URL:
        return format_api_response(False, error="CONVEX_HTTP_URL environment variable not set")

    # Prepare the arguments for the query
    args = {
        "userId": user_id,
    }

    try:
        # Call the Convex API using the generic function
        response = await call_convex_api(f"api/users/{user_id}/instagram/tokens", method="GET", args=args)

        # Return the response
        return response

    except Exception as e:
        error_msg = f"Error calling Convex API: {str(e)}"
        return format_api_response(False, error=error_msg)
    