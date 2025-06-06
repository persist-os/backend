from typing import Dict, Any
import logging
from datetime import datetime
from app.instagram_toolkit.fetch_ig_data import fetch_ig_data

logger = logging.getLogger(__name__)

def transform_post_insights(insights_data: Dict[str, Any]) -> Dict[str, Any]:
    """Transform Instagram post insights data to match our schema."""
    transformed = {
        "period": "lifetime",  # Default period
        "timestamp": datetime.now().timestamp(),
        "impressions": 0,
        "reach": 0,
        "saved": 0,
        "shares": 0,
        "comments": 0,
        "likes": 0,
        "total_interactions": 0,
        "follows": 0,
        "profile_visits": 0,
        "profile_activity": 0,
        "views": 0
    }

    if "data" in insights_data:
        for metric in insights_data["data"]:
            name = metric.get("name")
            if name and "values" in metric and metric["values"]:
                value = metric["values"][0].get("value", 0)
                if name in transformed:
                    transformed[name] = value

    return transformed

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
        
        # Check if we got an error response
        if "error" in insights_data:
            logger.warning(f"No insights available for post {media_id}: {insights_data['error']}")
            # Return default transformed data with all metrics set to 0
            return transform_post_insights({"data": []})
        
        # Transform the data to match our schema
        transformed_data = transform_post_insights(insights_data)
        
        logger.info(f"Successfully fetched post insights from Instagram API: {transformed_data}")
        return transformed_data
            
    except Exception as e:
        logger.error(f"Error fetching post insights: {str(e)}")
        # Return default transformed data with all metrics set to 0
        return transform_post_insights({"data": []}) 