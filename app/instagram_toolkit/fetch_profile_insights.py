from typing import Dict, Any
import logging
from app.instagram_toolkit.fetch_ig_data import fetch_ig_data

logger = logging.getLogger(__name__)

async def fetch_profile_insights(access_token: str) -> Dict[str, Any]:
    """
    Fetch profile insights from Instagram Graph API using the provided access token.
    Args:
        access_token: The Instagram access token to use for the API call
    Returns:
        Dictionary containing profile insights data
    """
    try:
        if not access_token:
            logger.error("No access token provided to fetch_profile_insights")
            return {"error": "No access token provided"}

        # Fetch profile insights from Instagram Graph API
        endpoint = "me/insights"
        params = {
            "metric": "reach,profile_views,website_clicks",
            "period": "week"
        }
        
        insights_data = await fetch_ig_data(endpoint, params, access_token)
        logger.info(f"Successfully fetched profile insights from Instagram API: {insights_data}")
        return insights_data
            
    except Exception as e:
        logger.error(f"Error fetching profile insights: {str(e)}")
        return {"error": f"Error fetching profile insights: {str(e)}"} 