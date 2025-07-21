import json
import time
from typing import Dict, Any, Optional
import asyncio
import os
import logging
from datetime import datetime, timedelta, timezone

from app.agents.instagram.instagram_activity import analyze_instagram_activity
from app.instagram_toolkit.fetch_stories import fetch_stories
from app.instagram_toolkit.fetch_media_data import fetch_media_data
from app.convex_toolkit.api.insta_convex import (
    get_instagram_post,
    get_instagram_tokens,
    store_instagram_tracker_analysis,
)

logger = logging.getLogger(__name__)

async def analyze_post(post_id: str, user_id: str) -> Dict[str, Any]:
    """
    Enhanced analysis of an Instagram post using comprehensive data.
    
    Args:
        post_id: The ID of the Instagram post to analyze
        user_id: The user ID to fetch the post for
        
    Returns:
        Dictionary containing the comprehensive analysis results
    """
    try:
        # Fetch post data from Convex
        logger.info(f"Fetching post data for post ID: {post_id}")
        post_response = await get_instagram_post(user_id, post_id)
        logger.info(f"[runner.py] Post response received for post ID {post_id}")
        
        if not post_response.get("success"):
            error_msg = post_response.get("error", "Unknown error")
            logger.error(f"Error fetching Instagram post {post_id}: {error_msg}")
            return {
                "error": f"Error from Convex API: {error_msg}",
                "post_id": post_id,
                "user_id": user_id
            }
        
        # Extract the Instagram post object and media_type from the row
        row = post_response.get("post", {})
        post_data = row.get("data", {})
        media_type = row.get("mediaType")
        logger.info(f"Successfully fetched post data for post ID: {post_id}")
        
        # Debug logging for data being sent to the agent
        logger.debug(f"[ANALYZE_POST] post_data for post ID {post_id}: {json.dumps(post_data, indent=2)[:1000]}")
        logger.debug(f"[ANALYZE_POST] media_type for post ID {post_id}: {media_type}")
        
        # Run the enhanced analysis through the instagram_post_agent
        from app.agents.instagram.instagram_post import analyze_instagram_post
        
        # Fetch persona data for personalized analysis
        persona_data = None
        try:
            from app.convex_toolkit.api.persona_convex import get_persona_convex
            persona_data = await get_persona_convex(user_id)
            if persona_data:
                logger.info(f"Fetched persona data for user {user_id}")
            else:
                logger.info(f"No persona data found for user {user_id}")
        except Exception as e:
            logger.warning(f"Failed to fetch persona data: {str(e)}")
        
        # Run enhanced analysis with user_id for Instagram account data
        analysis = await analyze_instagram_post(
            post_data=post_data, 
            media_type=media_type, 
            persona_data=persona_data,
            user_id=user_id  # Pass user_id to fetch Instagram account data
        )
        
        # Return the comprehensive analysis results
        return {
            "success": True,
            "post_id": post_id,
            "user_id": user_id,
            "analysis": analysis
        }
            
    except Exception as e:
        logger.error(f"Error analyzing post {post_id}: {str(e)}")
        return {
            "error": f"Error analyzing post: {str(e)}",
            "post_id": post_id,
            "user_id": user_id
        }
    
async def user_analytics(user_id: str) -> Dict[str, Any]:
    """
    Analyze an Instagram user's post activity using the provided user ID.
    """
    try:
        logger.info(f"[DEBUG] Starting user_analytics for user_id: {user_id}")
        
        # Get Instagram tokens
        token_response = await get_instagram_tokens(user_id)
        logger.debug(f"[DEBUG] Token response: {json.dumps(token_response, indent=2)}")
        
        if not token_response.get("success"):
            logger.error(f"[DEBUG] Failed to fetch Instagram tokens: {token_response.get('error')}")
            return {
                "error": f"Failed to fetch Instagram tokens: {token_response.get('error')}",
                "user_id": user_id
            }
            
        # Get instagramAccountId from token data
        token_data = token_response.get("data", {}).get("tokens", {})
        instagram_account_id = token_data.get('instagramAccountId')
        logger.debug(f"[DEBUG] Instagram account ID: {instagram_account_id}")
        
        if not instagram_account_id:
            logger.error(f"[DEBUG] No instagramAccountId found in token data for user {user_id}")
            return {
                "error": "No instagramAccountId found in token data",
                "user_id": user_id
            }
        
        # Get the access token from the token data
        access_token = token_data.get('accessToken')
        if not access_token:
            logger.error(f"[DEBUG] No access token found in token data for user {user_id}")
            return {
                "error": "No access token found in token data",
                "user_id": user_id
            }
            
        logger.info(f"[DEBUG] Successfully retrieved access token for user {user_id}")
        
        # Fetch media data for content activity analysis
        logger.info(f"[DEBUG] Fetching media data for user ID: {user_id}")
        media_data = await fetch_media_data(access_token)
        logger.debug(f"[DEBUG] Media data response: {json.dumps(media_data, indent=2)}")
        
        # Fetch stories data
        logger.info(f"[DEBUG] Fetching stories data for user ID: {user_id}")
        stories_data = await fetch_stories(access_token)
        logger.debug(f"[DEBUG] Stories data response: {stories_data}")
        
        if 'error' in stories_data:
            logger.error(f"[DEBUG] Error fetching stories data for {user_id}: {stories_data.get('error')}")
            stories_data = {}
        
        if 'error' in media_data:
            error_msg = media_data.get('error', 'Unknown error')
            logger.error(f"[DEBUG] Error fetching Instagram media data for {user_id}: {error_msg}")
            logger.error(f"[DEBUG] Full media_data response: {media_data}")
            return {
                "error": f"Error from Instagram API: {error_msg}",
                "user_id": user_id,
                "api_response": media_data
            }
        
        # Process media data for last post dates and posting frequency
        if media_data and 'data' in media_data:
            logger.debug(f"[DEBUG] Processing {len(media_data['data'])} media items")
            
            from app.instagram_toolkit.utils.activity_processor import process_instagram_activity_data
            
            # Process posts into activity data using the utility function
            activity_data = process_instagram_activity_data(media_data['data'], user_id)
            
            # Log final activity data before analysis
            logger.debug(f"[DEBUG] Final activity_data before analysis: {json.dumps(activity_data, indent=2)}")
        
        # Run the analysis through the instagram_activity_agent
        logger.info("[DEBUG] Running analysis through instagram_activity_agent")
        analysis = await analyze_instagram_activity(activity_data)
        logger.debug(f"[DEBUG] Analysis result: {json.dumps(analysis, indent=2)}")
        
        # Store the analysis in Convex
        logger.info(f"[DEBUG] Storing analysis in Convex for user ID: {user_id}")
        logger.debug(f"[DEBUG] Data being sent to Convex: {json.dumps(analysis, indent=2)}")
        store_response = await store_instagram_tracker_analysis(
            user_id=user_id,
            instagram_account_id=instagram_account_id,
            analysis=analysis
        )
        logger.debug(f"[DEBUG] Store response: {json.dumps(store_response, indent=2)}")
        
        if not store_response.get("success"):
            logger.error(f"[DEBUG] Error storing analysis in Convex: {store_response.get('error')}")
        
        # Prepare final response
        final_response = {
            "success": True,
            "user_id": user_id,
            "analysis": {
                "content": {
                    "last_post": activity_data["last_post"],
                    "posting_frequency": activity_data["posting_frequency"],
                    "media_distribution": activity_data["media_distribution"]
                }
            },
            "source": "new_analysis"
        }
        logger.debug(f"[DEBUG] Final response being sent to frontend: {json.dumps(final_response, indent=2)}")
        
        return final_response
            
    except Exception as e:
        logger.error(f"[DEBUG] Error in user_analytics for user {user_id}: {str(e)}")
        return {
            "error": f"Error in user analytics: {str(e)}",
            "user_id": user_id
        }