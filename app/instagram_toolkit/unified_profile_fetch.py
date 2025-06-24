from typing import Dict, Any, Optional
import logging
import time
from app.instagram_toolkit.fetch_user_data import fetch_unified_user_profile
from app.convex_toolkit.api.insta_convex import store_instagram_profile_data, update_instagram_token

logger = logging.getLogger(__name__)

async def unified_profile_fetch_and_store(
    user_id: str,
    access_token: str,
    expires_at: int = 0,
    scope: list = None
) -> Dict[str, Any]:
    """
    Unified function to fetch Instagram profile data, insights, and store everything 
    in the consolidated instagramAccounts table.
    
    Args:
        user_id: Convex user ID
        access_token: Instagram access token
        expires_at: Token expiration timestamp
        scope: List of permission scopes
        
    Returns:
        Dictionary with success status and stored data
    """
    try:
        logger.info("Starting unified Instagram profile fetch and store...")
        
        # 1. Fetch unified profile data (profile + insights)
        unified_data = await fetch_unified_user_profile(access_token)
        
        if unified_data.get("error"):
            return {
                "success": False,
                "error": f"Failed to fetch profile data: {unified_data.get('error')}"
            }
        
        profile_data = unified_data.get("profile", {})
        insights_raw = unified_data.get("insights", {})
        
        # Validate profile data
        instagram_id = profile_data.get("id")
        username = profile_data.get("username")
        
        if not instagram_id or not username:
            return {
                "success": False,
                "error": "Missing required Instagram ID or username from profile data"
            }
        
        # 2. Process insights data into the expected format
        profile_insights = None
        if insights_raw and insights_raw.get("data"):
            profile_insights = process_profile_insights(insights_raw.get("data", []))
        
        # 3. Prepare token data
        token_data = {
            "accessToken": access_token,
            "expiryDate": expires_at,
            "scope": " ".join(scope or ["basic", "instagram_basic"]),
            "lastRefreshed": int(time.time() * 1000)
        }
        
        # 4. Store everything in the consolidated instagramAccounts table
        store_result = await store_instagram_profile_data(
            user_id=user_id,
            instagram_id=instagram_id,
            profile_data=profile_data,
            username=username,
            token_data=token_data,
            profile_insights=profile_insights,
            created_at=int(time.time() * 1000),
            updated_at=int(time.time() * 1000)
        )
        
        if not store_result.get("success"):
            return {
                "success": False,
                "error": f"Failed to store profile data: {store_result.get('error', {}).get('message', 'Unknown error')}"
            }
        
        logger.info(f"✅ Successfully stored unified Instagram profile for user {user_id}")
        
        return {
            "success": True,
            "profile_stored": True,
            "token_stored": True,
            "insights_stored": profile_insights is not None,
            "instagram_account_id": instagram_id,
            "username": username,
            "status": store_result.get("status", "unknown")
        }
        
    except Exception as e:
        logger.error(f"Error in unified profile fetch and store: {str(e)}")
        return {
            "success": False,
            "error": f"Unexpected error: {str(e)}"
        }

def process_profile_insights(insights_data: list) -> Optional[Dict[str, Any]]:
    """
    Process raw Instagram insights data into the expected format for storage.
    
    Args:
        insights_data: Raw insights data from Instagram API
        
    Returns:
        Processed insights dictionary or None if no valid data
    """
    try:
        processed_insights = {
            "period": "days_28",
            "lastUpdated": int(time.time() * 1000)
        }
        
        # Map insights data to our expected format
        for insight in insights_data:
            name = insight.get("name")
            values = insight.get("values", [])
            
            if not name or not values:
                continue
            
            # Get the most recent value
            latest_value = values[-1] if values else {}
            value = latest_value.get("value", 0)
            
            # Map to our field names
            if name == "reach":
                processed_insights["reach"] = value
            elif name == "profile_views":
                processed_insights["profile_views"] = value
            elif name == "website_clicks":
                processed_insights["website_clicks"] = value
            elif name == "follower_count":
                processed_insights["follower_count"] = value
        
        # Only return if we have at least one metric
        if len(processed_insights) > 2:  # More than just period and lastUpdated
            logger.info(f"Processed {len(processed_insights) - 2} profile insights metrics")
            return processed_insights
        
        logger.info("No valid profile insights data found")
        return None
        
    except Exception as e:
        logger.error(f"Error processing profile insights: {str(e)}")
        return None 