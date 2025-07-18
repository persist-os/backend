"""
New Instagram Refresh Posts Function

This module provides a focused approach to refreshing Instagram posts
by fetching new posts and adding insights/comments only for new content.
"""

import asyncio
import logging
from typing import Dict, List, Any, Optional
from datetime import datetime
import time

from .fetch_media_data import fetch_media_data
from .fetch_post_insights import fetch_post_insights
from .fetch_post_comments import fetch_post_comments
from ..convex_toolkit.api.insta_convex import store_unified_instagram_posts

logger = logging.getLogger(__name__)

async def refresh_posts_new(
    user_id: str,
    access_token: str,
    instagram_account_id: str,
    existing_post_ids: List[str],
    limit: int = 25
) -> Dict[str, Any]:
    """
    Refresh Instagram posts by fetching new posts only and adding insights/comments.
    
    This function:
    1. Fetches media data from Instagram API
    2. Identifies new posts that don't exist in the database
    3. Fetches insights and comments for new posts only
    4. Stores new posts directly to instagramPosts table
    
    Args:
        user_id: Convex user ID
        access_token: Instagram access token
        instagram_account_id: Instagram account ID
        existing_post_ids: List of existing post IDs in the database
        limit: Maximum number of posts to fetch (default 25)
        
    Returns:
        Dict with success status and results
    """
    try:
        logger.info(f"Starting new Instagram posts refresh for user {user_id}")
        logger.info(f"Existing posts count: {len(existing_post_ids)}")
        
        # Step 1: Fetch media data from Instagram API
        logger.info("Fetching media data from Instagram API...")
        media_data = await fetch_media_data(access_token)
        
        if 'error' in media_data:
            logger.error(f"Error fetching Instagram media: {media_data['error']}")
            return {
                "success": False,
                "error": "Your Instagram posts are taking a moment to load. Thanks for your patience—great content is worth waiting for!"
            }
        
        posts_data = media_data.get("data", [])
        logger.info(f"Fetched {len(posts_data)} posts from Instagram API")
        
        if not posts_data:
            return {
                "success": True,
                "message": "No Instagram posts found in your account.",
                "new_posts": 0,
                "total_fetched": 0
            }
        
        # Step 2: Identify new posts that don't exist in the database
        logger.info("Identifying new posts that don't exist in the database...")
        new_posts = []
        existing_post_ids_set = set(existing_post_ids)
        
        for post in posts_data:
            post_id = post.get('id')
            if post_id and post_id not in existing_post_ids_set:
                new_posts.append(post)
            else:
                # Break out of the loop when we encounter the first existing post
                # This assumes posts are ordered by recency (newest first)
                logger.info(f"Found existing post {post_id}, stopping iteration")
                break
        
        logger.info(f"Found {len(new_posts)} new posts to process")
        
        if not new_posts:
            return {
                "success": True,
                "message": "No new posts found. Your content is up to date!",
                "new_posts": 0,
                "total_fetched": len(posts_data)
            }
        
        # Step 3: Process new posts with insights and comments
        logger.info(f"Processing {len(new_posts)} new posts with insights and comments...")
        
        # Create tasks for parallel execution
        async def process_new_post(post):
            try:
                post_id = post.get('id', 'unknown')
                logger.info(f"Processing new post: {post_id}")
                
                # Create base post structure
                unified_post = create_unified_post_structure(post)
                
                # Fetch insights and comments in parallel for new posts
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
                logger.error(f"Error processing new post {post.get('id', 'unknown')}: {str(e)}")
                return None
        
        # Process all new posts in parallel (with some concurrency control)
        semaphore = asyncio.Semaphore(10)  # Limit concurrent requests to avoid rate limiting
        
        async def process_post_with_semaphore(post):
            async with semaphore:
                return await process_new_post(post)
        
        # Execute all post processing in parallel
        post_tasks = [process_post_with_semaphore(post) for post in new_posts]
        post_results = await asyncio.gather(*post_tasks, return_exceptions=True)
        
        # Filter out None results and exceptions
        unified_posts = []
        for result in post_results:
            if isinstance(result, Exception):
                logger.error(f"Post processing failed: {result}")
            elif result is not None:
                unified_posts.append(result)
        
        # Step 4: Store new posts directly to main table
        logger.info(f"Storing {len(unified_posts)} new posts directly to main table...")
        
        if not unified_posts:
            return {
                "success": True,
                "message": "New posts were found but couldn't be processed.",
                "new_posts": 0,
                "total_fetched": len(posts_data)
            }
        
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
        
        logger.info(f"Successfully processed {processed} new posts (errors: {errors})")
        
        return {
            "success": True,
            "message": f"Successfully refreshed {processed} new posts with insights and comments",
            "new_posts": processed,
            "errors": errors,
            "total_fetched": len(posts_data)
        }
        
    except Exception as e:
        logger.error(f"Error in new Instagram posts refresh: {str(e)}")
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