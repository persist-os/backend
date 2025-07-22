"""
Unified Instagram Media Fetcher

This module provides a focused approach to fetching Instagram media data
(posts, insights, comments) and storing it in the unified instagramPosts table.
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

async def unified_media_fetch(
    user_id: str,
    access_token: str,
    instagram_account_id: str,
    limit: int = 25
) -> Dict[str, Any]:
    """
    Unified function to fetch Instagram media data and store it in one call.
    
    This function:
    1. Fetches user media (posts)
    2. For each post, fetches insights and comments
    3. Creates unified data structure
    4. Makes one call to Convex to store everything
    
    Args:
        user_id: Convex user ID
        access_token: Instagram access token
        instagram_account_id: Instagram account ID
        limit: Maximum number of posts to fetch
        
    Returns:
        Dict with success status and results
    """
    try:
        logger.info(f"Starting unified Instagram media fetch for user {user_id}")
        
        # Step 1: Fetch media posts
        logger.info("Fetching media posts...")
        media_response = await fetch_media_data(access_token)
        
        # fetch_media_data returns data directly, not wrapped in success/error
        if not media_response or not isinstance(media_response, dict):
            return {
                "success": False,
                "error": "Your Instagram data is taking a moment to load. Thanks for your patience—great content is worth waiting for!"
            }
        
        posts_data = media_response.get("data", [])
        # Apply limit if specified
        if limit and len(posts_data) > limit:
            posts_data = posts_data[:limit]
        logger.info(f"[unified_media_fetch.py] Found {len(posts_data)} posts.")
        
        if not posts_data:
            return {
                "success": True,
                "message": "No Instagram posts found yet—but that just means you're ahead of the curve! Keep creating amazing content and we'll be here when you're ready to analyze it.",
                "processed": 0
            }
        
        # Step 2: Process posts with optimized batch API calls
        logger.info(f"Processing {len(posts_data)} posts with optimized batch API calls...")
        
        # Create base post structures first
        unified_posts = []
        post_ids = []
        media_types = {}
        
        for post in posts_data:
            post_id = post.get('id')
            if post_id:
                unified_post = create_unified_post_structure(post)
                unified_posts.append(unified_post)
                post_ids.append(post_id)
                media_types[post_id] = post.get('media_type', 'IMAGE')
        
        if not post_ids:
            logger.warning("No valid post IDs found")
        else:
            # Use optimized batch fetch for insights and comments
            from .batch_fetch import fetch_posts_insights_comments_batch
            
            logger.info(f"Fetching insights and comments for {len(post_ids)} posts in optimized batch...")
            batch_result = await fetch_posts_insights_comments_batch(
                post_ids=post_ids,
                access_token=access_token,
                max_concurrent_insights=15,
                max_concurrent_comments=10,
                include_insights=True,
                include_comments=True,
                media_types=media_types
            )
            
                         # Apply batch results to unified posts
            for i, unified_post in enumerate(unified_posts):
                post_id = post_ids[i]
                
                # Add insights if available (already transformed by batch function)
                if post_id in batch_result.insights:
                    unified_post["insights"] = batch_result.insights[post_id]
                
                # Add comments if available (already formatted with timestamps by batch function)
                if post_id in batch_result.comments:
                    unified_post["comments"] = batch_result.comments[post_id]
            
            # Log performance improvements
            timing = batch_result.timing
            logger.info(f"Batch processing completed in {timing.get('total_time', 0):.2f}s "
                       f"({timing.get('avg_time_per_post', 0):.2f}s per post, "
                       f"{timing.get('api_calls_made', 0)} API calls)")
            
            if batch_result.errors:
                logger.warning(f"Batch processing had {len(batch_result.errors)} errors: {list(batch_result.errors.keys())}")
        
        # Step 3: Store all unified posts in one call
        logger.info(f"Storing {len(unified_posts)} unified posts...")
        
        # For initial fetches, use the queue system
        store_response = await store_unified_instagram_posts(
            user_id=user_id,
            instagram_account_id=instagram_account_id,
            posts=unified_posts,
            use_queue=True  # Use queue for initial fetches
        )
        
        if store_response.get("success"):
            # HTTP endpoint wraps mutation result in "data"
            data = store_response.get("data", {})
            results = data.get("results", [])
            processed = len([r for r in results if r.get("status") in ["created", "updated"]])
            errors = len([r for r in results if r.get("status") == "error"])
            
            # Step 4: Store pagination information
            logger.info("Storing pagination information...")
            paging_info = media_response.get("paging", {})
            next_url = paging_info.get("next")
            has_more = bool(next_url)
            
            # Update account pagination info using the dedicated function
            try:
                from app.convex_toolkit.api.insta_convex import update_instagram_account_pagination
                
                pagination_result = await update_instagram_account_pagination(
                    user_id=user_id,
                    instagram_account_id=instagram_account_id,
                    next_url=next_url,
                    has_more_posts=has_more,
                    total_posts_fetched=len(posts_data)
                )
                
                if pagination_result.get("success"):
                    logger.info(f"Pagination info stored: hasMore={has_more}, totalFetched={len(posts_data)}")
                else:
                    logger.warning(f"Failed to store pagination info: {pagination_result.get('error')}")
            except Exception as e:
                logger.warning(f"Failed to store pagination info: {e}")
                # Don't fail the entire operation if pagination storage fails
            
            # Step 5: If there are more posts, fetch next batch to queue
            if has_more and next_url:
                logger.info(f"Fetching next batch to queue using next URL...")
                
                try:
                    # Fetch next batch using the next URL
                    from .fetch_media_data import fetch_instagram_posts_with_next_url
                    
                    next_response = await fetch_instagram_posts_with_next_url(next_url)
                    next_posts_data = next_response.get("data", [])
                    next_paging_info = next_response.get("paging", {})
                    
                    if next_posts_data:
                        logger.info(f"Fetched {len(next_posts_data)} posts for queue")
                        
                        # Process next batch posts (simplified - no insights/comments for performance)
                        next_unified_posts = []
                        for post in next_posts_data:
                            unified_post = create_unified_post_structure(post)
                            next_unified_posts.append(unified_post)
                        
                        # Store next batch in queue ONLY (don't move to main yet)
                        next_store_response = await store_unified_instagram_posts(
                            user_id=user_id,
                            instagram_account_id=instagram_account_id,
                            posts=next_unified_posts,
                            use_queue=True,  # Store in queue
                            move_to_main=False  # Don't move to main yet
                        )
                        
                        if next_store_response.get("success"):
                            logger.info(f"Successfully stored {len(next_posts_data)} posts in queue")
                            
                            # Update pagination with next batch info
                            next_has_more = "next" in next_paging_info
                            next_next_url = next_paging_info.get("next")
                            
                            next_pagination_result = await update_instagram_account_pagination(
                                user_id=user_id,
                                instagram_account_id=instagram_account_id,
                                next_url=next_next_url,
                                has_more_posts=next_has_more,
                                total_posts_fetched=len(posts_data) + len(next_posts_data)
                            )
                            
                            if next_pagination_result.get("success"):
                                logger.info(f"Queue pagination updated: hasMore={next_has_more}, totalFetched={len(posts_data) + len(next_posts_data)}")
                                has_more = next_has_more
                                next_url = next_next_url
                            else:
                                logger.warning(f"Failed to update queue pagination: {next_pagination_result.get('error')}")
                        else:
                            logger.warning(f"Failed to store posts in queue: {next_store_response.get('error')}")
                    else:
                        logger.info("No additional posts available for queue")
                        
                except Exception as e:
                    logger.warning(f"Failed to fetch posts for queue: {e}")
                    # Don't fail the entire operation if queue fetch fails
            
            return {
                "success": True,
                "message": f"Successfully processed {processed} posts",
                "processed": processed,
                "errors": errors,
                "total_fetched": len(posts_data),
                "has_more_posts": has_more,
                "next_url": next_url
            }
        else:
            return {
                "success": False,
                "error": f"Failed to store posts: {store_response.get('error', 'Unknown error')}"
            }
            
    except Exception as e:
        logger.error(f"Error in unified Instagram media fetch: {str(e)}")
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