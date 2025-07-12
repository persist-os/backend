from typing import List, Dict, Any
from .base import call_convex_api, format_api_response

import json
import time
import os
import logging

logger = logging.getLogger(__name__)

CONVEX_HTTP_URL = os.getenv("CONVEX_HTTP_URL")

# Gemini 2.0 Flash context limit (2M tokens, roughly 8M characters)
MAX_CONTEXT_CHARS = 8_000_000

def estimate_token_count(text: str) -> int:
    """Rough estimation: 1 token ≈ 4 characters"""
    return len(text) // 4

def check_context_length(data: Dict[str, Any]) -> Dict[str, Any]:
    """
    Check if data exceeds Gemini 2.0 Flash context limits and truncate if necessary.
    Returns the data (potentially truncated) and logs any truncation.
    """
    data_str = json.dumps(data)
    char_count = len(data_str)
    
    if char_count > MAX_CONTEXT_CHARS:
        logger.warning(f"Data size ({char_count} chars) exceeds Gemini limit, truncating")
        
        # Truncate large text fields while preserving structure
        if isinstance(data, dict):
            truncated_data = {}
            for key, value in data.items():
                if isinstance(value, str) and len(value) > 10000:
                    # Keep first 5000 and last 5000 chars for context
                    truncated_data[key] = value[:5000] + "...[truncated]..." + value[-5000:]
                elif isinstance(value, dict):
                    truncated_data[key] = check_context_length(value)
                elif isinstance(value, list) and len(value) > 100:
                    # Keep first 50 and last 50 items
                    truncated_data[key] = value[:50] + ["...[truncated]..."] + value[-50:]
                else:
                    truncated_data[key] = value
            return truncated_data
        
    return data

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
    Store YouTube video analysis data in Convex with all available data.
    
    Args:
        user_id (str): The user's ID in our system
        video_id (str): The YouTube video ID
        analysis_data (Dict[str, Any]): The complete analysis data to store
        
    Returns:
        Dict[str, Any]: Response from Convex
    """
    if not CONVEX_HTTP_URL:
        return format_api_response(False, error="CONVEX_HTTP_URL environment variable not set")

    # Check context length and truncate if necessary
    checked_data = check_context_length(analysis_data)
    
    # Prepare the complete analysis data with metadata
    complete_data = {
        "videoId": video_id,
        "analysisDate": time.strftime("%Y-%m-%d %H:%M:%S"),
        **checked_data  # Include all analysis data
    }
    
    # Prepare the arguments for the mutation body
    args_body = {
        "analysisData": complete_data
    }

    # Construct the correct Hono endpoint path
    path = f"api/users/{user_id}/youtube/videos/{video_id}/analysis"

    # Log payload size
    payload_size = len(json.dumps(args_body))
    logger.info(f"Storing analysis payload size: {payload_size / 1000:.2f} KB")

    try:
        response = await call_convex_api(
            path,
            method="POST",
            args=args_body,
            timeout=60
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
        path = f"api/users/{user_id}/youtube/videos/{video_id}/analysis"
        response = await call_convex_api(path, method="GET")
        return response
    except Exception as e:
        logger.error(f"Error in get_video_analysis: {str(e)}")
        return None

async def get_all_video_analyses(user_id: str, include_raw: bool = False, max_videos: int = 10) -> List[Dict[str, Any]]:
    """
    Get all video analyses for a user from Convex.
    
    Args:
        user_id (str): The user's ID in our system
        include_raw (bool): Whether to include raw analysis data (not used by Convex)
        max_videos (int): Maximum number of videos to return
        
    Returns:
        List[Dict[str, Any]]: List of video analyses
    """
    if not CONVEX_HTTP_URL:
        return []

    try:
        path = f"api/users/{user_id}/youtube/video-analyses"
        
        logger.info(f"Fetching video analyses for user {user_id}")
        
        response = await call_convex_api(path, method="GET", args=None)
        
        if response.get("success"):
            # FIX: Handle double-nested Convex response structure
            logger.info(f"Full response keys: {list(response.keys()) if isinstance(response, dict) else 'not a dict'}")
            logger.info(f"Full response preview: {str(response)[:500]}...")
            
            # Extract the data section from the Convex response
            data_section = response.get("data", {})
            
            # Handle double-nested structure: response.data.data.analyses
            if isinstance(data_section, dict) and "data" in data_section:
                logger.info("Found double-nested data structure, extracting inner data")
                data_section = data_section.get("data", {})
            
            logger.info(f"Final data section type: {type(data_section)}")
            logger.info(f"Final data section keys: {list(data_section.keys()) if isinstance(data_section, dict) else 'not a dict'}")
            
            # Handle the nested structure: response.data.analyses
            analyses_data = []
            if isinstance(data_section, dict):
                if "analyses" in data_section:
                    analyses_data = data_section["analyses"]
                    logger.info(f"Found analyses array with {len(analyses_data)} items")
                # Handle case where data_section itself is an analysis object
                elif any(key in data_section for key in ['id', 'videoId', 'analysis', 'title']):
                    analyses_data = [data_section]
                    logger.info("Found single analysis object in data section")
                else:
                    logger.warning(f"Data section has unexpected structure. Keys: {list(data_section.keys())}")
                    # Try to find any nested data that might contain analyses
                    for key, value in data_section.items():
                        if isinstance(value, list) and len(value) > 0:
                            logger.info(f"Found potential analyses list under key '{key}' with {len(value)} items")
                            analyses_data = value
                            break
                        elif isinstance(value, dict) and any(k in value for k in ['id', 'videoId', 'analysis', 'title']):
                            logger.info(f"Found potential single analysis under key '{key}'")
                            analyses_data = [value]
                            break
            elif isinstance(data_section, list):
                analyses_data = data_section
                logger.info(f"Found direct list in data section with {len(analyses_data)} analyses")
            else:
                logger.warning(f"Unexpected data_section type: {type(data_section)}")
            
            # Apply limit if specified
            if max_videos and isinstance(analyses_data, list) and len(analyses_data) > max_videos:
                analyses_data = analyses_data[:max_videos]
            
            logger.info(f"Returning {len(analyses_data)} analyses from Convex")
            return analyses_data if isinstance(analyses_data, list) else []
        else:
            logger.error(f"Error from Convex API: {response.get('message', 'Unknown error')}")
            return []
                    
    except Exception as e:
        logger.error(f"Error fetching all video analyses: {str(e)}")
        return []