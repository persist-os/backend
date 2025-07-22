"""
Optimized Batch Fetching for Instagram Posts

This module provides highly optimized batch processing for fetching Instagram post insights
and comments in parallel, significantly reducing API call time and improving performance.
"""

import asyncio
import logging
from typing import Dict, List, Any, Optional, Tuple
import time

from .fetch_ig_data import fetch_ig_data
from .fetch_post_insights import get_metrics_for_media_type

logger = logging.getLogger(__name__)

class BatchFetchResult:
    """Container for batch fetch results with easy access patterns."""
    
    def __init__(self):
        self.insights: Dict[str, Dict[str, Any]] = {}
        self.comments: Dict[str, List[Dict[str, Any]]] = {}
        self.errors: Dict[str, str] = {}
        self.timing: Dict[str, float] = {}
    
    def get_post_data(self, post_id: str) -> Dict[str, Any]:
        """Get combined insights and comments for a specific post."""
        result = {}
        if post_id in self.insights:
            result["insights"] = self.insights[post_id]
        if post_id in self.comments:
            result["comments"] = self.comments[post_id]
        if post_id in self.errors:
            result["error"] = self.errors[post_id]
        return result
    
    def has_data(self, post_id: str) -> bool:
        """Check if we have any data for this post."""
        return post_id in self.insights or post_id in self.comments

async def fetch_posts_insights_comments_batch(
    post_ids: List[str],
    access_token: str,
    max_concurrent_insights: int = 15,
    max_concurrent_comments: int = 10,
    include_insights: bool = True,
    include_comments: bool = True,
    media_types: Optional[Dict[str, str]] = None
) -> BatchFetchResult:
    """
    Fetch insights and comments for multiple posts in optimized parallel batches.
    
    This function significantly improves performance by:
    1. Running all insights and comments API calls in parallel
    2. Using optimized field selection to reduce response size
    3. Implementing separate concurrency controls for different API endpoints
    4. Graceful error handling that doesn't stop processing other posts
    
    Args:
        post_ids: List of Instagram post IDs to fetch data for
        access_token: Instagram access token
        max_concurrent_insights: Max concurrent insights API calls (default 15)
        max_concurrent_comments: Max concurrent comments API calls (default 10)
        include_insights: Whether to fetch insights (default True)
        include_comments: Whether to fetch comments (default True)
        media_types: Optional dict mapping post_id to media_type for optimized insights
        
    Returns:
        BatchFetchResult containing all insights, comments, and any errors
    """
    if not post_ids:
        return BatchFetchResult()
    
    start_time = time.time()
    logger.info(f"Starting batch fetch for {len(post_ids)} posts (insights: {include_insights}, comments: {include_comments})")
    
    result = BatchFetchResult()
    
    # Create semaphores for different endpoint types
    insights_semaphore = asyncio.Semaphore(max_concurrent_insights)
    comments_semaphore = asyncio.Semaphore(max_concurrent_comments)
    
    # Prepare tasks
    tasks = []
    
    # Create insights tasks if requested
    if include_insights:
        for post_id in post_ids:
            media_type = media_types.get(post_id) if media_types else None
            task = _fetch_single_post_insights_optimized(
                post_id, access_token, insights_semaphore, media_type
            )
            tasks.append(('insights', post_id, task))
    
    # Create comments tasks if requested  
    if include_comments:
        for post_id in post_ids:
            task = _fetch_single_post_comments_optimized(
                post_id, access_token, comments_semaphore
            )
            tasks.append(('comments', post_id, task))
    
    # Execute all tasks in parallel
    logger.info(f"Executing {len(tasks)} API calls in parallel...")
    task_results = await asyncio.gather(
        *[task for _, _, task in tasks],
        return_exceptions=True
    )
    
    # Process results
    for i, (data_type, post_id, _) in enumerate(tasks):
        task_result = task_results[i]
        
        if isinstance(task_result, Exception):
            error_msg = f"Failed to fetch {data_type} for post {post_id}: {str(task_result)}"
            logger.warning(error_msg)
            result.errors[f"{post_id}_{data_type}"] = error_msg
        elif task_result is not None:
            if data_type == 'insights':
                result.insights[post_id] = task_result  # type: ignore
            elif data_type == 'comments':
                result.comments[post_id] = task_result  # type: ignore
    
    # Record timing
    total_time = time.time() - start_time
    result.timing = {
        'total_time': total_time,
        'posts_processed': len(post_ids),
        'api_calls_made': len(tasks),
        'avg_time_per_post': total_time / len(post_ids) if post_ids else 0
    }
    
    logger.info(f"Batch fetch completed in {total_time:.2f}s for {len(post_ids)} posts")
    logger.info(f"Results: {len(result.insights)} insights, {len(result.comments)} comments, {len(result.errors)} errors")
    
    return result

async def _fetch_single_post_insights_optimized(
    post_id: str,
    access_token: str,
    semaphore: asyncio.Semaphore,
    media_type: Optional[str] = None
) -> Optional[Dict[str, Any]]:
    """Fetch insights for a single post with optimized field selection."""
    async with semaphore:
        try:
            # Get optimized metrics based on media type
            if media_type:
                metrics = get_metrics_for_media_type(media_type)
            else:
                # Default comprehensive metrics if type unknown
                metrics = [
                    "impressions", "reach", "likes", "comments", "saves", "shares",
                    "profile_visits", "website_clicks", "follows", "video_views",
                    "total_interactions", "ig_reels_avg_watch_time", 
                    "ig_reels_video_view_total_time"
                ]
            
            # Build optimized endpoint
            endpoint = f"{post_id}/insights"
            params = {
                "metric": ",".join(metrics),
                "period": "lifetime"
            }
            
            # Make API call
            response = await fetch_ig_data(endpoint, params, access_token)
            
            if "error" in response:
                logger.warning(f"API error fetching insights for {post_id}: {response['error']}")
                return None
            
            # Transform response to match expected format
            return _transform_insights_response(response)
            
        except Exception as e:
            logger.error(f"Exception fetching insights for {post_id}: {str(e)}")
            return None

async def _fetch_single_post_comments_optimized(
    post_id: str,
    access_token: str,
    semaphore: asyncio.Semaphore
) -> Optional[List[Dict[str, Any]]]:
    """Fetch comments for a single post with optimized field selection and proper timestamp formatting."""
    async with semaphore:
        try:
            # Optimized fields - only request what we actually use
            fields = "id,text,timestamp,username,like_count,replies{id,text,timestamp,username,like_count}"
            
            endpoint = f"{post_id}/comments"
            params = {
                "fields": fields,
                "limit": 100000  # Reasonable limit to avoid huge responses
            }
            
            # Make API call
            response = await fetch_ig_data(endpoint, params, access_token)
            
            if "error" in response:
                logger.warning(f"API error fetching comments for {post_id}: {response['error']}")
                return None
            
            # Format comments data with proper timestamp conversion
            raw_comments = response.get("data", [])
            return _format_comments_for_batch(raw_comments)
            
        except Exception as e:
            logger.error(f"Exception fetching comments for {post_id}: {str(e)}")
            return None

def _transform_insights_response(response: Dict[str, Any]) -> Dict[str, Any]:
    """Transform insights API response to expected format."""
    if not response or "data" not in response:
        return {}
    
    transformed = {}
    
    # Process insights data
    for insight in response.get("data", []):
        name = insight.get("name")
        values = insight.get("values", [])
        
        if name and values and len(values) > 0:
            # Take the first value (lifetime metrics typically have one value)
            value = values[0].get("value")
            if value is not None:
                transformed[name] = value
    
    # Add metadata
    transformed["period"] = "lifetime"
    transformed["timestamp"] = int(time.time() * 1000)
    
    return transformed

def _format_comments_for_batch(raw_comments: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    Format comments data with proper timestamp conversion for batch processing.
    
    Converts ISO timestamp strings to Unix timestamps (milliseconds) as expected by Convex.
    """
    if not raw_comments:
        return []
    
    formatted_comments = []
    
    for comment in raw_comments:
        # Parse and convert timestamp to Unix milliseconds
        timestamp = comment.get("timestamp")
        if timestamp:
            try:
                # Handle Instagram timestamp format: "2025-07-21T09:34:36+0000"
                if timestamp.endswith("+0000"):
                    timestamp = timestamp[:-5] + "+00:00"
                from datetime import datetime
                dt = datetime.fromisoformat(timestamp.replace('Z', '+00:00'))
                timestamp_ms = int(dt.timestamp() * 1000)
            except Exception as e:
                logger.warning(f"Failed to parse timestamp '{timestamp}': {e}")
                timestamp_ms = int(time.time() * 1000)
        else:
            timestamp_ms = int(time.time() * 1000)
        
        formatted_comment = {
            "id": comment.get("id", ""),
            "text": comment.get("text", ""),
            "timestamp": timestamp_ms,  # Converted to Unix timestamp (number)
            "username": comment.get("username", "anonymous"),
            "like_count": comment.get("like_count", 0)
        }
        
        # Handle replies if present
        if comment.get("replies") and comment["replies"].get("data"):
            replies = []
            for reply in comment["replies"]["data"]:
                reply_timestamp = reply.get("timestamp")
                if reply_timestamp:
                    try:
                        if reply_timestamp.endswith("+0000"):
                            reply_timestamp = reply_timestamp[:-5] + "+00:00"
                        reply_dt = datetime.fromisoformat(reply_timestamp.replace('Z', '+00:00'))
                        reply_timestamp_ms = int(reply_dt.timestamp() * 1000)
                    except Exception as e:
                        logger.warning(f"Failed to parse reply timestamp '{reply_timestamp}': {e}")
                        reply_timestamp_ms = int(time.time() * 1000)
                else:
                    reply_timestamp_ms = int(time.time() * 1000)
                
                replies.append({
                    "id": reply.get("id", ""),
                    "text": reply.get("text", ""),
                    "timestamp": reply_timestamp_ms,  # Converted to Unix timestamp (number)
                    "username": reply.get("username", "anonymous"),
                    "like_count": reply.get("like_count", 0)
                })
            
            formatted_comment["replies"] = replies
        
        formatted_comments.append(formatted_comment)
    
    return formatted_comments

async def fetch_posts_insights_only_batch(
    post_ids: List[str],
    access_token: str,
    max_concurrent: int = 20,
    media_types: Optional[Dict[str, str]] = None
) -> Dict[str, Dict[str, Any]]:
    """
    Optimized batch fetch for insights only.
    Use when you only need insights data and want maximum performance.
    """
    result = await fetch_posts_insights_comments_batch(
        post_ids=post_ids,
        access_token=access_token,
        max_concurrent_insights=max_concurrent,
        include_insights=True,
        include_comments=False,
        media_types=media_types
    )
    return result.insights

async def fetch_posts_comments_only_batch(
    post_ids: List[str],
    access_token: str,
    max_concurrent: int = 15
) -> Dict[str, List[Dict[str, Any]]]:
    """
    Optimized batch fetch for comments only.
    Use when you only need comments data and want maximum performance.
    """
    result = await fetch_posts_insights_comments_batch(
        post_ids=post_ids,
        access_token=access_token,
        max_concurrent_comments=max_concurrent,
        include_insights=False,
        include_comments=True
    )
    return result.comments

# Compatibility functions that maintain the same interface as existing individual functions
async def fetch_post_insights_batch_compatible(
    post_id: str,
    access_token: str,
    media_type: Optional[str] = None
) -> Dict[str, Any]:
    """
    Batch-optimized version of fetch_post_insights that maintains compatibility.
    Can be used as a drop-in replacement for single post operations.
    """
    media_types = {post_id: media_type} if media_type else None
    result = await fetch_posts_insights_only_batch([post_id], access_token, media_types=media_types)
    return result.get(post_id, {})

async def fetch_post_comments_batch_compatible(
    post_id: str,
    access_token: str
) -> Dict[str, Any]:
    """
    Batch-optimized version of fetch_post_comments that maintains compatibility.
    Can be used as a drop-in replacement for single post operations.
    """
    result = await fetch_posts_comments_only_batch([post_id], access_token)
    comments_data = result.get(post_id, [])
    return {"data": comments_data} if comments_data else {"data": []} 