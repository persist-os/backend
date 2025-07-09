"""
Instagram Refresh Function

This module provides a focused approach to refreshing Instagram data
without using the queue system. It updates existing posts and account data.
"""

import asyncio
import logging
from typing import Dict, List, Any, Optional
from datetime import datetime
import time

from .fetch_media_data import fetch_media_data
from .fetch_user_data import fetch_user_data
from .fetch_profile_insights import fetch_profile_insights
from .fetch_post_insights import fetch_post_insights
from .fetch_post_comments import fetch_post_comments
from ..convex_toolkit.api.insta_convex import store_unified_instagram_posts, update_instagram_token

logger = logging.getLogger(__name__)

async def refresh_instagram(
    user_id: str,
    access_token: str,
    instagram_account_id: str,
    limit: int = 25
) -> Dict[str, Any]:
    """
    Refresh Instagram data without using the queue system.
    
    This function:
    1. Fetches fresh user profile data and insights
    2. Fetches first page of media posts with insights and comments
    3. Updates existing posts in the main table (no queue)
    4. Updates the Instagram account entry with fresh data
    
    Args:
        user_id: Convex user ID
        access_token: Instagram access token
        instagram_account_id: Instagram account ID
        limit: Maximum number of posts to fetch (default 25)
        
    Returns:
        Dict with success status and results
    """
    try:
        logger.info(f"Starting Instagram refresh for user {user_id}")
        
        # Step 1: Fetch fresh user profile data and insights
        logger.info("Fetching fresh user profile data...")
        profile_data = await fetch_user_data(access_token)
        
        if "error" in profile_data:
            logger.error(f"Error fetching user profile: {profile_data['error']}")
            return {
                "success": False,
                "error": "Your Instagram profile is taking a moment to load. Thanks for your patience—great content is worth waiting for!"
            }
        
        # Fetch profile insights
        logger.info("Fetching fresh profile insights...")
        profile_insights = await fetch_profile_insights(access_token)
        
        if "error" in profile_insights:
            logger.warning(f"Could not fetch profile insights: {profile_insights.get('error')}")
            profile_insights = None
        
        # Step 2: Fetch fresh media data (first page only)
        logger.info("Fetching fresh media data...")
        media_data = await fetch_media_data(access_token)
        
        if 'error' in media_data:
            logger.error(f"Error fetching Instagram media: {media_data['error']}")
            return {
                "success": False,
                "error": "Your Instagram posts are taking a moment to load. Thanks for your patience—great content is worth waiting for!"
            }
        
        posts_data = media_data.get("data", [])
        # Apply limit if specified
        if limit and len(posts_data) > limit:
            posts_data = posts_data[:limit]
        
        logger.info(f"Fetched {len(posts_data)} posts for refresh")
        
        if not posts_data:
            return {
                "success": True,
                "message": "No Instagram posts found yet—but that just means you're ahead of the curve! Keep creating amazing content and we'll be here when you're ready to analyze it.",
                "processed": 0
            }
        
        # Step 3: Process posts with insights and comments (no queue)
        logger.info(f"Processing {len(posts_data)} posts with insights and comments...")
        
        # Create tasks for parallel execution
        async def process_post(post):
            try:
                post_id = post.get('id', 'unknown')
                logger.info(f"Processing post for refresh: {post_id}")
                
                # Create base post structure
                unified_post = create_unified_post_structure(post)
                
                # Fetch insights and comments in parallel
                if post_id and post_id != 'unknown':
                    insights_task = fetch_post_insights(post_id, access_token)
                    comments_task = fetch_post_comments(post_id, access_token)
                    
                    # Execute both API calls in parallel
                    insights_data, comments_response = await asyncio.gather(
                        insights_task, 
                        comments_task,
                        return_exceptions=True
                    )
                    
                    # Process insights
                    if isinstance(insights_data, Exception):
                        logger.warning(f"Failed to fetch insights for post {post_id}: {insights_data}")
                    elif insights_data and isinstance(insights_data, dict) and not insights_data.get("error"):
                        unified_post["insights"] = format_insights_data(insights_data)
                    
                    # Process comments
                    if isinstance(comments_response, Exception):
                        logger.warning(f"Failed to fetch comments for post {post_id}: {comments_response}")
                    elif comments_response and isinstance(comments_response, dict) and not comments_response.get("error"):
                        comments_data = comments_response.get("data", [])
                        unified_post["comments"] = format_comments_data(comments_data)
                
                return unified_post
                
            except Exception as e:
                logger.error(f"Error processing post {post.get('id', 'unknown')}: {str(e)}")
                return None
        
        # Process all posts in parallel (with some concurrency control)
        semaphore = asyncio.Semaphore(10)  # Limit concurrent requests to avoid rate limiting
        
        async def process_post_with_semaphore(post):
            async with semaphore:
                return await process_post(post)
        
        # Execute all post processing in parallel
        post_tasks = [process_post_with_semaphore(post) for post in posts_data]
        post_results = await asyncio.gather(*post_tasks, return_exceptions=True)
        
        # Filter out None results and exceptions
        unified_posts = []
        for result in post_results:
            if isinstance(result, Exception):
                logger.error(f"Post processing failed: {result}")
            elif result is not None:
                unified_posts.append(result)
        
        # Step 4: Store posts directly to main table (no queue)
        logger.info(f"Storing {len(unified_posts)} posts directly to main table...")
        
        store_response = await store_unified_instagram_posts(
            user_id=user_id,
            instagram_account_id=instagram_account_id,
            posts=unified_posts,
            use_queue=False,  # Don't use queue for refresh
            move_to_main=True  # Store directly to main
        )
        
        if not store_response.get("success"):
            logger.error(f"Failed to store posts: {store_response.get('error')}")
            return {
                "success": False,
                "error": "Your Instagram posts are taking a moment to save. Thanks for your patience—great content is worth waiting for!"
            }
        
        # Extract results
        data = store_response.get("data", {})
        results = data.get("results", [])
        processed = len([r for r in results if r.get("status") in ["created", "updated"]])
        errors = len([r for r in results if r.get("status") == "error"])
        
        logger.info(f"Successfully processed {processed} posts for refresh (errors: {errors})")
        
        # Step 5: Update Instagram account with fresh data
        logger.info("Updating Instagram account with fresh data...")
        
        # Prepare token data for update
        expires_at = int(time.time()) + (24 * 60 * 60)  # 24 hours from now
        scope = ["user_profile", "user_media"]
        
        # Update the Instagram account with fresh data
        try:
            from ..convex_toolkit.api.insta_convex import store_instagram_profile_data
            
            # Prepare token data
            token_data = {
                "accessToken": access_token,
                "expiryDate": expires_at,
                "scope": " ".join(scope),
                "lastRefreshed": int(time.time() * 1000)
            }
            
            # Store profile data with token and insights
            profile_update_result = await store_instagram_profile_data(
                user_id=user_id,
                instagram_id=instagram_account_id,
                profile_data=profile_data,
                username=profile_data.get("username"),
                token_data=token_data,
                profile_insights=profile_insights
            )
            
            if profile_update_result.get("success"):
                logger.info("Successfully updated Instagram account with fresh profile data")
            else:
                logger.warning(f"Failed to update Instagram account profile: {profile_update_result.get('error')}")
        except Exception as e:
            logger.warning(f"Error updating Instagram account profile: {str(e)}")
        
        return {
            "success": True,
            "message": f"Successfully refreshed {processed} posts with insights and comments",
            "processed": processed,
            "errors": errors,
            "total_fetched": len(posts_data),
            "profile_data": profile_data,
            "profile_insights": profile_insights
        }
        
    except Exception as e:
        logger.error(f"Error in Instagram refresh: {str(e)}")
        return {
            "success": False,
            "error": str(e)
        }

def create_unified_post_structure(post_data: Dict[str, Any]) -> Dict[str, Any]:
    """
    Create a unified post structure from Instagram API response.
    
    Args:
        post_data: Raw post data from Instagram API
        
    Returns:
        Unified post structure
    """
    # Parse timestamp
    timestamp = post_data.get("timestamp")
    if timestamp:
        try:
            # Normalize timezone format for Instagram timestamps
            if timestamp.endswith("+0000"):
                timestamp = timestamp[:-5] + "+00:00"
            dt = datetime.fromisoformat(timestamp.replace('Z', '+00:00'))
            timestamp_ms = int(dt.timestamp() * 1000)
        except Exception as e:
            logger.error(f"Timestamp parse error: {e}, value: {timestamp}")
            timestamp_ms = int(time.time() * 1000)
    else:
        timestamp_ms = int(time.time() * 1000)
    
    # Get media type - should already be processed by fetch_media_data to distinguish REELS
    media_type = post_data.get("media_type", "IMAGE")
    if media_type not in ["IMAGE", "VIDEO", "CAROUSEL_ALBUM", "REELS"]:
        media_type = "IMAGE"  # Default fallback
    
    # Create base unified post structure with common fields
    unified_post = {
        "id": post_data.get("id", ""),
        "caption": post_data.get("caption", ""),
        "media_type": media_type,
        "media_url": post_data.get("media_url", ""),
        "permalink": post_data.get("permalink", ""),
        "timestamp": timestamp_ms,
        "username": post_data.get("username", ""),
        "like_count": post_data.get("like_count"),
        "comments_count": post_data.get("comments_count")
    }
    
    # Handle children data (for carousels only)
    if post_data.get("children"):
        children_data = post_data["children"]
        if isinstance(children_data, dict) and "data" in children_data:
            unified_post["children"] = children_data["data"]
        elif isinstance(children_data, list):
            unified_post["children"] = children_data
    
    # Add thumbnail_url only for VIDEO and REELS (not for IMAGE or CAROUSEL_ALBUM)
    if media_type in ["VIDEO", "REELS"]:
        unified_post["thumbnail_url"] = post_data.get("thumbnail_url")
    
    return unified_post

def format_insights_data(insights_data: Dict[str, Any]) -> Dict[str, Any]:
    """
    Format insights data for the unified structure.
    
    Args:
        insights_data: Raw insights data from Instagram API
        
    Returns:
        Formatted insights data
    """
    if not insights_data:
        return {}
    
    formatted_insights = {}
    
    # Map common insight fields
    insight_mappings = {
        "impressions": "impressions",
        "reach": "reach", 
        "likes": "likes",
        "comments": "comments",
        "saved": "saved",
        "shares": "shares",
        "total_interactions": "total_interactions",
        "profile_visits": "profile_visits", 
        "profile_activity": "profile_activity",
        "video_views": "views",
        "follows": "follows",
        "ig_reels_avg_watch_time": "ig_reels_avg_watch_time",
        "ig_reels_video_view_total_time": "ig_reels_video_view_total_time"
    }
    
    # Handle different insight data formats
    if isinstance(insights_data, dict):
        if "data" in insights_data:
            # Format: {"data": [{"name": "impressions", "values": [{"value": 123}]}]}
            for insight in insights_data.get("data", []):
                name = insight.get("name")
                if name in insight_mappings:
                    values = insight.get("values", [])
                    if values and len(values) > 0:
                        formatted_insights[insight_mappings[name]] = values[0].get("value")
        else:
            # Direct format: {"impressions": 123, "reach": 456}
            for key, mapped_key in insight_mappings.items():
                if key in insights_data:
                    formatted_insights[mapped_key] = insights_data[key]
    
    # Add metadata
    formatted_insights["period"] = "lifetime"  # Instagram insights are typically lifetime
    formatted_insights["timestamp"] = int(time.time() * 1000)
    
    return formatted_insights

def format_comments_data(comments_data: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    Format comments data for the unified structure.
    
    Args:
        comments_data: Raw comments data from Instagram API
        
    Returns:
        Formatted comments data
    """
    if not comments_data:
        return []
    
    formatted_comments = []
    
    for comment in comments_data:
        # Parse timestamp
        timestamp = comment.get("timestamp")
        if timestamp:
            try:
                dt = datetime.fromisoformat(timestamp.replace('Z', '+00:00'))
                timestamp_ms = int(dt.timestamp() * 1000)
            except:
                timestamp_ms = int(time.time() * 1000)
        else:
            timestamp_ms = int(time.time() * 1000)
        
        formatted_comment = {
            "id": comment.get("id", ""),
            "text": comment.get("text", ""),
            "timestamp": timestamp_ms,
            "username": comment.get("username", ""),
            "like_count": comment.get("like_count")
        }
        
        # Handle replies if present
        if comment.get("replies"):
            replies_data = comment["replies"]
            if isinstance(replies_data, dict) and "data" in replies_data:
                formatted_replies = []
                for reply in replies_data["data"]:
                    reply_timestamp = reply.get("timestamp")
                    if reply_timestamp:
                        try:
                            reply_dt = datetime.fromisoformat(reply_timestamp.replace('Z', '+00:00'))
                            reply_timestamp_ms = int(reply_dt.timestamp() * 1000)
                        except:
                            reply_timestamp_ms = int(time.time() * 1000)
                    else:
                        reply_timestamp_ms = int(time.time() * 1000)
                    
                    formatted_replies.append({
                        "id": reply.get("id", ""),
                        "text": reply.get("text", ""),
                        "timestamp": reply_timestamp_ms,
                        "username": reply.get("username", ""),
                        "like_count": reply.get("like_count")
                    })
                formatted_comment["replies"] = formatted_replies
        
        formatted_comments.append(formatted_comment)
    
    return formatted_comments 