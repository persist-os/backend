from typing import Dict, Any
import logging
from app.instagram_toolkit.fetch_ig_data import fetch_ig_data

logger = logging.getLogger(__name__)

async def fetch_media_by_id(media_id: str, access_token: str) -> Dict[str, Any]:
    """
    Fetch a specific Instagram media by ID using the Instagram Graph API.
    Automatically determines the media type and fetches appropriate fields.
    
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

        # First, get basic media type to determine fields needed
        basic_endpoint = media_id
        basic_params = {
            "fields": "media_type,permalink"
        }
        
        basic_data = await fetch_ig_data(basic_endpoint, basic_params, access_token)
        if "error" in basic_data:
            logger.error(f"Error fetching basic media data: {basic_data['error']}")
            return basic_data
        
        media_type = basic_data.get("media_type", "IMAGE")
        permalink = basic_data.get("permalink", "")
        
        # Determine if it's a REEL (Instagram returns both as VIDEO)
        if media_type == "VIDEO" and "/reel/" in permalink:
            actual_media_type = "REELS"
        else:
            actual_media_type = media_type
        
        # Get appropriate fields based on media type
        fields = get_fields_for_media_type(actual_media_type)
        
        # Fetch media data with appropriate fields
        endpoint = media_id
        params = {"fields": fields}
        
        media_data = await fetch_ig_data(endpoint, params, access_token)
        
        if "error" not in media_data:
            # Update the media_type to the correct one (REELS vs VIDEO)
            media_data["media_type"] = actual_media_type
            logger.info(f"[fetch_media_by_id.py] Successfully fetched {actual_media_type} media data.")
        
        return media_data
            
    except Exception as e:
        logger.error(f"Error fetching media data: {str(e)}")
        return {"error": f"Error fetching media data: {str(e)}"}

def get_fields_for_media_type(media_type: str) -> str:
    """
    Get the appropriate fields for each media type based on Instagram API requirements.
    
    Args:
        media_type: The media type (IMAGE, VIDEO, REELS, CAROUSEL_ALBUM)
        
    Returns:
        Comma-separated string of fields for the API request
    """
    base_fields = "id,media_type,media_url,caption,permalink,timestamp,username,like_count,comments_count"
    
    if media_type == "VIDEO":
        # Video: includes thumbnail_url
        return f"{base_fields},thumbnail_url"
    elif media_type == "REELS":
        # Reels: includes thumbnail_url
        return f"{base_fields},thumbnail_url"
    elif media_type == "CAROUSEL_ALBUM":
        # Carousel: includes children data but no thumbnail_url
        return f"{base_fields},children{{media_type,media_url,thumbnail_url}}"
    else:  # IMAGE
        # Image: no thumbnail_url, no children
        return base_fields