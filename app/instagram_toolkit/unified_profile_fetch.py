from typing import Dict, Any, Optional
import logging
import time
from app.instagram_toolkit.fetch_user_data import fetch_user_data
from app.instagram_toolkit.fetch_profile_insights import fetch_profile_insights
from app.convex_toolkit.api.insta_convex import store_instagram_profile_data, update_instagram_token

logger = logging.getLogger(__name__)

async def unified_profile_fetch_and_store(
    user_id: str,
    access_token: str,
    expires_at: int = 0,
    scope: Optional[list] = None
) -> Dict[str, Any]:
    """
    Unified function to fetch Instagram profile data, insights, breakdowns and store everything 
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
        
        # 1. Fetch unified profile data (profile + basic insights)
        profile_data = await fetch_user_data(access_token)
        
        if profile_data.get("error"):
            return {
                "success": False,
                "error": f"Failed to fetch profile data: {profile_data.get('error')}"
            }
        
        # Initialize empty insights since fetch_user_data doesn't return insights
        insights_raw = {"data": []}
        
        # Validate profile data
        instagram_id = profile_data.get("id")
        username = profile_data.get("username")
        
        if not instagram_id or not username:
            return {
                "success": False,
                "error": "Missing required Instagram ID or username from profile data"
            }
        
        # 2. Fetch breakdown data using the dedicated function
        logger.info("Fetching breakdown data...")
        breakdown_data = await fetch_profile_insights(
            access_token=access_token,
            metrics=["reach", "follower_count", "engaged_audience_demographics", "reached_audience_demographics"],
            period="day",
            include_breakdowns=True
        )
        
        # 3. Process insights and breakdown data
        processed_data = process_profile_insights_and_breakdowns(insights_raw.get("data", []), breakdown_data)
        
        # 4. Prepare token data
        token_data = {
            "accessToken": access_token,
            "expiryDate": expires_at,
            "scope": " ".join(scope if scope is not None else ["basic", "instagram_basic"]),
            "lastRefreshed": int(time.time() * 1000)
        }
        
        # 5. Store everything in the consolidated instagramAccounts table
        store_result = await store_instagram_profile_data(
            user_id=user_id,
            instagram_id=instagram_id,
            profile_data=profile_data,
            username=username,
            token_data=token_data,
            age_breakdown=processed_data.get("age_breakdown", []) or [],
            city_breakdown=processed_data.get("city_breakdown", []) or [],
            contact_button_type_breakdown=processed_data.get("contact_button_type_breakdown", []) or [],
            country_breakdown=processed_data.get("country_breakdown", []) or [],
            follow_type_breakdown=processed_data.get("follow_type_breakdown", []) or [],
            gender_breakdown=processed_data.get("gender_breakdown", []) or [],
            media_product_type_breakdown=processed_data.get("media_product_type_breakdown", []) or [],
            insights=processed_data.get("insights"),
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
            "insights_stored": processed_data.get("insights") is not None,
            "breakdowns_stored": any([
                processed_data.get("age_breakdown"),
                processed_data.get("city_breakdown"),
                processed_data.get("country_breakdown"),
                processed_data.get("gender_breakdown")
            ]),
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

def process_profile_insights_and_breakdowns(insights_data: list, breakdown_data: Dict[str, Any]) -> Dict[str, Any]:
    """
    Process raw Instagram insights data and breakdown data into the expected format for storage.
    This includes both basic insights and breakdown data.
    
    Args:
        insights_data: Raw insights data from Instagram API
        breakdown_data: Breakdown data from fetch_profile_insights
        
    Returns:
        Processed insights and breakdowns dictionary
    """
    try:
        processed_data = {
            "insights": {
                "period": "days_28",
                "lastUpdated": int(time.time() * 1000)
            },
            "age_breakdown": [],
            "city_breakdown": [],
            "contact_button_type_breakdown": [],
            "country_breakdown": [],
            "follow_type_breakdown": [],
            "gender_breakdown": [],
            "media_product_type_breakdown": []
        }
        
        # Process basic insights data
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
                processed_data["insights"]["reach"] = value
            elif name == "profile_views":
                processed_data["insights"]["profile_views"] = value
            elif name == "website_clicks":
                processed_data["insights"]["website_clicks"] = value
            elif name == "follower_count":
                processed_data["insights"]["follower_count"] = value
        
        # Process breakdown data
        if breakdown_data and "data" in breakdown_data:
            for metric_data in breakdown_data["data"]:
                metric_name = metric_data.get("name")
                values = metric_data.get("values", [])
                
                if not metric_name or not values:
                    continue
                
                # Process breakdowns based on metric name
                if metric_name in ["reach", "follower_count"]:
                    for value_data in values:
                        breakdowns = value_data.get("breakdowns", [])
                        for breakdown in breakdowns:
                            breakdown_type = breakdown.get("dimension")
                            breakdown_values = breakdown.get("values", [])
                            
                            if breakdown_type == "age":
                                processed_data["age_breakdown"].extend(breakdown_values)
                            elif breakdown_type == "city":
                                processed_data["city_breakdown"].extend(breakdown_values)
                            elif breakdown_type == "country":
                                processed_data["country_breakdown"].extend(breakdown_values)
                            elif breakdown_type == "gender":
                                processed_data["gender_breakdown"].extend(breakdown_values)
                            elif breakdown_type == "follow_type":
                                processed_data["follow_type_breakdown"].extend(breakdown_values)
                            elif breakdown_type == "media_product_type":
                                processed_data["media_product_type_breakdown"].extend(breakdown_values)
                            elif breakdown_type == "contact_button_type":
                                processed_data["contact_button_type_breakdown"].extend(breakdown_values)
        
        # Only return insights if we have at least one metric
        if len(processed_data["insights"]) <= 2:  # Only period and lastUpdated
            processed_data["insights"] = None
        
        logger.info(f"Processed insights and breakdowns: {len([k for k, v in processed_data.items() if v and k != 'insights'])} breakdowns")
        return processed_data
        
    except Exception as e:
        logger.error(f"Error processing profile insights and breakdowns: {str(e)}")
        return {
            "insights": None,
            "age_breakdown": [],
            "city_breakdown": [],
            "contact_button_type_breakdown": [],
            "country_breakdown": [],
            "follow_type_breakdown": [],
            "gender_breakdown": [],
            "media_product_type_breakdown": []
        } 