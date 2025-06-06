from typing import Dict, Any
import logging
from datetime import datetime
from app.instagram_toolkit.fetch_ig_data import fetch_ig_data

logger = logging.getLogger(__name__)

def convert_iso_to_unix(iso_timestamp: str) -> float:
    """Convert ISO timestamp string to Unix timestamp (float)."""
    try:
        dt = datetime.fromisoformat(iso_timestamp.replace('Z', '+00:00'))
        return dt.timestamp()
    except Exception as e:
        logger.error(f"Error converting timestamp {iso_timestamp}: {str(e)}")
        return datetime.now().timestamp()

async def fetch_post_comments(media_id: str, access_token: str) -> Dict[str, Any]:
    """
    Fetch comments for a specific Instagram media post using the Instagram Graph API.
    Args:
        media_id: The ID of the Instagram media to fetch comments for
        access_token: The Instagram access token to use for the API call
    Returns:
        Dictionary containing comments data
    """
    try:
        if not access_token:
            logger.error("No access token provided to fetch_post_comments")
            return {"error": "No access token provided"}

        if not media_id:
            logger.error("No media ID provided to fetch_post_comments")
            return {"error": "No media ID provided"}

        # Fetch comments from Instagram Graph API
        endpoint = f"{media_id}/comments"
        params = {
            "fields": "id,text,timestamp,username,replies{id,text,username,timestamp}.limit(100)"
        }
        
        comments_data = await fetch_ig_data(endpoint, params, access_token)
        
        # Check if we got an error response
        if "error" in comments_data:
            logger.warning(f"No comments available for post {media_id}: {comments_data['error']}")
            return {"data": [], "paging": {}}
        
        # Convert timestamps to Unix format
        if "data" in comments_data:
            for comment in comments_data["data"]:
                if "timestamp" in comment:
                    comment["timestamp"] = convert_iso_to_unix(comment["timestamp"])
                if "replies" in comment and "data" in comment["replies"]:
                    for reply in comment["replies"]["data"]:
                        if "timestamp" in reply:
                            reply["timestamp"] = convert_iso_to_unix(reply["timestamp"])
        
        logger.info(f"Successfully fetched comments from Instagram API: {comments_data}")
        return comments_data
            
    except Exception as e:
        logger.error(f"Error fetching comments: {str(e)}")
        return {"data": [], "paging": {}} 