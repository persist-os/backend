from typing import List, Dict, Any
from .base import call_convex_api

import json
import time
import os
import aiohttp
import logging

logger = logging.getLogger(__name__)

CONVEX_HTTP_URL = os.getenv("CONVEX_HTTP_URL")

async def get_youtube_analyses_by_user(user_id: str, limit: int = 5) -> list:
    """
    Fetch the last N YouTube video analyses for a user from Convex.
    """
    if not user_id:
        return []
    try:
        path = f"api/users/{user_id}/youtube/video-analyses"
        args = None
        response = await call_convex_api(path, method="GET", args=args)
        if response.get("success"):
            data = response.get("data", [])
            if limit and isinstance(data, list) and len(data) > limit:
                data = data[:limit]
            return data
        else:
            return []
    except Exception as e:
        return []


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