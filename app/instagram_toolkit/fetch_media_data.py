import logging
from typing import Dict, Any, List
import httpx
from app.instagram_toolkit.fetch_ig_data import fetch_ig_data

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)

async def fetch_media_data(access_token: str) -> Dict[str, Any]:
    """
    Fetch all media data from Instagram Graph API using the provided access token.
    Handles pagination to collect all posts.
    Args:
        access_token: The user's Instagram access token
    Returns:
        Dictionary containing all media data including timestamps
    """
    endpoint = "me/media"
    params = {
        "fields": "id,caption,media_type,media_url,permalink,thumbnail_url,timestamp,username,like_count,comments_count,children{media_type,media_url,thumbnail_url}",
    }
    
    all_posts = []
    
    # Get initial response
    response = await fetch_ig_data(endpoint, params, access_token)
    
    # Add initial posts to our collection
    if "data" in response:
        all_posts.extend(response["data"])
        logger.info(f"[fetch_media_data] Fetched initial {len(response['data'])} posts.")
    
    # Check for pagination
    while "paging" in response and "next" in response["paging"]:
        next_url = response["paging"]["next"]
        logger.info(f"[fetch_media_data] Fetching next page: {next_url}")
        # Make direct request to next page URL
        async with httpx.AsyncClient() as client:
            next_response = await client.get(next_url)
            next_response.raise_for_status()
            response = next_response.json()
            if "data" in response:
                all_posts.extend(response["data"])
                logger.info(f"[fetch_media_data] Fetched {len(response['data'])} more posts. Total: {len(all_posts)}")
    
    logger.info(f"[fetch_media_data] Finished fetching all media. Total posts collected: {len(all_posts)}")
    # Return all posts in the same format as the original response
    return {
        "data": all_posts,
        "paging": response.get("paging", {})
    }