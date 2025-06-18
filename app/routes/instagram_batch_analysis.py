"""
Instagram Batch Analysis API

This module handles the batch analysis of Instagram posts for a user's account.
It fetches post data, analyzes individual posts, and generates aggregated insights.
"""

from fastapi import APIRouter, HTTPException, status, Request
from fastapi.responses import JSONResponse
from typing import Dict, Any, List, Optional
from pydantic import BaseModel, Field
import logging
import asyncio
import json

from app.convex_toolkit.api.insta_convex import (
    get_instagram_tokens,
    store_instagram_posts_bulk,
    store_instagram_post_analysis,
    get_all_instagram_posts
)
from app.instagram_toolkit.fetch_media_data import fetch_media_data
from app.instagram_toolkit.fetch_post_insights import fetch_post_insights
from app.instagram_toolkit.fetch_post_comments import fetch_post_comments
from app.instagram_toolkit.fetch_ig_data import InstagramRateLimitError
from app.agents.instagram.batch_analysis import analyze_post_batch

router = APIRouter(
    tags=["Instagram"],
    responses={404: {"description": "Not found"}},
)

# Set up logger
logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)

class BatchAnalysisRequest(BaseModel):
    """Request model for Instagram batch analysis."""
    user_id: str = Field(..., description="The ID of the user requesting the analysis.")
    instagram_account_id: str = Field(..., description="The Instagram account ID to analyze.")
    max_posts: Optional[int] = Field(50, description="Maximum number of posts to analyze. Defaults to 50. Use a large number like 1000 for all posts.")
    include_stories: Optional[bool] = Field(True, description="Whether to include stories in the analysis.")
    include_comments: Optional[bool] = Field(True, description="Whether to include comments in the analysis.")
    force_refresh: Optional[bool] = Field(False, description="Force refresh all post analyses, even if they exist.")


async def get_cached_post_analyses(user_id: str, max_posts: int) -> List[Dict[str, Any]]:
    """
    Get cached Instagram post analyses from Convex database.
    
    Args:
        user_id: The user ID to fetch analyses for
        max_posts: Maximum number of analyses to fetch
        
    Returns:
        List of cached post analyses
    """
    try:
        # Ensure max_posts is an integer with robust type checking
        if max_posts is None:
            max_posts = 50
        elif isinstance(max_posts, str):
            try:
                max_posts = int(max_posts) if max_posts != 'all' else 1000
            except ValueError:
                max_posts = 50
        elif not isinstance(max_posts, int):
            # Handle any other unexpected types (including slice objects)
            logger.warning(f"Unexpected type for max_posts: {type(max_posts)}, defaulting to 50")
            max_posts = 50
        
        # Ensure max_posts is positive
        if max_posts <= 0:
            max_posts = 50
        
        logger.debug(f"Using max_posts: {max_posts} (type: {type(max_posts)})")
        
        # Fetch all posts for the user
        posts_response = await get_all_instagram_posts(user_id)
        
        if not posts_response.get("success"):
            logger.warning(f"Failed to fetch cached posts for user {user_id}: {posts_response.get('error')}")
            return []
        
        posts_data = posts_response.get("data", [])
        
        # Ensure posts_data is a list before slicing
        if not isinstance(posts_data, list):
            logger.error(f"Expected posts_data to be a list, got {type(posts_data)}")
            return []
        
        # Filter posts that have analysis and format them
        formatted_analyses = []
        
        # Use max_posts for slicing - double-check it's an integer
        if not isinstance(max_posts, int):
            logger.error(f"max_posts is not an integer after conversion: {type(max_posts)}, using 50")
            max_posts = 50
            
        posts_to_process = posts_data[:max_posts] if max_posts > 0 else posts_data
        
        for post in posts_to_process:
            # Check if post has analysis data
            if post.get('analysis') or post.get('analysisMarkdown'):
                try:
                    # Format similar to how we expect analyses
                    analysis_data = post.get('analysis', {})
                    
                    formatted_analysis = {
                        "id": post.get("postId"),
                        "data": post.get("data", {}),
                        "statistics": {
                            "likes": post.get("data", {}).get("like_count", 0),
                            "comments": post.get("data", {}).get("comments_count", 0)
                        },
                        "analysis": {
                            "contentType": analysis_data.get("content_type", ""),
                            "engagementMetrics": analysis_data.get("engagement_metrics", {}),
                            "performanceInsights": analysis_data.get("performance_insights", []),
                            "recommendations": analysis_data.get("recommendations", []),
                            "summary": analysis_data.get("summary", ""),
                            "contentThemes": analysis_data.get("content_themes", []),
                            "engagementPatterns": analysis_data.get("engagement_patterns", {}),
                            "keyPhrases": analysis_data.get("key_phrases", [])
                        }
                    }
                    formatted_analyses.append(formatted_analysis)
                    
                except Exception as e:
                    logger.error(f"Error formatting cached analysis for post {post.get('postId')}: {str(e)}")
                    continue
        
        logger.info(f"Retrieved {len(formatted_analyses)} cached Instagram post analyses for user {user_id}")
        return formatted_analyses
        
    except Exception as e:
        logger.error(f"Error fetching cached Instagram post analyses for user {user_id}: {str(e)}")
        return []


async def get_or_create_post_analysis(post: Dict[str, Any], user_id: str, access_token: str, existing_analyses_map: Dict[str, Dict], force_refresh: bool = False) -> Optional[Dict[str, Any]]:
    """
    Get existing post analysis or create a new one if it doesn't exist.
    
    Args:
        post: Post data from Instagram API
        user_id: User ID requesting the analysis
        access_token: Instagram access token
        existing_analyses_map: Map of existing analyses to avoid redundant API calls
        force_refresh: Whether to force refresh existing analyses
        
    Returns:
        Formatted post analysis or None if analysis fails
    """
    post_id = post.get('id')
    if not post_id:
        logger.warning("Post missing ID, skipping analysis")
        return None
    
    # Check for existing analysis unless force refresh is requested
    if not force_refresh and post_id in existing_analyses_map:
        existing_analysis_data = existing_analyses_map[post_id]
        logger.info(f"Using existing analysis for Instagram post {post_id}")
        
        analysis_data = existing_analysis_data.get('analysis', {})
        
        formatted_analysis = {
            "id": post_id,
            "data": post,
            "statistics": {
                "likes": post.get("like_count", 0),
                "comments": post.get("comments_count", 0)
            },
            "analysis": {
                "contentType": analysis_data.get("content_type", ""),
                "engagementMetrics": analysis_data.get("engagement_metrics", {}),
                "performanceInsights": analysis_data.get("performance_insights", []),
                "recommendations": analysis_data.get("recommendations", []),
                "summary": analysis_data.get("summary", ""),
                "contentThemes": analysis_data.get("content_themes", []),
                "engagementPatterns": analysis_data.get("engagement_patterns", {}),
                "keyPhrases": analysis_data.get("key_phrases", [])
            }
        }
        return formatted_analysis
    
    # No existing analysis found or force refresh requested - run fresh analysis
    logger.info(f"Running fresh analysis for Instagram post {post_id} (force_refresh: {force_refresh})")
    
    try:
        # Fetch additional metrics for the post
        metrics = {}
        
        # Fetch post insights if available
        try:
            insights_data = await fetch_post_insights(post_id, access_token)
            if not insights_data.get('error'):
                metrics['insights'] = insights_data
        except Exception as e:
            logger.warning(f"Could not fetch insights for post {post_id}: {str(e)}")
        
        # Fetch post comments if requested
        try:
            comments_data = await fetch_post_comments(post_id, access_token)
            if not comments_data.get('error'):
                metrics['comments'] = comments_data
        except Exception as e:
            logger.warning(f"Could not fetch comments for post {post_id}: {str(e)}")
        
        # Run the post analysis
        from app.agents.instagram.instagram_post import analyze_instagram_post
        analysis = await analyze_instagram_post(post_data=post, metrics=metrics)
        
        if not analysis:
            logger.warning(f"Analysis failed for Instagram post {post_id}")
            return None
        
        # Store the analysis in Convex with both structured data and markdown
        try:
            # Create analysis data with both formats
            analysis_data = {
                "analysis": analysis.__dict__,  # Structured data for programmatic use
                "markdown": analysis.format_for_display()  # Formatted markdown for display
            }
            await store_instagram_post_analysis(user_id, post_id, analysis_data)
        except Exception as e:
            logger.warning(f"Failed to store analysis for post {post_id}: {str(e)}")
        
        # Format the analysis for batch processing
        formatted_analysis = {
            "id": post_id,
            "data": post,
            "statistics": {
                "likes": post.get("like_count", 0),
                "comments": post.get("comments_count", 0)
            },
            "analysis": {
                "contentType": analysis.content_type if hasattr(analysis, 'content_type') else "",
                "engagementMetrics": analysis.engagement_metrics if hasattr(analysis, 'engagement_metrics') else {},
                "performanceInsights": analysis.performance_insights if hasattr(analysis, 'performance_insights') else [],
                "recommendations": analysis.recommendations if hasattr(analysis, 'recommendations') else [],
                "summary": analysis.summary if hasattr(analysis, 'summary') else "",
                "contentThemes": analysis.content_themes if hasattr(analysis, 'content_themes') else [],
                "engagementPatterns": analysis.engagement_patterns if hasattr(analysis, 'engagement_patterns') else {},
                "keyPhrases": analysis.key_phrases if hasattr(analysis, 'key_phrases') else []
            }
        }
        
        return formatted_analysis
        
    except Exception as e:
        logger.error(f"Error analyzing Instagram post {post_id}: {str(e)}")
        return None


async def create_existing_analyses_map(user_id: str) -> Dict[str, Dict]:
    """
    Create a map of existing post analyses to avoid redundant API calls.
    
    Args:
        user_id: The user ID to fetch analyses for
        
    Returns:
        Dictionary mapping post IDs to their analysis data
    """
    try:
        # Fetch all posts with analyses for this user
        posts_response = await get_all_instagram_posts(user_id)
        
        if not posts_response.get("success"):
            logger.warning(f"Failed to fetch posts for existing analyses map: {posts_response.get('error')}")
            return {}
        
        posts_data = posts_response.get("data", [])
        
        # Create map of post_id -> analysis_data
        analyses_map = {}
        for post in posts_data:
            post_id = post.get("postId")
            if post_id and (post.get('analysis') or post.get('analysisMarkdown')):
                analyses_map[post_id] = post
        
        logger.info(f"Created existing analyses map with {len(analyses_map)} entries for user {user_id}")
        return analyses_map
        
    except Exception as e:
        logger.error(f"Error creating existing analyses map for user {user_id}: {str(e)}")
        return {}


@router.post("/batch-analyze", response_model=Dict[str, Any])
async def batch_analyze_instagram_posts(
    request: BatchAnalysisRequest,
    request_obj: Request
):
    """
    Analyze multiple Instagram posts in batch and generate aggregated insights.
    
    This endpoint:
    1. Checks cached post count to avoid unnecessary API calls
    2. Fetches Instagram posts only if needed
    3. Analyzes each post individually using AI
    4. Stores individual analyses in Convex
    5. Generates batch insights from all analyses
    6. Returns structured insight cards for the frontend
    
    Args:
        request: Contains user ID, account ID, and analysis parameters
        request_obj: The incoming request object
        
    Returns:
        Dict containing:
            - status: "success" or "error"
            - data: List of insight cards with analysis results
            - error: Error message if status is "error"
    """
    try:
        logger.info(f"Starting Instagram batch analysis for user {request.user_id}, account {request.instagram_account_id}")
        
        # Get Instagram tokens
        tokens_response = await get_instagram_tokens(request.user_id)
        if not tokens_response.get("success"):
            logger.error(f"Failed to get Instagram tokens for user {request.user_id}: {tokens_response.get('error')}")
            return JSONResponse(
                status_code=status.HTTP_401_UNAUTHORIZED,
                content={"status": "error", "error": "Failed to get Instagram tokens"}
            )
        
        access_token = tokens_response.get("data", {}).get("tokens", {}).get("accessToken")
        if not access_token:
            logger.error(f"No access token found for user {request.user_id}")
            return JSONResponse(
                status_code=status.HTTP_401_UNAUTHORIZED,
                content={"status": "error", "error": "No Instagram access token found"}
            )

        # OPTIMIZATION: Check cached posts first to avoid unnecessary API calls
        logger.info(f"Checking cached posts for user {request.user_id} to optimize API usage")
        cached_posts_response = await get_all_instagram_posts(request.user_id)
        cached_posts_count = 0
        has_cached_posts = False
        
        if cached_posts_response.get("success"):
            cached_posts_data = cached_posts_response.get("data", [])
            if isinstance(cached_posts_data, list):
                cached_posts_count = len(cached_posts_data)
                has_cached_posts = cached_posts_count > 0
                logger.info(f"Found {cached_posts_count} cached posts for user {request.user_id}")
        
        # Determine if we need to make an API call
        requested_posts = request.max_posts if request.max_posts is not None else 50
        if isinstance(requested_posts, str):
            requested_posts = 1000 if requested_posts == 'all' else int(requested_posts)
        
        # If user has cached posts and requested count is >= cached count, 
        # and we're not force refreshing, use cached data
        should_use_cached = (
            has_cached_posts and 
            not request.force_refresh and 
            requested_posts >= cached_posts_count
        )
        
        if should_use_cached:
            logger.info(f"Using cached data: user has {cached_posts_count} posts, requested {requested_posts}, no force refresh")
            
            # Ensure max_posts is an integer for the cached analysis call
            max_posts_int = min(requested_posts, cached_posts_count)
            cached_analyses = await get_cached_post_analyses(request.user_id, max_posts_int)
            
            if cached_analyses:
                # Run batch analysis on cached data
                insights = analyze_post_batch(analyses=cached_analyses)
                
                return {
                    "status": "success",
                    "data": insights,
                    "note": f"Using cached analyses to avoid unnecessary API calls. User has {cached_posts_count} posts, requested {requested_posts}.",
                    "analysis_summary": {
                        "total_posts": len(cached_analyses),
                        "existing_analyses_used": len(cached_analyses),
                        "fresh_analyses_created": 0,
                        "fallback_to_cache": False,
                        "optimized_api_usage": True,
                        "cached_posts_available": cached_posts_count,
                        "requested_posts": requested_posts
                    }
                }
            else:
                logger.warning(f"Expected to use cached data but no analyses found for user {request.user_id}")

        # Try to fetch media data from Instagram API
        try:
            logger.info(f"Fetching Instagram media data for user {request.user_id} (requested: {requested_posts}, cached: {cached_posts_count})")
            media_data = await fetch_media_data(access_token)
            
            if 'error' in media_data:
                raise Exception(f"Instagram API error: {media_data['error']}")
            
            posts = media_data.get("data", [])
            logger.info(f"Fetched {len(posts)} posts from Instagram API for user {request.user_id}")
            
            if not posts:
                raise Exception("No posts found for this Instagram account")

            # Limit posts based on max_posts parameter and actual available posts
            actual_max_posts = min(requested_posts, len(posts))
            if actual_max_posts < len(posts):
                posts = posts[:actual_max_posts]
                logger.info(f"Limited analysis to {actual_max_posts} posts for user {request.user_id} (available: {len(posts)}, requested: {requested_posts})")

            # Store posts in Convex database
            logger.info(f"Storing {len(posts)} posts in Convex for user {request.user_id}")
            store_result = await store_instagram_posts_bulk(
                user_id=request.user_id,
                instagram_account_id=request.instagram_account_id,
                posts=posts
            )
            
            if not store_result.get('success'):
                logger.error(f"Failed to store Instagram posts: {store_result.get('error', {}).get('message')}")
                return JSONResponse(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    content={"status": "error", "error": f"Failed to store posts: {store_result.get('error', {}).get('message')}"}
                )

            # Create a lookup map of existing analyses to avoid redundant API calls
            logger.info(f"Creating existing analyses lookup map for user {request.user_id}")
            existing_analyses_map = await create_existing_analyses_map(request.user_id)
            
            # Process each post - use existing analysis if available, create new if needed
            analyses = []
            existing_count = 0
            fresh_count = 0
            
            logger.info(f"Processing {len(posts)} posts (force_refresh: {request.force_refresh})")
            logger.info(f"Found {len(existing_analyses_map)} existing analyses to potentially reuse")
            
            for post in posts:
                try:
                    post_analysis = await get_or_create_post_analysis(
                        post=post,
                        user_id=request.user_id,
                        access_token=access_token,
                        existing_analyses_map=existing_analyses_map,
                        force_refresh=request.force_refresh
                    )
                    
                    if post_analysis:
                        analyses.append(post_analysis)
                        
                        # Track whether this was existing or fresh analysis
                        post_id = post.get('id')
                        if not request.force_refresh and post_id in existing_analyses_map:
                            existing_count += 1
                        else:
                            fresh_count += 1
                        
                        logger.info(f"Processed analysis for post {post_id}")
                    
                except Exception as e:
                    logger.error(f"Error processing post {post.get('id', 'unknown')}: {str(e)}")
                    continue
                    
            if not analyses:
                raise Exception("Failed to analyze any posts")
            
            # Run batch analysis to generate aggregated insights from the individual analyses
            logger.info(f"Running batch analysis on {len(analyses)} post analyses (existing: {existing_count}, fresh: {fresh_count})")
            
            # Call the batch analysis function with the correct parameter name
            insights = analyze_post_batch(analyses=analyses)
            
            logger.info(f"Successfully generated batch insights for user {request.user_id}")
            
            return {
                "status": "success",
                "data": insights,
                "analysis_summary": {
                    "total_posts": len(analyses),
                    "existing_analyses_used": existing_count,
                    "fresh_analyses_created": fresh_count,
                    "force_refresh_enabled": request.force_refresh,
                    "existing_analyses_available": len(existing_analyses_map),
                    "requested_posts": requested_posts,
                    "actual_posts_analyzed": len(analyses)
                }
            }
            
        except InstagramRateLimitError as e:
            # Handle rate limiting specifically with a more user-friendly message
            logger.warning(f"Instagram rate limit hit for user {request.user_id}: {str(e)}")
            error_message = "Instagram API rate limit exceeded. Using cached data instead."
            if e.retry_after:
                error_message += f" Please try again in {e.retry_after} seconds."
            
            # Use the same optimization logic for calculating max_posts_int
            max_posts_int = min(requested_posts, cached_posts_count) if has_cached_posts else (requested_posts if requested_posts <= 50 else 50)
            
            cached_analyses = await get_cached_post_analyses(request.user_id, max_posts_int)
            
            if not cached_analyses:
                return JSONResponse(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    content={
                        "status": "error",
                        "error": f"{error_message} No cached analyses available.",
                        "error_type": "rate_limit",
                        "retry_after": e.retry_after,
                        "cached_posts_available": cached_posts_count,
                        "requested_posts": requested_posts
                    }
                )
            
            # Run batch analysis on cached data
            insights = analyze_post_batch(analyses=cached_analyses)
            
            return {
                "status": "success",
                "data": insights,
                "warning": error_message,
                "analysis_summary": {
                    "total_posts": len(cached_analyses),
                    "existing_analyses_used": len(cached_analyses),
                    "fresh_analyses_created": 0,
                    "fallback_to_cache": True,
                    "rate_limited": True,
                    "cached_posts_available": cached_posts_count,
                    "requested_posts": requested_posts,
                    "actual_posts_analyzed": len(cached_analyses)
                }
            }
        except Exception as e:
            # For any other error during API fetch, try to use cached data
            logger.warning(f"Error fetching Instagram posts: {str(e)}, falling back to cached analyses")
            
            # Use the same optimization logic for calculating max_posts_int
            max_posts_int = min(requested_posts, cached_posts_count) if has_cached_posts else (requested_posts if requested_posts <= 50 else 50)
            
            cached_analyses = await get_cached_post_analyses(request.user_id, max_posts_int)
            
            if not cached_analyses:
                return JSONResponse(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    content={
                        "status": "error",
                        "error": f"Error fetching Instagram posts and no cached analyses found: {str(e)}",
                        "cached_posts_available": cached_posts_count,
                        "requested_posts": requested_posts
                    }
                )
            
            # Run batch analysis on cached data
            insights = analyze_post_batch(analyses=cached_analyses)
            
            return {
                "status": "success",
                "data": insights,
                "note": "Using cached analyses due to error fetching from Instagram API",
                "analysis_summary": {
                    "total_posts": len(cached_analyses),
                    "existing_analyses_used": len(cached_analyses),
                    "fresh_analyses_created": 0,
                    "fallback_to_cache": True,
                    "cached_posts_available": cached_posts_count,
                    "requested_posts": requested_posts,
                    "actual_posts_analyzed": len(cached_analyses)
                }
            }

    except Exception as e:
        error_msg = f"An unexpected error occurred during batch analysis: {str(e)}"
        logger.error(error_msg)
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={"status": "error", "error": error_msg}
        ) 