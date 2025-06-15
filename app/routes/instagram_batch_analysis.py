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
    store_instagram_post_analysis
)
from app.instagram_toolkit.fetch_media_data import fetch_media_data
from app.instagram_toolkit.fetch_post_insights import fetch_post_insights
from app.instagram_toolkit.fetch_post_comments import fetch_post_comments
from app.agents.instagram.batch_analysis import analyze_post_batch

router = APIRouter(
    prefix="/instagram",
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
        # Import here to avoid circular imports
        from app.convex_toolkit.api.insta_convex import get_all_instagram_posts
        
        # Fetch all posts for the user
        posts_response = await get_all_instagram_posts(user_id)
        
        if not posts_response.get("success"):
            logger.warning(f"Failed to fetch cached posts for user {user_id}: {posts_response.get('error')}")
            return []
        
        posts_data = posts_response.get("data", [])
        
        # Filter posts that have analysis and format them
        formatted_analyses = []
        
        for post in posts_data[:max_posts]:
            # Check if post has analysis data
            if post.get('analysis') or post.get('analysisMarkdown'):
                try:
                    # Format similar to YouTube structure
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
                "contentType": analysis.content_type,
                "engagementMetrics": analysis.engagement_metrics,
                "performanceInsights": analysis.performance_insights,
                "recommendations": analysis.recommendations,
                "summary": analysis.summary,
                "contentThemes": analysis.content_themes,
                "engagementPatterns": analysis.engagement_patterns,
                "keyPhrases": analysis.key_phrases
            }
        }
        
        logger.info(f"Successfully analyzed Instagram post {post_id}")
        return formatted_analysis
        
    except Exception as e:
        logger.error(f"Error analyzing Instagram post {post_id}: {str(e)}")
        return None


async def create_existing_analyses_map(user_id: str) -> Dict[str, Dict]:
    """
    Create a lookup map of existing post analyses to avoid individual database calls.
    
    Args:
        user_id: User ID to fetch analyses for
        
    Returns:
        Dictionary mapping post IDs to their analysis data
    """
    try:
        # Get all existing post analyses for the user
        from app.convex_toolkit.api.insta_convex import get_all_instagram_posts
        
        posts_response = await get_all_instagram_posts(user_id)
        
        if not posts_response.get("success"):
            logger.warning(f"Failed to fetch existing posts for map creation: {posts_response.get('error')}")
            return {}
        
        posts_data = posts_response.get("data", [])
        
        # Create the lookup map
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
    Analyze multiple Instagram posts from a user's account.
    
    This endpoint fetches all posts from the user's Instagram account and performs
    analysis on each post. It prioritizes using existing analyses to avoid
    redundant processing, but can be forced to refresh with force_refresh=True.
    If any error occurs during the API fetch, it falls back to using cached analyses.
    
    Args:
        request: The request payload containing user ID and optional parameters
        request_obj: The incoming request object
        
    Returns:
        Dict containing:
            - status: "success" or "error"
            - data: Batch analysis insights derived from individual post analyses
            - error: Error message if status is "error"
            - note: Optional note about using cached data or existing analyses
            - analysis_summary: Summary of how many analyses were existing vs fresh
    """
    try:
        logger.info(f"Starting Instagram batch analysis for user {request.user_id}")
        
        # Get Instagram tokens for API access
        tokens_response = await get_instagram_tokens(request.user_id)
        
        if not tokens_response.get("success"):
            logger.error(f"Failed to get Instagram tokens for user {request.user_id}: {tokens_response.get('error')}")
            # Fall back to cached analyses
            cached_analyses = await get_cached_post_analyses(request.user_id, request.max_posts)
            
            if not cached_analyses:
                return JSONResponse(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    content={
                        "status": "error",
                        "error": "No Instagram tokens found and no cached analyses available"
                    }
                )
            
            # Run batch analysis on cached data
            insights = analyze_post_batch(cached_analyses)
            
            # Convert Pydantic model to dict for proper serialization
            if hasattr(insights, 'model_dump'):
                insights_dict = insights.model_dump()
            elif hasattr(insights, 'dict'):
                insights_dict = insights.dict()
            else:
                insights_dict = insights
            
            return {
                "status": "success",
                "data": insights_dict,
                "note": "Using cached analyses due to missing Instagram tokens",
                "analysis_summary": {
                    "total_posts": len(cached_analyses),
                    "existing_analyses_used": len(cached_analyses),
                    "fresh_analyses_created": 0,
                    "fallback_to_cache": True
                }
            }
        
        access_token = tokens_response.get("data", {}).get("tokens", {}).get("accessToken")
        
        if not access_token:
            logger.error(f"No access token found for user {request.user_id}")
            # Fall back to cached analyses
            cached_analyses = await get_cached_post_analyses(request.user_id, request.max_posts)
            
            if not cached_analyses:
                return JSONResponse(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    content={
                        "status": "error",
                        "error": "No Instagram access token found and no cached analyses available"
                    }
                )
            
            # Run batch analysis on cached data
            insights = analyze_post_batch(cached_analyses)
            
            # Convert Pydantic model to dict for proper serialization
            if hasattr(insights, 'model_dump'):
                insights_dict = insights.model_dump()
            elif hasattr(insights, 'dict'):
                insights_dict = insights.dict()
            else:
                insights_dict = insights
            
            return {
                "status": "success",
                "data": insights_dict,
                "note": "Using cached analyses due to missing access token",
                "analysis_summary": {
                    "total_posts": len(cached_analyses),
                    "existing_analyses_used": len(cached_analyses),
                    "fresh_analyses_created": 0,
                    "fallback_to_cache": True
                }
            }
        
        # Try to get posts from Instagram API
        try:
            logger.info(f"Fetching Instagram media data for user {request.user_id}")
            media_data = await fetch_media_data(access_token)
            
            if 'error' in media_data:
                raise Exception(media_data['error'])
            
            posts = media_data.get('data', [])
            
            # Only limit posts if max_posts is reasonable, otherwise get all available posts
            if request.max_posts and request.max_posts < 500:
                posts = posts[:request.max_posts]
            # For "unlimited" requests (max_posts >= 500), use all available posts
            
            if not posts:
                raise Exception("No posts found for this Instagram account")
            
            # Create a lookup map of existing analyses to avoid individual database calls
            logger.info(f"Creating existing analyses lookup map for user {request.user_id}")
            existing_analyses_map = await create_existing_analyses_map(request.user_id)
            
            # Process each post - use existing analysis if available, create new if needed
            analyses = []
            existing_count = 0
            fresh_count = 0
            
            logger.info(f"Processing {len(posts)} Instagram posts (force_refresh: {request.force_refresh})")
            logger.info(f"Found {len(existing_analyses_map)} existing analyses to potentially reuse")
            
            for post in posts:
                try:
                    analysis = await get_or_create_post_analysis(
                        post=post,
                        user_id=request.user_id,
                        access_token=access_token,
                        existing_analyses_map=existing_analyses_map,
                        force_refresh=request.force_refresh
                    )
                    
                    if analysis:
                        analyses.append(analysis)
                        
                        # Check if this was an existing or fresh analysis
                        post_id = post.get('id')
                        if not request.force_refresh and post_id in existing_analyses_map:
                            existing_count += 1
                        else:
                            fresh_count += 1
                        
                        logger.info(f"Successfully processed Instagram post {post_id}")
                    
                except Exception as e:
                    logger.error(f"Error processing Instagram post {post.get('id', 'unknown')}: {str(e)}")
                    continue
            
            if not analyses:
                raise Exception("Failed to analyze any Instagram posts")
            
            # Run batch analysis to generate aggregated insights from the individual analyses
            logger.info(f"Running batch analysis on {len(analyses)} Instagram post analyses (existing: {existing_count}, fresh: {fresh_count})")
            insights = analyze_post_batch(analyses)
            
            # Convert Pydantic model to dict for proper serialization
            if hasattr(insights, 'model_dump'):
                insights_dict = insights.model_dump()
            elif hasattr(insights, 'dict'):
                insights_dict = insights.dict()
            else:
                insights_dict = insights
            
            # Log the final batch analysis insights
            logger.info("=" * 60)
            logger.info("FINAL INSTAGRAM BATCH ANALYSIS INSIGHTS")
            logger.info("=" * 60)
            
            if hasattr(insights, 'insights'):
                logger.info(f"Generated {len(insights.insights)} insight cards:")
                for i, insight in enumerate(insights.insights):
                    logger.info(f"\n--- INSIGHT CARD {i+1} ---")
                    logger.info(f"Title: {insight.title}")
                    logger.info(f"Impact: {insight.impact}")
                    logger.info(f"Platform: {insight.platform}")
                    logger.info(f"Why Now: {insight.whyNow}")
                    logger.info(f"Action Steps: {insight.actionSteps}")
                    logger.info(f"Expected Outcome: {insight.expectedOutcome}")
                    if insight.relatedItems:
                        logger.info(f"Related Items: {[f'{item.label}: {item.value}' for item in insight.relatedItems]}")
            else:
                logger.warning("Batch analysis insights do not have expected structure")
                logger.info(f"Raw insights: {insights}")
            
            logger.info("=" * 60)
            
            return {
                "status": "success",
                "data": insights_dict,
                "analysis_summary": {
                    "total_posts": len(analyses),
                    "existing_analyses_used": existing_count,
                    "fresh_analyses_created": fresh_count,
                    "force_refresh_enabled": request.force_refresh,
                    "existing_analyses_available": len(existing_analyses_map)
                }
            }
            
        except Exception as e:
            # For any error during API fetch, immediately try to use cached data
            logger.warning(f"Error fetching Instagram posts: {str(e)}, falling back to cached analyses")
            cached_analyses = await get_cached_post_analyses(request.user_id, request.max_posts)
            
            if not cached_analyses:
                return JSONResponse(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    content={
                        "status": "error",
                        "error": f"Error fetching Instagram posts and no cached analyses found: {str(e)}"
                    }
                )
            
            # Run batch analysis on cached data
            insights = analyze_post_batch(cached_analyses)
            
            # Convert Pydantic model to dict for proper serialization
            if hasattr(insights, 'model_dump'):
                insights_dict = insights.model_dump()
            elif hasattr(insights, 'dict'):
                insights_dict = insights.dict()
            else:
                insights_dict = insights
            
            return {
                "status": "success",
                "data": insights_dict,
                "note": "Using cached analyses due to error fetching from Instagram API",
                "analysis_summary": {
                    "total_posts": len(cached_analyses),
                    "existing_analyses_used": len(cached_analyses),
                    "fresh_analyses_created": 0,
                    "fallback_to_cache": True
                }
            }
            
    except Exception as e:
        error_msg = f"An unexpected error occurred during Instagram batch analysis: {str(e)}"
        logger.error(error_msg)
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={"status": "error", "error": error_msg}
        ) 