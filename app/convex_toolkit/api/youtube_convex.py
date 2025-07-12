import os
import json
import time
from typing import Dict, Any, List, Optional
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

    # Debug logging to see what's being sent to Convex
    logger.info(f"[store_youtube_video_data] Storing video data for user_id={user_id}, video_id={video_id}")
    logger.info(f"[store_youtube_video_data] Video data keys: {list(video_data.keys())}")
    
    # Check specifically for captions
    has_captions = 'captions' in video_data
    captions_status = "no_captions_field"
    if has_captions:
        captions_data = video_data.get('captions', {})
        if isinstance(captions_data, dict):
            captions_status = captions_data.get('status', 'unknown_status')
        else:
            captions_status = f"captions_type_{type(captions_data)}"
    
    logger.info(f"[store_youtube_video_data] Has captions: {has_captions}, captions_status: {captions_status}")

    args = {
        "userId": user_id,
        "videoId": video_id,
        "videoData": video_data,
    }

    try:
        path = f"api/users/{user_id}/youtube/videos"
        logger.info(f"[store_youtube_video_data] Calling Convex API at path: {path}")
        response = await call_convex_api(path, method="POST", args=args)
        logger.info(f"[store_youtube_video_data] Convex response: {response}")
        return response
    except Exception as e:
        error_msg = f"Error calling Convex API: {str(e)}"
        logger.error(f"[store_youtube_video_data] Error: {error_msg}")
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
        logging.info(f"Convex storage response for user {user_id}: {response}")
        if not response.get("success", True):
            logging.error(f"Convex storage error for user {user_id}: {response}")
        return response
    except Exception as e:
        error_msg = f"Error calling Convex API: {str(e)}"
        logging.error(error_msg)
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

    # Scope: backend expects array, convert from string if needed
    scope_array = []
    if isinstance(scope, str):
        scope_array = scope.split()
    elif isinstance(scope, list):
        scope_array = scope

    args = {
        "accessToken": access_token,
        "refreshToken": refresh_token,
        "expiresAt": expires_at,
        "tokenType": token_type if token_type is not None else "",
        "scope": scope_array,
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

async def store_youtube_video_analysis(
    user_id: str,
    video_id: str,
    analysis_data: Dict[str, Any]
) -> Dict[str, Any]:
    """
    Store YouTube video analysis data to Convex.
    
    Args:
        user_id: The user's ID in our system
        video_id: The YouTube video ID
        analysis_data: The analysis data to store
        
    Returns:
        Response from Convex
    """
    if not CONVEX_HTTP_URL:
        return format_api_response(False, error="CONVEX_HTTP_URL environment variable not set")

    args = {
        "analysisData": analysis_data,
    }

    try:
        # Use the correct endpoint that matches the HTTP route
        path = f"api/users/{user_id}/youtube/videos/{video_id}/analysis"
        response = await call_convex_api(path, method="POST", args=args)
        return response
    except Exception as e:
        error_msg = f"Error calling Convex API: {str(e)}"
        return format_api_response(False, error=error_msg)

async def get_all_video_analyses(user_id: str, channel_id: str = None) -> Dict[str, Any]:
    """
    Get all YouTube video analyses for a user from Convex, optionally filtered by channel.
    
    Args:
        user_id: The user's ID in our system
        channel_id: Optional channel ID to filter analyses by specific channel
        
    Returns:
        Response containing the analyses data
    """
    if not CONVEX_HTTP_URL:
        return format_api_response(False, error="CONVEX_HTTP_URL environment variable not set")

    try:
        if channel_id:
            path = f"api/users/{user_id}/youtube/channels/{channel_id}/video-analyses"
        else:
            path = f"api/users/{user_id}/youtube/video-analyses"
        response = await call_convex_api(path, method="GET", args=None)
        # Fix: analyses are inside response['data']['analyses']
        analyses = response.get('data', {}).get('analyses', [])
        return format_api_response(True, data={"analyses": analyses})
    except Exception as e:
        error_msg = f"Error calling Convex API: {str(e)}"
        logger.error(error_msg)
        return format_api_response(False, error=error_msg)

async def get_all_youtube_videos(user_id: str, channel_id: str = None) -> Dict[str, Any]:
    """
    Get all YouTube videos for a user from Convex, optionally filtered by channel.
    
    Args:
        user_id: The user's ID in our system
        channel_id: Optional channel ID to filter videos by specific channel
        
    Returns:
        Response containing the videos data
    """
    if not CONVEX_HTTP_URL:
        return format_api_response(False, error="CONVEX_HTTP_URL environment variable not set")

    try:
        if channel_id:
            # Get videos for a specific channel
            path = f"api/users/{user_id}/youtube/channels/{channel_id}/videos"
        else:
            # No endpoint for all videos without channel - return error with guidance
            return format_api_response(
                False, 
                error="channel_id is required. Use get_all_video_analyses() to get all video analyses for a user instead."
            )
        response = await call_convex_api(path, method="GET", args=None)
        # Fix: videos are inside response['data']['page']
        videos = response.get('data', {}).get('page', [])
        return format_api_response(True, data={"videos": videos})
    except Exception as e:
        error_msg = f"Error calling Convex API: {str(e)}"
        return format_api_response(False, error=error_msg)

async def store_youtube_batch_analysis(
    user_id: str,
    channel_id: str,
    insights: Dict[str, Any]
) -> Dict[str, Any]:
    """
    Store YouTube batch analysis insights in Convex.
    
    Args:
        user_id: User ID
        channel_id: YouTube channel ID
        insights: Batch analysis insights data from the agent
        
    Returns:
        Response from Convex
    """
    if not CONVEX_HTTP_URL:
        return format_api_response(False, error="CONVEX_HTTP_URL environment variable not set")

    args = {
        "userId": user_id,
        "channelId": channel_id,
        "insights": insights,
    }

    try:
        response = await call_convex_api("/api/youtube/batch_analysis", method="POST", args=args)
        return response
    except Exception as e:
        error_msg = f"Error calling Convex API: {str(e)}"
        logger.error(error_msg)
        return format_api_response(False, error=error_msg)

async def get_youtube_batch_analysis(
    user_id: str,
    channel_id: str
) -> Dict[str, Any]:
    """
    Get YouTube batch analysis results for a user and channel.
    
    Args:
        user_id: User ID
        channel_id: YouTube channel ID
        
    Returns:
        Response containing the batch analysis data if successful
    """
    if not CONVEX_HTTP_URL:
        return format_api_response(False, error="CONVEX_HTTP_URL environment variable not set")

    try:
        path = f"/api/youtube/batch_analysis?userId={user_id}&channelId={channel_id}"
        response = await call_convex_api(path, method="GET", args=None)
        return response
    except Exception as e:
        error_msg = f"Error calling Convex API: {str(e)}"
        logger.error(error_msg)
        return format_api_response(False, error=error_msg)

async def update_youtube_batch_analysis_status(
    user_id: str,
    channel_id: str,
    task_id: str,
    status: str,
    started_at: Optional[str] = None,
    completed_at: Optional[str] = None,
    progress: Optional[float] = None,
    error: Optional[str] = None,
    results: Optional[Dict[str, Any]] = None
) -> Dict[str, Any]:
    """
    Update the status of a YouTube batch analysis task.
    
    Args:
        user_id: User ID
        channel_id: YouTube channel ID
        task_id: Unique task identifier
        status: Current status ('processing', 'completed', 'failed')
        started_at: When the task started (ISO string)
        completed_at: When the task completed (ISO string)
        progress: Progress percentage (0-100)
        error: Error message if failed
        results: Analysis results if completed
        
    Returns:
        Response from Convex
    """
    if not CONVEX_HTTP_URL:
        return format_api_response(False, error="CONVEX_HTTP_URL environment variable not set")

    try:
        # Prepare status update data
        status_data = {
            "status": status,
            "task_id": task_id
        }
        
        if started_at is not None:
            status_data["started_at"] = started_at
        if completed_at is not None:
            status_data["completed_at"] = completed_at
        if progress is not None:
            status_data["progress"] = progress
        if error is not None:
            status_data["error"] = error

        args = {
            "userId": user_id,
            "channelId": channel_id,
            "statusUpdate": status_data
        }
        
        # If we have results, include them
        if results is not None:
            args["insights"] = results

        response = await call_convex_api("/api/youtube/batch_analysis_status", method="POST", args=args)
        return response
    except Exception as e:
        error_msg = f"Error calling Convex API: {str(e)}"
        logger.error(error_msg)
        return format_api_response(False, error=error_msg)
