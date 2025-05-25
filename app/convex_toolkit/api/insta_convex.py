import os
import time
from typing import Dict, Any, List, Optional
from app.config import CONVEX_HTTP_URL
from .base import format_api_response, call_convex_api

CONVEX_HTTP_URL = os.getenv("CONVEX_HTTP_URL")

async def delete_instagram_data(user_id: str):
    if not CONVEX_HTTP_URL:
        return format_api_response(False, error="CONVEX_HTTP_URL environment variable not set")
    
    path = f"instagram/{user_id}/delete"
    try:
        # Make the API call
        response = await call_convex_api(path, method="POST", args=None)
      
        return response
    except Exception as e:
        error_msg = f"Error calling Convex API: {str(e)}"
        return format_api_response(False, error=error_msg)

async def save_instagram_token(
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
        response = await call_convex_api("api/saveInstagramToken", method="POST", args=args)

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

async def update_instagram_token(
    user_id: str,
    instagram_id: str,
    access_token: str,
    refresh_token: str,
    expires_at: int,
    scope: List[str],
) -> Dict[str, Any]:
    """
    Update Instagram token for a user.
    
    Args:
        user_id: Convex user ID
        instagram_id: Instagram user ID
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
        "accountId": instagram_id,
        "accessToken": access_token,
        "refreshToken": refresh_token,
        "expiresAt": expires_at,
        "scope": scope,
    }

    try:
        # Call the Convex API using the generic function
        response = await call_convex_api(f"api/users/{user_id}/instagram/token", method="POST", args=args)

        # Return the response
        return response

    except Exception as e:
        error_msg = f"Error calling Convex API: {str(e)}"
        return format_api_response(False, error=error_msg)
    
async def store_instagram_profile_data(
    user_id: str,
    instagram_id: str,
    profile_data: dict,
    username: str = None,
    created_at: int = None,
    updated_at: int = None,
) -> dict:
    """
    Store Instagram profile data in Convex database (new API contract).

    Args:
        user_id: Convex user ID
        profile_data: Instagram profile data as returned by fetch_user_data
        username: Instagram username (optional, but recommended)
        created_at: Timestamp when profile was created (ms since epoch)
        updated_at: Timestamp when profile was updated (ms since epoch)
    Returns:
        Response from Convex
    """
    if not CONVEX_HTTP_URL:
        return format_api_response(False, error="CONVEX_HTTP_URL environment variable not set")
    args = {
        "userId": user_id,
        "accountId": instagram_id,
        "username": username or profile_data.get("username"),
        "profileData": profile_data,
        "createdAt": created_at or int(time.time() * 1000),
        "updatedAt": updated_at or int(time.time() * 1000),
    }
    try:
        response = await call_convex_api(f"api/users/{user_id}/instagram/profile", method="POST", args=args)
        return response
    except Exception as e:
        error_msg = f"Error calling Convex API: {str(e)}"
        return format_api_response(False, error=error_msg)



async def store_instagram_posts_bulk(
    user_id: str,
    posts: list,
) -> dict:
    """
    Store Instagram posts in bulk for a user by calling the Convex bulk posts endpoint.

    Args:
        user_id: Convex user ID
        posts: List of post dictionaries
    Returns:
        Response from Convex bulk posts API
    """
    if not CONVEX_HTTP_URL:
        return format_api_response(False, error="CONVEX_HTTP_URL environment variable not set")
    args = {"posts": posts}
    try:
        response = await call_convex_api(
            f"api/users/{user_id}/instagram/posts/bulk",
            method="POST",
            args=args
        )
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
