from typing import Dict, Any
import logging
from app.instagram_toolkit.fetch_ig_data import fetch_ig_data

logger = logging.getLogger(__name__)

async def fetch_stories(access_token: str) -> Dict[str, Any]:
    """
    Fetch stories from Instagram Graph API using the provided access token.
    Args:
        access_token: The Instagram access token to use for the API call
    Returns:
        Dictionary containing stories data
    """
    try:
        if not access_token:
            logger.error("No access token provided to fetch_stories")
            return {"error": "No access token provided"}

        # Fetch stories from Instagram Graph API
        endpoint = "me/stories"
        params = {
            "fields": "id,media_type,media_url,timestamp"
        }
        
        stories_data = await fetch_ig_data(endpoint, params, access_token)
        logger.info(f"Successfully fetched stories from Instagram API: {stories_data}")
        return stories_data
            
    except Exception as e:
        logger.error(f"Error fetching stories: {str(e)}")
        return {"error": f"Error fetching stories: {str(e)}"} 