from typing import Dict, Any
import logging
from datetime import datetime
from app.instagram_toolkit.fetch_ig_data import fetch_ig_data

logger = logging.getLogger(__name__)

def convert_iso_to_unix(iso_timestamp: str) -> float:
    """Convert ISO timestamp to Unix timestamp (float)."""
    try:
        dt = datetime.strptime(iso_timestamp, "%Y-%m-%dT%H:%M:%S%z")
        return dt.timestamp()
    except Exception as e:
        logger.error(f"Error converting timestamp {iso_timestamp}: {str(e)}")
        return 0.0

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
        
        # Convert timestamps to Unix format
        if "data" in stories_data:
            for story in stories_data["data"]:
                if "timestamp" in story:
                    story["timestamp"] = convert_iso_to_unix(story["timestamp"])
        
        logger.info(f"Successfully fetched stories from Instagram API: {stories_data}")
        return stories_data
            
    except Exception as e:
        logger.error(f"Error fetching stories: {str(e)}")
        return {"error": f"Error fetching stories: {str(e)}"} 