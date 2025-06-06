from typing import Dict, Any
import logging
from app.instagram_toolkit.fetch_ig_data import fetch_ig_data

logger = logging.getLogger(__name__)

async def fetch_post_insights(media_id: str, access_token: str) -> Dict[str, Any]:
    """
    Fetch post insights from Instagram Graph API using the provided access token.
    Args:
        media_id: The ID of the Instagram media to fetch insights for
        access_token: The Instagram access token to use for the API call
    Returns:
        Dictionary containing post insights data
    """
    try:
        if not access_token:
            logger.error("No access token provided to fetch_post_insights")
            return {"error": "No access token provided"}

        if not media_id:
            logger.error("No media ID provided to fetch_post_insights")
            return {"error": "No media ID provided"}

        # Fetch post insights from Instagram Graph API
        endpoint = f"{media_id}/insights"
        params = {
            "metric": "impressions,shares,comments,likes,saved,total_interactions,follows,profile_visits,profile_activity,reach,views"
        }
        
        insights_data = await fetch_ig_data(endpoint, params, access_token)
        logger.info(f"Successfully fetched post insights from Instagram API: {insights_data}")
        return insights_data
            
    except Exception as e:
        logger.error(f"Error fetching post insights: {str(e)}")
        return {"error": f"Error fetching post insights: {str(e)}"} 