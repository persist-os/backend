from typing import Dict, Any
import logging
from datetime import datetime
from app.instagram_toolkit.fetch_ig_data import fetch_ig_data

logger = logging.getLogger(__name__)

def transform_post_insights(insights_data: Dict[str, Any]) -> Dict[str, Any]:
    """Transform Instagram post insights data to match our schema."""
    logger.info("=== Starting Post Insights Transformation ===")
    logger.info(f"Input insights data: {insights_data}")
    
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
        "views": 0,
        # Reels-specific metrics
        "ig_reels_avg_watch_time": 0,
        "ig_reels_video_view_total_time": 0
    }

    if "data" in insights_data:
        logger.info(f"Found {len(insights_data['data'])} metrics in insights data")
        for metric in insights_data["data"]:
            name = metric.get("name")
            if name and "values" in metric and metric["values"]:
                value = metric["values"][0].get("value", 0)
                logger.info(f"Processing metric: {name} = {value}")
                
                # Map API metric names to our schema
                metric_mapping = {
                    "shares": "shares",
                    "comments": "comments", 
                    "likes": "likes",
                    "saved": "saved",
                    "total_interactions": "total_interactions",
                    "reach": "reach",
                    "views": "views",
                    "impressions": "impressions",
                    "profile_visits": "profile_visits",
                    "profile_activity": "profile_activity",
                    "follows": "follows",
                    "ig_reels_avg_watch_time": "ig_reels_avg_watch_time",
                    "ig_reels_video_view_total_time": "ig_reels_video_view_total_time"
                }
                
                if name in metric_mapping:
                    transformed[metric_mapping[name]] = value
                    logger.info(f"✓ Mapped {name} to {metric_mapping[name]} with value {value}")
                else:
                    logger.warning(f"✗ No mapping found for metric: {name}")

    logger.info("=== Final Transformed Insights ===")
    for key, value in transformed.items():
        logger.info(f"  {key}: {value}")
    logger.info("=== End of Transformation ===\n")

    return transformed

async def fetch_post_insights(media_id: str, access_token: str) -> Dict[str, Any]:
    """
    Fetch post insights from Instagram Graph API using the provided access token.
    Uses different metrics based on media type as per Instagram API requirements.
    Args:
        media_id: The ID of the Instagram media to fetch insights for
        access_token: The Instagram access token to use for the API call
    Returns:
        Dictionary containing post insights data
    """
    logger.info(f"\n=== Starting Post Insights Fetch for media_id: {media_id} ===")
    try:
        if not access_token:
            logger.error("❌ No access token provided to fetch_post_insights")
            return {"error": "No access token provided"}

        if not media_id:
            logger.error("❌ No media ID provided to fetch_post_insights")
            return {"error": "No media ID provided"}

        logger.info(f"🔍 Fetching insights for post {media_id}")
        
        # First, get the media type and permalink to determine which metrics to request
        media_endpoint = f"{media_id}"
        media_params = {"fields": "media_type,permalink"}
        logger.info(f"Fetching media type from endpoint: {media_endpoint}")
        media_data = await fetch_ig_data(media_endpoint, media_params, access_token)
        
        if "error" in media_data:
            logger.warning(f"❌ Could not determine media type for post {media_id}: {media_data['error']}")
            return transform_post_insights({"data": []})

        media_type = media_data.get("media_type", "IMAGE")
        permalink = media_data.get("permalink", "")
        
        # Determine if it's a REEL (Instagram returns both as VIDEO)
        if media_type == "VIDEO" and "/reel/" in permalink:
            actual_media_type = "REELS"
        else:
            actual_media_type = media_type
            
        logger.info(f"📝 Post {media_id} is of type: {actual_media_type}")
        
        # Define metrics based on actual media type as per Instagram API docs
        metrics = get_metrics_for_media_type(actual_media_type)
        logger.info(f"📊 Requesting metrics: {metrics}")

        # Fetch insights for each metric group
        all_insights = {"data": []}
        for metric_group in metrics:
            try:
                endpoint = f"{media_id}/insights"
                params = {"metric": metric_group}
                logger.info(f"🔍 Fetching metric group: {metric_group}")
                insights_data = await fetch_ig_data(endpoint, params, access_token)
                
                if "data" in insights_data:
                    logger.info(f"✅ Received {len(insights_data['data'])} metrics for group {metric_group}")
                    all_insights["data"].extend(insights_data["data"])
                else:
                    logger.warning(f"⚠️ No data received for metric group {metric_group}")
            except Exception as e:
                logger.warning(f"❌ Error fetching metrics {metric_group} for post {media_id}: {str(e)}")
                continue

        # Log the raw insights data
        logger.info(f"📦 Raw insights data: {all_insights}")

        # Transform the combined insights data
        transformed_data = transform_post_insights(all_insights)
        
        logger.info(f"=== Final Insights Summary for post {media_id} ===")
        for key, value in transformed_data.items():
            logger.info(f"  {key}: {value}")
        logger.info("=== End of Insights Fetch ===\n")
            
        return transformed_data
            
    except Exception as e:
        logger.error(f"❌ Error fetching post insights for post {media_id}: {str(e)}")
        # Return default transformed data with all metrics set to 0
        return transform_post_insights({"data": []})

def get_metrics_for_media_type(media_type: str) -> list:
    """
    Get the appropriate metrics for each media type based on Instagram API requirements.
    
    Args:
        media_type: The media type (IMAGE, VIDEO, REELS, CAROUSEL_ALBUM)
        
    Returns:
        List of metric names available for this media type
    """
    if media_type == "VIDEO":
        # Video metrics
        return ["impressions", "reach", "likes", "comments", "saved", "shares", "total_interactions", "profile_visits", "profile_activity", "views", "follows"]
    elif media_type == "REELS":
        # Reels metrics (no impressions, but has reels-specific metrics)
        return ["reach", "likes", "comments", "saved", "shares", "total_interactions", "views", "ig_reels_avg_watch_time", "ig_reels_video_view_total_time"]
    elif media_type == "CAROUSEL_ALBUM":
        # Carousel metrics (no impressions)
        return ["reach", "likes", "comments", "saved", "shares", "total_interactions", "profile_visits", "profile_activity", "views", "follows"]
    else:  # IMAGE
        # Image metrics (includes impressions)
        return ["impressions", "reach", "likes", "comments", "saved", "shares", "total_interactions", "profile_visits", "profile_activity", "views", "follows"]