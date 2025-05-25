import os
import logging
import aiohttp
from typing import Dict, Any, Optional

logger = logging.getLogger(__name__)

CONVEX_HTTP_URL = os.environ.get("CONVEX_HTTP_URL")

async def fetch_media_by_id(media_id: str, user_id: str) -> Dict[str, Any]:
    """
    Fetch a specific Instagram media by ID from Convex database.
    
    Args:
        media_id: The ID of the Instagram media to fetch
        user_id: The user ID to fetch the media for
        
    Returns:
        Dict containing the media data or error information
    """
    if not CONVEX_HTTP_URL:
        logger.error("CONVEX_HTTP_URL environment variable not set")
        return {"error": {"message": "CONVEX_HTTP_URL not configured", "media_id": media_id}}

    if not user_id:
        logger.error("user_id is required")
        return {"error": {"message": "user_id is required", "media_id": media_id}}

    try:
        # Make request to Convex HTTP endpoint
        async with aiohttp.ClientSession() as session:
            url = f"{CONVEX_HTTP_URL}/api/users/{user_id}/instagram/post/{media_id}"
            logger.info(f"Fetching Instagram media from Convex: {url}")
            
            async with session.get(url) as response:
                if response.status == 200:
                    data = await response.json()
                    if data.get("success"):
                        return data.get("post", {})
                    else:
                        error_msg = data.get("error", "Unknown error from Convex")
                        logger.error(f"Error from Convex: {error_msg}")
                        return {"error": {"message": error_msg, "media_id": media_id}}
                elif response.status == 404:
                    # Post not found in our database, we need to fetch it from Instagram
                    logger.info(f"Post {media_id} not found in database, fetching from Instagram...")
                    # TODO: Implement Instagram API fetch here
                    return {"error": {"message": "Post not found in database and Instagram API fetch not implemented", "media_id": media_id}}
                else:
                    error_text = await response.text()
                    logger.error(f"Error fetching Instagram media {media_id}: {error_text}")
                    return {"error": {"message": error_text, "media_id": media_id}}
    except Exception as e:
        logger.error(f"Error fetching Instagram media {media_id}: {str(e)}")
        return {"error": {"message": str(e), "media_id": media_id}}

async def fetch_media_insights(media_id: str, user_id: str) -> Dict[str, Any]:
    """
    Fetch insights for a specific Instagram media by ID from Convex database.
    
    Args:
        media_id: The ID of the Instagram media to fetch insights for
        user_id: The user ID to fetch the insights for
        
    Returns:
        Dict containing the media insights data or error information
    """
    if not CONVEX_HTTP_URL:
        logger.error("CONVEX_HTTP_URL environment variable not set")
        return {"error": {"message": "CONVEX_HTTP_URL not configured", "media_id": media_id}}

    try:
        # Make request to Convex HTTP endpoint
        async with aiohttp.ClientSession() as session:
            url = f"{CONVEX_HTTP_URL}/api/users/{user_id}/instagram/post/{media_id}/insights"
            async with session.get(url) as response:
                if response.status == 200:
                    data = await response.json()
                    if data.get("success"):
                        return data.get("insights", {})
                    else:
                        logger.error(f"Error from Convex: {data.get('error')}")
                        return {"error": {"message": data.get("error"), "media_id": media_id}}
                else:
                    error_text = await response.text()
                    logger.error(f"Error fetching Instagram insights for media {media_id}: {error_text}")
                    return {"error": {"message": error_text, "media_id": media_id}}
    except Exception as e:
        logger.error(f"Error fetching Instagram insights for media {media_id}: {str(e)}")
        return {"error": {"message": str(e), "media_id": media_id}}

async def fetch_media_comments(media_id: str, user_id: str) -> Dict[str, Any]:
    """
    Fetch comments for a specific Instagram media by ID from Convex database.
    
    Args:
        media_id: The ID of the Instagram media to fetch comments for
        user_id: The user ID to fetch the comments for
        
    Returns:
        Dict containing the media comments data or error information
    """
    if not CONVEX_HTTP_URL:
        logger.error("CONVEX_HTTP_URL environment variable not set")
        return {"error": {"message": "CONVEX_HTTP_URL not configured", "media_id": media_id}}

    try:
        # Make request to Convex HTTP endpoint
        async with aiohttp.ClientSession() as session:
            url = f"{CONVEX_HTTP_URL}/api/users/{user_id}/instagram/post/{media_id}/comments"
            async with session.get(url) as response:
                if response.status == 200:
                    data = await response.json()
                    if data.get("success"):
                        return data.get("comments", {})
                    else:
                        logger.error(f"Error from Convex: {data.get('error')}")
                        return {"error": {"message": data.get("error"), "media_id": media_id}}
                else:
                    error_text = await response.text()
                    logger.error(f"Error fetching Instagram comments for media {media_id}: {error_text}")
                    return {"error": {"message": error_text, "media_id": media_id}}
    except Exception as e:
        logger.error(f"Error fetching Instagram comments for media {media_id}: {str(e)}")
        return {"error": {"message": str(e), "media_id": media_id}}
