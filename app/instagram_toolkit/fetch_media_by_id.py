from typing import Dict, Any
import logging
from app.instagram_toolkit.fetch_ig_data import fetch_ig_data

logger = logging.getLogger(__name__)

async def fetch_media_by_id(media_id: str, access_token: str) -> Dict[str, Any]:
    """
    Fetch a specific Instagram media by ID using the Instagram Graph API.
    
    Args:
        media_id: The ID of the Instagram media to fetch
        access_token: The Instagram access token to use for the API call
        
    Returns:
        Dictionary containing the media data or error information
    """
    try:
        if not access_token:
            logger.error("No access token provided to fetch_media_by_id")
            return {"error": "No access token provided"}

        # Fetch media data from Instagram Graph API
        endpoint = media_id
        params = {
            "fields": "id,caption,media_type,media_url,permalink,username,timestamp,like_count,comments_count,thumbnail_url,children{id,media_url,media_type}"
        }
        
        media_data = await fetch_ig_data(endpoint, params, access_token)
        logger.info(f"Successfully fetched media data from Instagram API: {media_data}")
        return media_data
            
    except Exception as e:
        logger.error(f"Error fetching media data: {str(e)}")
        return {"error": f"Error fetching media data: {str(e)}"}