import os
import logging
from typing import Dict, Any, Optional
from app.instagram_toolkit.fetch_ig_data import fetch_ig_data

logger = logging.getLogger(__name__)

async def fetch_media_by_id(media_id: str) -> Dict[str, Any]:
    """
    Fetch a specific Instagram media by ID using the Instagram Graph API.
    
    Args:
        media_id: The ID of the Instagram media to fetch
        
    Returns:
        Dict containing the media data or error information
    """
    try:
        # Instagram media IDs in the Graph API can be in different formats
        # Sometimes they need to be prefixed with the account ID
        account_id = os.environ.get("INSTAGRAM_ACCOUNT_ID")
        
        # Try with the original media ID first
        endpoint = f"{media_id}"
        params = {
            "fields": "id,caption,media_type,media_url,permalink,thumbnail_url,username,timestamp,like_count,comments_count"
        }
        
        try:
            # First attempt with the provided media ID
            logger.info(f"Fetching Instagram media with ID: {media_id}")
            return await fetch_ig_data(endpoint, params)
        except Exception as e:
            if account_id and '_' not in media_id:
                # If that fails and we have an account ID, try with the account ID prefix
                formatted_id = f"{account_id}_{media_id}"
                logger.info(f"Retrying with formatted ID: {formatted_id}")
                endpoint = f"{formatted_id}"
                return await fetch_ig_data(endpoint, params)
            else:
                # If we don't have an account ID or the media ID already has a prefix, re-raise the exception
                raise e
    except Exception as e:
        logger.error(f"Error fetching Instagram media {media_id}: {str(e)}")
        return {"error": {"message": str(e), "media_id": media_id}}

async def fetch_media_insights(media_id: str) -> Dict[str, Any]:
    """
    Fetch insights for a specific Instagram media by ID.
    
    Args:
        media_id: The ID of the Instagram media to fetch insights for
        
    Returns:
        Dict containing the media insights data or error information
    """
    try:
        # Instagram media IDs in the Graph API can be in different formats
        # Sometimes they need to be prefixed with the account ID
        account_id = os.environ.get("INSTAGRAM_ACCOUNT_ID")
        
        # Try with the original media ID first
        endpoint = f"{media_id}/insights"
        params = {
            "metric": "engagement,impressions,reach,saved"
        }
        
        try:
            # First attempt with the provided media ID
            logger.info(f"Fetching Instagram insights for media ID: {media_id}")
            return await fetch_ig_data(endpoint, params)
        except Exception as e:
            if account_id and '_' not in media_id:
                # If that fails and we have an account ID, try with the account ID prefix
                formatted_id = f"{account_id}_{media_id}"
                logger.info(f"Retrying insights with formatted ID: {formatted_id}")
                endpoint = f"{formatted_id}/insights"
                return await fetch_ig_data(endpoint, params)
            else:
                # If we don't have an account ID or the media ID already has a prefix, re-raise the exception
                raise e
    except Exception as e:
        logger.error(f"Error fetching Instagram insights for media {media_id}: {str(e)}")
        return {"error": {"message": str(e), "media_id": media_id}}

async def fetch_media_comments(media_id: str) -> Dict[str, Any]:
    """
    Fetch comments for a specific Instagram media by ID.
    
    Args:
        media_id: The ID of the Instagram media to fetch comments for
        
    Returns:
        Dict containing the media comments data or error information
    """
    try:
        # Instagram media IDs in the Graph API can be in different formats
        # Sometimes they need to be prefixed with the account ID
        account_id = os.environ.get("INSTAGRAM_ACCOUNT_ID")
        
        # Try with the original media ID first
        endpoint = f"{media_id}/comments"
        params = {
            "fields": "username,text,timestamp,like_count"
        }
        
        try:
            # First attempt with the provided media ID
            logger.info(f"Fetching Instagram comments for media ID: {media_id}")
            return await fetch_ig_data(endpoint, params)
        except Exception as e:
            if account_id and '_' not in media_id:
                # If that fails and we have an account ID, try with the account ID prefix
                formatted_id = f"{account_id}_{media_id}"
                logger.info(f"Retrying comments with formatted ID: {formatted_id}")
                endpoint = f"{formatted_id}/comments"
                return await fetch_ig_data(endpoint, params)
            else:
                # If we don't have an account ID or the media ID already has a prefix, re-raise the exception
                raise e
    except Exception as e:
        logger.error(f"Error fetching Instagram comments for media {media_id}: {str(e)}")
        return {"error": {"message": str(e), "media_id": media_id}}
