import logging
from typing import Dict, Any, List
import httpx
from app.instagram_toolkit.fetch_ig_data import fetch_ig_data

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)

async def fetch_media_data(access_token: str) -> Dict[str, Any]:
    """
    Fetch first page of media data from Instagram Graph API using the provided access token.
    No pagination handling - only fetches first 25 posts and returns next URL for lazy loading.
    Args:
        access_token: The user's Instagram access token
    Returns:
        Dictionary containing first page of media data with next URL for pagination
    """
    endpoint = "me/media"
    # Fetch all fields that might be needed for any media type
    params = {
        "fields": "id,caption,media_type,media_url,permalink,thumbnail_url,timestamp,username,like_count,comments_count,children{media_type,media_url,thumbnail_url}",
    }
    
    # Get only the first page
    response = await fetch_ig_data(endpoint, params, access_token)
    
    # Process each post to determine correct media type
    processed_posts = []
    if "data" in response:
        for post in response["data"]:
            processed_post = process_media_type(post)
            processed_posts.append(processed_post)
        
        logger.info(f"[fetch_media_data] Fetched first page: {len(processed_posts)} posts.")
    
    # Return first page data with paging info for next URL
    return {
        "data": processed_posts,
        "paging": response.get("paging", {})
    }

async def fetch_instagram_posts_with_next_url(next_url: str) -> Dict[str, Any]:
    """
    Fetch Instagram posts using the next URL from pagination.
    This is used for lazy loading additional posts.
    Args:
        next_url: The complete next URL from Instagram's paging response
    Returns:
        Dictionary containing posts data and next URL for further pagination
    """
    logger.info(f"[fetch_instagram_posts_with_next_url] Fetching next page: {next_url}")
    
    try:
        async with httpx.AsyncClient() as client:
            response = await client.get(next_url)
            
            # If we get an error response, try to extract the error details
            if response.status_code >= 400:
                error_data = {}
                try:
                    error_data = response.json()
                except Exception:
                    error_data = {"raw_response": response.text[:500]}
                
                error_msg = f"Instagram API error: {response.status_code} - {error_data}"
                logger.error(f"{error_msg} for next_url: {next_url}")
                
                # Raise an exception with detailed error information
                raise httpx.HTTPStatusError(
                    message=error_msg,
                    request=response.request,
                    response=response
                )
            
            # Parse the response
            data = response.json()
            
            # Process each post to determine correct media type
            processed_posts = []
            if "data" in data:
                for post in data["data"]:
                    processed_post = process_media_type(post)
                    processed_posts.append(processed_post)
                
                logger.info(f"[fetch_instagram_posts_with_next_url] Fetched {len(processed_posts)} posts from next page.")
            
            # Return processed data with paging info
            return {
                "data": processed_posts,
                "paging": data.get("paging", {})
            }
            
    except httpx.HTTPStatusError as e:
        # Re-raise HTTP errors to be caught by the caller
        raise e
    except Exception as e:
        # Log and re-raise other exceptions
        logger.error(f"Error fetching Instagram posts from next URL: {str(e)}")
        raise e

def process_media_type(post: Dict[str, Any]) -> Dict[str, Any]:
    """
    Process a post to determine the correct media type based on permalink.
    Instagram returns both REELS and VIDEO as "VIDEO", but we can differentiate using permalink.
    """
    media_type = post.get("media_type", "IMAGE")
    permalink = post.get("permalink", "")
    
    # If it's a VIDEO type, check if it's actually a REEL
    if media_type == "VIDEO" and "/reel/" in permalink:
        post["media_type"] = "REELS"
        logger.info(f"Detected REEL from permalink: {permalink}")
    
    return post