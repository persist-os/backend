import logging
from typing import Dict, Any, Optional
from app.convex_toolkit.api.base import call_convex_api
from app.config import CONVEX_HTTP_URL

logger = logging.getLogger(__name__)

class CollisionDetectionError(Exception):
    """Raised when account collision is detected"""
    pass

async def check_instagram_collision(instagram_id: str) -> Dict[str, Any]:
    """
    Check if Instagram account ID already exists in Convex
    
    Args:
        instagram_id: Instagram account ID to check
        
    Returns:
        Dict with collision status and details
        
    Raises:
        CollisionDetectionError: If account already exists
    """
    if not CONVEX_HTTP_URL:
        raise Exception("CONVEX_HTTP_URL not configured")
    
    try:
        logger.info(f"Checking Instagram collision for account ID: {instagram_id}")
        
        # Query Convex directly via HTTP API
        api_response = await call_convex_api(
            "api/collision/instagram", 
            method="GET",
            args={"instagramAccountId": instagram_id}
        )
        
        if not api_response.get("success"):
            logger.error(f"API call failed: {api_response.get('message')}")
            # In case of API error, allow connection (fail open)
            return {"collision": False, "instagram_id": instagram_id, "error": api_response.get('message')}
        
        response = api_response.get("data", {})
        
        if response.get("hasCollision"):
            existing_account = response.get("existingAccount", {})
            username = existing_account.get("username", "unknown")
            error_msg = f"Instagram account @{username} is already connected to another Content account."
            
            logger.warning(f"Instagram collision detected: {instagram_id} already connected to user {existing_account.get('userId')}")
            
            raise CollisionDetectionError(error_msg)
            
        logger.info(f"No collision detected for Instagram account: {instagram_id}")
        return {"collision": False, "instagram_id": instagram_id}
        
    except CollisionDetectionError:
        raise
    except Exception as e:
        logger.error(f"Error checking Instagram collision for {instagram_id}: {str(e)}")
        # In case of error, allow connection (fail open)
        return {"collision": False, "instagram_id": instagram_id, "error": str(e)}

async def check_youtube_collision(channel_id: str) -> Dict[str, Any]:
    """
    Check if YouTube channel ID already exists in Convex
    
    Args:
        channel_id: YouTube channel ID to check
        
    Returns:
        Dict with collision status and details
        
    Raises:
        CollisionDetectionError: If channel already exists
    """
    if not CONVEX_HTTP_URL:
        raise Exception("CONVEX_HTTP_URL not configured")
    
    try:
        logger.info(f"Checking YouTube collision for channel ID: {channel_id}")
        
        api_response = await call_convex_api(
            "api/collision/youtube",
            method="GET", 
            args={"channelId": channel_id}
        )
        
        if not api_response.get("success"):
            logger.error(f"API call failed: {api_response.get('message')}")
            # In case of API error, allow connection (fail open)
            return {"collision": False, "channel_id": channel_id, "error": api_response.get('message')}
        
        response = api_response.get("data", {})
        
        if response.get("hasCollision"):
            existing_account = response.get("existingAccount", {})
            channel_title = existing_account.get("channelTitle", "Unknown Channel")
            error_msg = f"YouTube channel '{channel_title}' is already connected to another Content account."
            
            logger.warning(f"YouTube collision detected: {channel_id} already connected to user {existing_account.get('userId')}")
            
            raise CollisionDetectionError(error_msg)
            
        logger.info(f"No collision detected for YouTube channel: {channel_id}")
        return {"collision": False, "channel_id": channel_id}
        
    except CollisionDetectionError:
        raise
    except Exception as e:
        logger.error(f"Error checking YouTube collision for {channel_id}: {str(e)}")
        # In case of error, allow connection (fail open)
        return {"collision": False, "channel_id": channel_id, "error": str(e)}

async def check_gmail_collision(email: str) -> Dict[str, Any]:
    """
    Check if Gmail email already exists in Convex
    
    Args:
        email: Gmail email address to check
        
    Returns:
        Dict with collision status and details
        
    Raises:
        CollisionDetectionError: If email already exists
    """
    if not CONVEX_HTTP_URL:
        raise Exception("CONVEX_HTTP_URL not configured")
    
    try:
        logger.info(f"Checking Gmail collision for email: {email}")
        
        api_response = await call_convex_api(
            "api/collision/gmail",
            method="GET",
            args={"email": email}
        )
        
        if not api_response.get("success"):
            logger.error(f"API call failed: {api_response.get('message')}")
            # In case of API error, allow connection (fail open)
            return {"collision": False, "email": email, "error": api_response.get('message')}
        
        response = api_response.get("data", {})
        
        if response.get("hasCollision"):
            existing_account = response.get("existingAccount", {})
            error_msg = f"Gmail account {email} is already connected to another Content account."
            
            logger.warning(f"Gmail collision detected: {email} already connected to user {existing_account.get('userId')}")
            
            raise CollisionDetectionError(error_msg)
            
        logger.info(f"No collision detected for Gmail account: {email}")
        return {"collision": False, "email": email}
        
    except CollisionDetectionError:
        raise
    except Exception as e:
        logger.error(f"Error checking Gmail collision for {email}: {str(e)}")
        # In case of error, allow connection (fail open)
        return {"collision": False, "email": email, "error": str(e)} 