"""
Unified Instagram Data Fetcher

This module provides a unified approach to fetching all Instagram data
(posts, insights, comments) and storing it in the unified instagramPosts table.
"""

import asyncio
import logging
from typing import Dict, List, Any, Optional
from datetime import datetime
import time

from .fetch_user_data import fetch_user_data
from .fetch_media_data import fetch_media_data  
from .fetch_post_insights import fetch_post_insights
from .fetch_post_comments import fetch_post_comments
from ..convex_toolkit.api.insta_convex import store_unified_instagram_posts, store_instagram_profile_data

logger = logging.getLogger(__name__)

async def unified_instagram_fetch(
    user_id: str,
    access_token: str,
    instagram_account_id: str,
    username: str = None,
    limit: int = 25
) -> Dict[str, Any]:
    """
    Unified function to fetch all Instagram data and store it in one call.
    
    This function:
    1. Fetches user profile data
    2. Fetches user media (posts)
    3. For each post, fetches insights and comments
    4. Creates unified data structure
    5. Makes one call to Convex to store everything
    
    Args:
        user_id: Convex user ID
        access_token: Instagram access token
        instagram_account_id: Instagram account ID
        username: Instagram username (optional)
        limit: Maximum number of posts to fetch
        
    Returns:
        Dict with success status and results
    """
    try:
        logger.info(f"Starting unified Instagram fetch for user {user_id}")
        
        # Step 1: Fetch profile data
        logger.info("Fetching profile data...")
        profile_data = await fetch_user_data(access_token)
        
        if profile_data.get("error"):
            return {
                "success": False,
                "error": f"Failed to fetch profile data: {profile_data.get('error')}"
            }
        
        username = username or profile_data.get("username", "unknown")
        
        # Store profile data
        profile_result = await store_instagram_profile_data(
            user_id=user_id,
            instagram_id=instagram_account_id,
            profile_data=profile_data,
            username=username
        )
        
        if not profile_result.get("success"):
            logger.warning(f"Failed to store profile data: {profile_result}")
        
        # Step 2: Fetch media posts
        logger.info("Fetching media posts...")
        media_response = await fetch_media_data(access_token)
        
        # fetch_media_data returns data directly, not wrapped in success/error
        if not media_response or not isinstance(media_response, dict):
            return {
                "success": False,
                "error": "Failed to fetch media: Invalid response format"
            }
        
        posts_data = media_response.get("data", [])
        # Apply limit if specified
        if limit and len(posts_data) > limit:
            posts_data = posts_data[:limit]
        logger.info(f"[unified_fetch.py] Found {len(posts_data)} posts.")
        
        if not posts_data:
            return {
                "success": True,
                "message": "No posts found",
                "processed": 0
            }
        
        # Step 3: Process each post and gather insights/comments in parallel
        logger.info(f"Processing {len(posts_data)} posts with parallel API calls...")
        
        # Create tasks for parallel execution
        async def process_post(post):
            try:
                post_id = post.get('id', 'unknown')
                logger.info(f"Processing post: {post_id}")
                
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
                    elif insights_data and not insights_data.get("error"):
                        unified_post["insights"] = format_insights_data(insights_data)
                    
                    # Process comments
                    if isinstance(comments_response, Exception):
                        logger.warning(f"Failed to fetch comments for post {post_id}: {comments_response}")
                    elif comments_response and not comments_response.get("error"):
                        comments_data = comments_response.get("data", [])
                        unified_post["comments"] = format_comments_data(comments_data)
                
                return unified_post
                
            except Exception as e:
                logger.error(f"Error processing post {post.get('id', 'unknown')}: {str(e)}")
                return None
        
        # Process all posts in parallel (with some concurrency control)
        import asyncio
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
        
        # Step 4: Store all unified posts in one call
        logger.info(f"Storing {len(unified_posts)} unified posts...")
        
        store_response = await store_unified_instagram_posts(
            user_id=user_id,
            instagram_account_id=instagram_account_id,
            posts=unified_posts
        )
        
        if store_response.get("success"):
            # HTTP endpoint wraps mutation result in "data"
            data = store_response.get("data", {})
            results = data.get("results", [])
            processed = len([r for r in results if r.get("status") in ["created", "updated"]])
            errors = len([r for r in results if r.get("status") == "error"])
            
            return {
                "success": True,
                "message": f"Successfully processed {processed} posts",
                "processed": processed,
                "errors": errors,
                "total_fetched": len(posts_data),
                "profile_stored": profile_result.get("success", False)
            }
        else:
            return {
                "success": False,
                "error": f"Failed to store posts: {store_response.get('error', 'Unknown error')}"
            }
            
    except Exception as e:
        logger.error(f"Error in unified Instagram fetch: {str(e)}")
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
            "username": comment.get("username", "anonymous"),
            "like_count": comment.get("like_count", 0)
        }
        
        # Handle replies
        if comment.get("replies") and comment["replies"].get("data"):
            replies = []
            for reply in comment["replies"]["data"]:
                reply_timestamp = reply.get("timestamp")
                if reply_timestamp:
                    try:
                        dt = datetime.fromisoformat(reply_timestamp.replace('Z', '+00:00'))
                        reply_timestamp_ms = int(dt.timestamp() * 1000)
                    except:
                        reply_timestamp_ms = int(time.time() * 1000)
                else:
                    reply_timestamp_ms = int(time.time() * 1000)
                
                replies.append({
                    "id": reply.get("id", ""),
                    "text": reply.get("text", ""),
                    "timestamp": reply_timestamp_ms,
                    "username": reply.get("username", "anonymous")
                })
            
            formatted_comment["replies"] = replies
        
        formatted_comments.append(formatted_comment)
    
    return formatted_comments 