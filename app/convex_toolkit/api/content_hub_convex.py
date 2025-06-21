from typing import Dict, Any, Optional
import logging
from .base import call_convex_api, format_api_response

logger = logging.getLogger(__name__)


async def get_content_hub_data_bundle(user_id: str) -> Dict[str, Any]:
    """
    Get enhanced content hub data bundle for a user (Instagram, YouTube, Gmail data with analysis).
    
    Args:
        user_id (str): The user ID to get data for
    
    Returns:
        Dict[str, Any]: Enhanced data bundle with posts/videos/threads and their analysis
    """
    try:
        logger.info(f"Calling Convex for enhanced content hub data bundle for user {user_id}")
        
        result = await call_convex_api(
            path=f"api/users/{user_id}/content-hub-data-bundle",
            method="GET",
            timeout=45  # Longer timeout for comprehensive data fetch
        )
        
        if result.get("success"):
            data = result.get("data", {})
            
            # Log the enhanced data structure
            logger.info(f"Enhanced content hub data bundle received for user {user_id}:")
            logger.info(f"  - Connected platforms: {data.get('connectedPlatforms', [])}")
            logger.info(f"  - Platform count: {data.get('platformCount', 0)}")
            logger.info(f"  - Minimum platforms met: {data.get('minimumPlatformsConnected', False)}")
            
            # Log detailed platform data
            instagram_data = data.get("instagram", {})
            youtube_data = data.get("youtube", {})
            gmail_data = data.get("gmail", {})
            
            logger.info(f"  - Instagram: {len(instagram_data.get('posts', []))} posts, has analysis: {bool(instagram_data.get('analysis'))}")
            logger.info(f"  - YouTube: {len(youtube_data.get('videos', []))} videos, has analysis: {bool(youtube_data.get('analysis'))}")
            logger.info(f"  - Gmail: {len(gmail_data.get('threads', []))} threads, has analysis: {bool(gmail_data.get('analysis'))}")
            
            # Return success with the data directly (not double-wrapped)
            return {"success": True, "data": data}
        else:
            error_msg = result.get("data", {}).get("error", "Failed to get enhanced content hub data bundle")
            logger.error(f"Error getting enhanced content hub data bundle for user {user_id}: {error_msg}")
            return {"success": False, "error": error_msg}
            
    except Exception as e:
        logger.error(f"Exception getting enhanced content hub data bundle for user {user_id}: {str(e)}")
        return format_api_response(False, error=f"Exception occurred: {str(e)}")


async def save_content_hub_insight(
    user_id: str,
    insight: Dict[str, Any]
) -> Dict[str, Any]:
    """
    Save a content hub insight to Convex.
    
    Args:
        user_id (str): The user's ID in our system
        insight (Dict[str, Any]): The content hub insight data
        
    Returns:
        Dict[str, Any]: Response from Convex with success/error information
    """
    try:
        logger.info(f"[save_content_hub_insight] Starting save for user {user_id}")
        logger.debug(f"[save_content_hub_insight] Insight data keys: {list(insight.keys())}")
        
        path = f"api/users/{user_id}/save_content_hub_insight"
        
        # Log the full insight data for debugging
        logger.debug(f"[save_content_hub_insight] Full insight data: {insight}")
        
        # Call the Convex API asynchronously
        logger.info(f"[save_content_hub_insight] Calling Convex API at path: {path}")
        result = await call_convex_api(
            path, 
            method="POST", 
            args={"insight": insight}
        )
        
        logger.info(f"[save_content_hub_insight] Convex API response received: {result}")
        
        if not result:
            logger.error(f"[save_content_hub_insight] No response from Convex API for user {user_id}")
            return {"success": False, "error": "No response from Convex API"}
            
        if result.get("success"):
            # Extract the actual response data from the nested response structure
            # The base.py call_convex_api wraps the response in a "data" field
            convex_response = result.get("data", {})
            
            if convex_response.get("success"):
                insight_id = convex_response.get("insightId")
                logger.info(f"[save_content_hub_insight] Successfully saved insight for user {user_id} with ID: {insight_id}")
                return {"success": True, "insightId": insight_id}
            else:
                error_msg = convex_response.get("error", "Unknown error from Convex API")
                logger.error(f"[save_content_hub_insight] Convex API error for user {user_id}: {error_msg}")
                logger.debug(f"[save_content_hub_insight] Full error response: {result}")
                return {"success": False, "error": error_msg}
        else:
            error_msg = result.get("message", "Unknown error from API wrapper")
            logger.error(f"[save_content_hub_insight] API wrapper error for user {user_id}: {error_msg}")
            logger.debug(f"[save_content_hub_insight] Full error response: {result}")
            return {"success": False, "error": error_msg}
        
    except Exception as e:
        logger.error(f"[save_content_hub_insight] Exception during insight save for user {user_id}: {str(e)}")
        import traceback
        logger.error(f"[save_content_hub_insight] Traceback: {traceback.format_exc()}")
        return {"success": False, "error": str(e)}


async def get_content_hub_insights(user_id: str) -> Dict[str, Any]:
    """
    Fetch all content hub insights for a user from Convex.
    
    Args:
        user_id (str): The user's ID in our system
        
    Returns:
        Dict[str, Any]: Response containing insights or error information
    """
    try:
        logger.info(f"[get_content_hub_insights] Fetching insights for user {user_id}")
        
        path = f"api/users/{user_id}/content-hub-insights"
        
        # Call the Convex API asynchronously
        result = await call_convex_api(path, method="GET")
        
        if not result:
            logger.error(f"[get_content_hub_insights] No response from Convex API")
            return {"success": False, "error": "No response from Convex API"}
            
        if result.get("success"):
            convex_data = result.get("data", {})
            logger.info(f"[get_content_hub_insights] Successfully fetched insights for user {user_id}")
            return convex_data  # Return the actual Convex response
        else:
            error_msg = result.get("message", "Unknown error from Convex API")
            logger.error(f"[get_content_hub_insights] Convex API error: {error_msg}")
            return {"success": False, "error": error_msg}
        
    except Exception as e:
        error_msg = f"[get_content_hub_insights] Exception while fetching insights: {str(e)}"
        logger.error(error_msg)
        import traceback
        traceback.print_exc()
        return {"success": False, "error": error_msg}


async def get_latest_content_hub_insight(user_id: str) -> Dict[str, Any]:
    """
    Fetch the most recent content hub insight for a user from Convex.
    
    Args:
        user_id (str): The user's ID in our system
        
    Returns:
        Dict[str, Any]: Response containing the latest insight or error information
    """
    try:
        logger.info(f"[get_latest_content_hub_insight] Fetching latest insight for user {user_id}")
        
        path = f"api/users/{user_id}/content-hub-insights/latest"
        
        # Call the Convex API asynchronously
        result = await call_convex_api(path, method="GET")
        
        if not result:
            logger.error(f"[get_latest_content_hub_insight] No response from Convex API")
            return {"success": False, "error": "No response from Convex API"}
            
        if result.get("success"):
            convex_data = result.get("data", {})
            logger.info(f"[get_latest_content_hub_insight] Successfully fetched latest insight for user {user_id}")
            return convex_data  # Return the actual Convex response
        else:
            error_msg = result.get("message", "Unknown error from Convex API")
            logger.error(f"[get_latest_content_hub_insight] Convex API error: {error_msg}")
            return {"success": False, "error": error_msg}
        
    except Exception as e:
        error_msg = f"[get_latest_content_hub_insight] Exception while fetching latest insight: {str(e)}"
        logger.error(error_msg)
        import traceback
        traceback.print_exc()
        return {"success": False, "error": error_msg} 