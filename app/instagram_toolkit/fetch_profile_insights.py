from typing import Dict, Any
import logging
from datetime import datetime
from app.instagram_toolkit.fetch_ig_data import fetch_ig_data

logger = logging.getLogger(__name__)

def transform_insights_data(insights_data: Dict[str, Any]) -> Dict[str, Any]:
    """Transform Instagram insights data to match our schema."""
    transformed = {
        "period": "week",  # Default period
        "timestamp": datetime.now().timestamp(),
        "impressions": 0,
        "reach": 0,
        "profile_views": 0,
        "website_clicks": 0,
        "follower_count": 0,
        "follows_count": 0,
        "media_count": 0,
        "saved_count": 0,
        "engagement_rate": 0
    }

    if "data" in insights_data:
        for metric in insights_data["data"]:
            name = metric.get("name")
            if name and "values" in metric and metric["values"]:
                value = metric["values"][0].get("value", 0)
                if name == "reach":
                    transformed["reach"] = value
                elif name == "profile_views":
                    transformed["profile_views"] = value
                elif name == "website_clicks":
                    transformed["website_clicks"] = value
                # Add other metrics as needed

    return transformed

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
        
        # Transform the data to match our schema
        transformed_data = transform_insights_data(insights_data)
        
        logger.info(f"Successfully fetched profile insights from Instagram API: {transformed_data}")
        return transformed_data
            
    except Exception as e:
        logger.error(f"Error fetching profile insights: {str(e)}")
        return {"error": f"Error fetching profile insights: {str(e)}"} 