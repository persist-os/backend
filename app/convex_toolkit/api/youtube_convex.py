import os
import json
import time
from typing import Dict, Any, List
from app.config import CONVEX_HTTP_URL
from .base import format_api_response, call_convex_api
import aiohttp
import logging

CONVEX_HTTP_URL = os.getenv("CONVEX_HTTP_URL")
logger = logging.getLogger(__name__)

async def store_youtube_video_data(
    user_id: str,
    video_id: str,
    video_data: dict,
) -> Dict[str, Any]:
    """
    Store YouTube video data to Convex.

    Args:
        user_id (str): The user's ID in our system
        video_id (str): The YouTube video ID
        video_data (dict): The video data to store
    Returns:
        Dict[str, Any]: Response from Convex
    """
    if not CONVEX_HTTP_URL:
        return format_api_response(False, error="CONVEX_HTTP_URL environment variable not set")

    # Validate required fields
    if not video_id or not video_data:
        return format_api_response(False, error="Missing required fields: video_id or video_data")

    args = {
        "userId": user_id,
        "videoId": video_id,
        "videoData": video_data,
    }

    try:
        path = f"api/users/{user_id}/youtube/videos"
        response = await call_convex_api(path, method="POST", args=args)
        return response
    except Exception as e:
        error_msg = f"Error calling Convex API: {str(e)}"
        return format_api_response(False, error=error_msg)
        
async def store_youtube_all_data(
    user_id: str,
    channel_data: dict,
    videos_data: list,
) -> Dict[str, Any]:
    """
    Store all YouTube data (channel + all videos) for a user to Convex.
    Args:
        user_id (str): The user's ID in our system
        channel_data (dict): The YouTube channel data (must include id, snippet, statistics, etc)
        videos_data (list): List of video metadata dicts (from fetch_all_channel_videos)
    Returns:
        Dict[str, Any]: Response from Convex
    """
    if not CONVEX_HTTP_URL:
        return format_api_response(False, error="CONVEX_HTTP_URL environment variable not set")

    if not channel_data or not isinstance(videos_data, list):
        return format_api_response(False, error="Missing or invalid channel_data/videos_data")

    args = {
        "userId": user_id,
        "channel": channel_data,
        "videos": videos_data,
    }
    try:
        path = f"api/users/{user_id}/youtube/full_profile"
        response = await call_convex_api(path, method="POST", args=args)
        return response
    except Exception as e:
        error_msg = f"Error calling Convex API: {str(e)}"
        return format_api_response(False, error=error_msg)


async def store_youtube_channel_data(
    user_id: str,
    channel_data: dict,
) -> Dict[str, Any]:
    """
    Store YouTube channel data to Convex via the correct endpoint.
    This does NOT handle OAuth tokens; use store_youtube_token for that.

    Args:
        user_id (str): The user's ID in our system
        channel_data (dict): The YouTube channel data (must include id, snippet, statistics, etc)
    Returns:
        Dict[str, Any]: Response from Convex
    """
    if not CONVEX_HTTP_URL:
        return format_api_response(False, error="CONVEX_HTTP_URL environment variable not set")

    # Validate required fields
    required_fields = ["id", "snippet", "statistics"]
    for field in required_fields:
        if field not in channel_data:
            return format_api_response(False, error=f"Missing required field in channel_data: {field}")

    snippet = channel_data.get("snippet", {})
    statistics = channel_data.get("statistics", {})

    args = {
        "userId": user_id,
        "channelId": channel_data["id"],
        "title": snippet.get("title", ""),
        "description": snippet.get("description", ""),
        "customUrl": snippet.get("customUrl", ""),
        "thumbnails": snippet.get("thumbnails", {}),
        "statistics": statistics,
        "updatedAt": int(time.time() * 1000),
    }

    try:
        path = f"api/users/{user_id}/youtube/channel"
        response = await call_convex_api(path, method="POST", args=args)
        return response
    except Exception as e:
        error_msg = f"Error calling Convex API: {str(e)}"
        return format_api_response(False, error=error_msg)



async def store_youtube_token(
    user_id: str,
    access_token: str,
    refresh_token: str = None,
    expires_at: int = None,
    token_type: str = None,
    scope = None,
) -> Dict[str, Any]:
    """
    Store YouTube OAuth tokens to Convex.

    Args:
        user_id (str): The user's ID in our system
        access_token (str): The OAuth access token
        refresh_token (str, optional): The OAuth refresh token
        expires_at (int, optional): Expiry timestamp for the token
        token_type (str, optional): Token type
        scope (str or list, optional): OAuth scope
    Returns:
        Dict[str, Any]: Response from Convex
    """
    if not CONVEX_HTTP_URL:
        return format_api_response(False, error="CONVEX_HTTP_URL environment variable not set")

    # Scope: backend expects array, but will convert from string if needed
    if isinstance(scope, str):
        scope_array = scope.split()

    args = {
        "accessToken": access_token,
        "refreshToken": refresh_token,
        "expiresAt": expires_at,  # Convex expects 'expiresAt'
        "tokenType": token_type if token_type is not None else "",
        "scope": scope_array if scope_array else [],  # Convex expects array of strings
        "userId": user_id,  # Convex expects userId
    }

    try:
        path = f"api/users/{user_id}/youtube/token"
        response = await call_convex_api(path, method="POST", args=args)
        return response
    except Exception as e:
        error_msg = f"Error calling Convex API: {str(e)}"
        return format_api_response(False, error=error_msg)

    
async def get_youtube_token(
    user_id: str,
) -> Dict[str, Any]:
    """
    Get YouTube OAuth tokens from Convex.
    
    Args:
        user_id (str): The user's ID in our system
        
    Returns:
        Dict[str, Any]: Response containing the tokens
    """
    if not CONVEX_HTTP_URL:
        return format_api_response(False, error="CONVEX_HTTP_URL environment variable not set")

    # Construct the correct HTTP path based on the Hono route
    path = f"api/users/{user_id}/youtube/tokens"

    try:
        # Call the Convex API using the correct HTTP endpoint path
        response = await call_convex_api(path, method="GET", args=None)
        return response

    except Exception as e:
        error_msg = f"Error calling Convex API: {str(e)}"
        return format_api_response(False, error=error_msg)

async def get_youtube_video_details(
    user_id: str,
    video_id: str,
) -> Dict[str, Any]:
    """
    Get full details for a specific YouTube video (including analysis) from Convex.

    Args:
        user_id (str): The user's ID in our system
        video_id (str): The YouTube video ID
    Returns:
        Dict[str, Any]: Response from Convex
    """
    if not CONVEX_HTTP_URL:
        return format_api_response(False, error="CONVEX_HTTP_URL environment variable not set")

    path = f"api/users/{user_id}/youtube/videos/{video_id}"
    try:
        response = await call_convex_api(path, method="GET")
        return response
    except Exception as e:
        error_msg = f"Error calling Convex API: {str(e)}"
        return format_api_response(False, error=error_msg)
