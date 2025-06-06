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

async def store_video_analysis(
    user_id: str,
    video_id: str,
    analysis_data: Dict[str, Any]
) -> Dict[str, Any]:
    """
    Store YouTube video analysis data in Convex.
    
    Args:
        user_id (str): The user's ID in our system
        video_id (str): The YouTube video ID
        analysis_data (Dict[str, Any]): The analysis data to store
        
    Returns:
        Dict[str, Any]: Response from Convex
    """
    if not CONVEX_HTTP_URL:
        return format_api_response(False, error="CONVEX_HTTP_URL environment variable not set")

    # Create a minimal version of the analysis data
    minimal_data = {
        "videoId": video_id,
        "analysisDate": time.strftime("%Y-%m-%d %H:%M:%S")
    }
    
    # Only keep the AI analysis, discard raw data
    if "aiAnalysis" in analysis_data:
        minimal_data["aiAnalysis"] = analysis_data["aiAnalysis"]
    else:
        # Keep only the most important fields and truncate long text
        essential_fields = [
            "mainTopics", "contentType", "engagementTriggers", 
            "performanceScore", "performanceScoreExplanation"
        ]
        
        for field in essential_fields:
            if field in analysis_data:
                if isinstance(analysis_data[field], str) and len(analysis_data[field]) > 1000:
                    minimal_data[field] = analysis_data[field][:1000] + "... [truncated]"
                else:
                    minimal_data[field] = analysis_data[field]
    
    # Prepare the arguments for the mutation body
    # The Hono endpoint expects only analysisData in the body, userId and videoId are path params
    args_body = {
        "analysisData": minimal_data
    }

    # Construct the correct Hono endpoint path including userId and videoId
    path = f"api/users/{user_id}/youtube/videos/{video_id}/analysis"

    # Log payload size (using the body arguments)
    payload_size = len(json.dumps(args_body))
    print(f"Payload size: {payload_size / 1000:.2f} KB")

    try:
        # Call the Convex API using the correct Hono endpoint path and body arguments
        response = await call_convex_api(
            path, # Use the constructed Hono path
            method="POST",
            args=args_body, # Send the expected body
            timeout=60  # Increase timeout for large payloads
        )
        return response

    except Exception as e:
        error_msg = f"Error calling Convex API: {str(e)}"
        return format_api_response(False, error=error_msg)

async def get_video_analysis(user_id: str, video_id: str) -> Dict[str, Any]:
    """
    Get video analysis data from Convex.
    
    Args:
        user_id (str): The user's ID in our system
        video_id (str): The YouTube video ID
        
    Returns:
        Dict[str, Any]: Video analysis data or None if not found
    """
    if not CONVEX_HTTP_URL:
        return None

    try:
        # Construct the path for the query
        path = f"api/youtubeQueries/getVideoAnalysis"
        
        # Prepare the arguments
        args = {
            "userId": user_id,
            "videoId": video_id
        }
        
        # Make the request to Convex
        async with aiohttp.ClientSession() as session:
            async with session.post(
                f"{CONVEX_HTTP_URL}{path}",
                json=args,
                headers={"Content-Type": "application/json"}
            ) as response:
                if response.status == 200:
                    result = await response.json()
                    return result
                else:
                    logger.error(f"Error fetching video analysis: {response.status}")
                    return None
                    
    except Exception as e:
        logger.error(f"Error in get_video_analysis: {str(e)}")
        return None

async def get_all_video_analyses(user_id: str, include_raw: bool = False, max_videos: int = 10) -> List[Dict[str, Any]]:
    """
    Get all video analyses for a user from Convex.
    
    Args:
        user_id (str): The user's ID in our system
        include_raw (bool): Whether to include raw analysis data (not used by Convex)
        max_videos (int): Maximum number of videos to return (not used by Convex)
        
    Returns:
        List[Dict[str, Any]]: List of video analyses
    """
    if not CONVEX_HTTP_URL:
        return []

    try:
        # Use the correct HTTP endpoint that matches the Hono route
        path = f"api/users/{user_id}/youtube/video-analyses"
        
        # Log the request details
        logger.info(f"Making Convex API request with path: {path}")
        logger.info(f"Request method: GET")
        
        # Use the standard call_convex_api function like other functions
        response = await call_convex_api(path, method="GET", args=None)
        
        if response.get("success"):
            # Extract the data from the response
            analyses_data = response.get("data", {}).get("data", [])
            
            # Apply limit if specified
            if max_videos and isinstance(analyses_data, list) and len(analyses_data) > max_videos:
                analyses_data = analyses_data[:max_videos]
            
            logger.info(f"Convex API response: {json.dumps(response, indent=2)}")
            return analyses_data if isinstance(analyses_data, list) else []
        else:
            logger.error(f"Error from Convex API: {response.get('message', 'Unknown error')}")
            return []
                    
    except Exception as e:
        logger.error(f"Error fetching all video analyses: {str(e)}")
        return []