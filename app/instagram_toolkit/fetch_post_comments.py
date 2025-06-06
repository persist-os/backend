from typing import Dict, Any
import logging
from app.instagram_toolkit.fetch_ig_data import fetch_ig_data

logger = logging.getLogger(__name__)

async def fetch_post_comments(media_id: str, access_token: str) -> Dict[str, Any]:
    """
    Fetch post comments from Instagram Graph API using the provided access token.
    Args:
        media_id: The ID of the Instagram media to fetch comments for
        access_token: The Instagram access token to use for the API call
    Returns:
        Dictionary containing post comments data
    """
    try:
        if not access_token:
            logger.error("No access token provided to fetch_post_comments")
            return {"error": "No access token provided"}

        if not media_id:
            logger.error("No media ID provided to fetch_post_comments")
            return {"error": "No media ID provided"}

        # Fetch post comments from Instagram Graph API
        endpoint = f"{media_id}/comments"
        params = {
            "fields": "id,text,timestamp,username,replies{id,text,username,timestamp}"
        }
        
        comments_data = await fetch_ig_data(endpoint, params, access_token)
        logger.info(f"Successfully fetched post comments from Instagram API: {comments_data}")
        return comments_data
            
    except Exception as e:
        logger.error(f"Error fetching post comments: {str(e)}")
        return {"error": f"Error fetching post comments: {str(e)}"} 