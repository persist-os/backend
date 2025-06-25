"""
Unified Instagram Data Fetcher

This module provides a unified approach to fetching all Instagram data
by calling both profile and media fetch modules.
"""

import logging
from typing import Dict, Any

from .unified_profile_fetch import unified_profile_fetch_and_store
from .unified_media_fetch import unified_media_fetch

logger = logging.getLogger(__name__)

async def unified_instagram_fetch(
    user_id: str,
    access_token: str,
    instagram_account_id: str,
    username: str = None,
    limit: int = 25,
    expires_at: int = 0,
    scope: list = None
) -> Dict[str, Any]:
    """
    Unified function to fetch all Instagram data by calling both profile and media modules.
    
    This function:
    1. Fetches profile data, insights, and tokens (unified_profile_fetch)
    2. Fetches media posts, insights, and comments (unified_media_fetch)
    3. Returns combined results
    
    Args:
        user_id: Convex user ID
        access_token: Instagram access token
        instagram_account_id: Instagram account ID
        username: Instagram username (optional)
        limit: Maximum number of posts to fetch
        expires_at: Token expiration timestamp
        scope: List of permission scopes
        
    Returns:
        Dict with success status and combined results
    """
    try:
        logger.info(f"Starting unified Instagram fetch for user {user_id}")
        
        # Step 1: Fetch profile data, insights, and tokens
        logger.info("Fetching profile data, insights, and tokens...")
        profile_result = await unified_profile_fetch_and_store(
            user_id=user_id,
            access_token=access_token,
            expires_at=expires_at,
            scope=scope
        )
        
        if not profile_result.get("success"):
            return {
                "success": False,
                "error": f"Failed to fetch profile data: {profile_result.get('error')}"
            }
        
        # Step 2: Fetch media posts, insights, and comments
        logger.info("Fetching media posts, insights, and comments...")
        media_result = await unified_media_fetch(
            user_id=user_id,
            access_token=access_token,
            instagram_account_id=instagram_account_id,
            limit=limit
        )
        
        if not media_result.get("success"):
            return {
                "success": False,
                "error": f"Failed to fetch media data: {media_result.get('error')}"
            }
        
        # Step 3: Combine results
        combined_result = {
            "success": True,
            "message": f"Successfully processed {media_result.get('processed', 0)} posts",
            "profile_stored": profile_result.get("profile_stored", False),
            "token_stored": profile_result.get("token_stored", False),
            "insights_stored": profile_result.get("insights_stored", False),
            "posts_processed": media_result.get("processed", 0),
            "posts_errors": media_result.get("errors", 0),
            "total_posts_fetched": media_result.get("total_fetched", 0),
            "instagram_account_id": profile_result.get("instagram_account_id"),
            "username": profile_result.get("username")
        }
        
        logger.info(f"✅ Successfully completed unified Instagram fetch for user {user_id}")
        return combined_result
        
    except Exception as e:
        logger.error(f"Error in unified Instagram fetch: {str(e)}")
        return {
            "success": False,
            "error": str(e)
        } 