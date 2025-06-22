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
import httpx
import uuid
from datetime import datetime

from app.convex_toolkit.api.insta_convex import (
    get_instagram_tokens,
    store_instagram_posts_bulk,
    store_instagram_post_analysis,
    get_all_instagram_posts,
    store_instagram_batch_analysis,
    get_instagram_batch_analysis,
    update_instagram_batch_analysis_status
)
from app.instagram_toolkit.fetch_media_data import fetch_media_data
from app.instagram_toolkit.fetch_post_insights import fetch_post_insights
from app.instagram_toolkit.fetch_post_comments import fetch_post_comments
from app.agents.instagram.batch_analysis import analyze_post_batch
from app.utility.task_enqueue import enqueue_batch_analysis_task

router = APIRouter(
    tags=["Instagram"],
    responses={404: {"description": "Not found"}},
)

# Background task router (no prefix needed)
background_router = APIRouter(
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

class BatchAnalysisTaskPayload(BaseModel):
    """Payload model for background batch analysis task."""
    user_id: str = Field(..., description="The ID of the user requesting the analysis.")
    task_id: str = Field(..., description="Unique task identifier.")
    analysis_params: Dict[str, Any] = Field(..., description="Parameters for the batch analysis.")
    enqueued_at: str = Field(..., description="When the task was enqueued.")

class BatchAnalysisStatusResponse(BaseModel):
    """Response model for batch analysis status."""
    status: str = Field(..., description="Current status of the analysis.")
    task_id: Optional[str] = Field(None, description="Task ID if available.")
    progress: Optional[float] = Field(None, description="Progress percentage (0-100).")
    started_at: Optional[str] = Field(None, description="When analysis started.")
    completed_at: Optional[str] = Field(None, description="When analysis completed.")
    error: Optional[str] = Field(None, description="Error message if failed.")
    data: Optional[Dict[str, Any]] = Field(None, description="Analysis results if completed.")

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
        
        # Handle case where response is a string (error case)
        if isinstance(posts_response, str):
            logger.warning(f"Received string response instead of dict for user {user_id}: {posts_response}")
            return {}
        
        # Handle normal dictionary response
        if not isinstance(posts_response, dict):
            logger.warning(f"Unexpected response type for user {user_id}: {type(posts_response)}")
            return {}
            
        if not posts_response.get("success"):
            error_msg = posts_response.get("error", "Unknown error")
            logger.warning(f"Failed to fetch posts for existing analyses map: {error_msg}")
            return {}
        
        posts_data = posts_response.get("data", [])
        
        # Ensure posts_data is a list
        if not isinstance(posts_data, list):
            logger.warning(f"Expected list of posts but got {type(posts_data)} for user {user_id}")
            return {}
        
        # Create map of post_id -> analysis_data
        analyses_map = {}
        for post in posts_data:
            if not isinstance(post, dict):
                logger.warning(f"Skipping non-dict post for user {user_id}: {type(post)}")
                continue
                
            post_id = post.get("postId")
            if post_id and (post.get('analysis') or post.get('analysisMarkdown')):
                analyses_map[post_id] = post
        
        logger.info(f"Created existing analyses map with {len(analyses_map)} entries for user {user_id}")
        return analyses_map
        
    except Exception as e:
        logger.error(f"Error creating existing analyses map for user {user_id}: {str(e)}")
        logger.error(f"Exception type: {type(e).__name__}, Details: {repr(e)}")
        return {}


@router.post("/batch-analyze", response_model=Dict[str, Any])
async def batch_analyze_instagram_posts(
    request: BatchAnalysisRequest,
    request_obj: Request
):
    """
    Enqueue Instagram batch analysis as a background task.
    
    This endpoint now immediately enqueues the analysis task and returns a task ID
    for tracking. The actual analysis runs in the background.
    
    Args:
        request: The request payload containing user ID and analysis parameters
        request_obj: The incoming request object
        
    Returns:
        Dict containing:
            - status: "enqueued" or "error"
            - task_id: Unique task identifier for tracking
            - message: Description of the action taken
    """
    try:
        logger.info(f"Enqueueing Instagram batch analysis for user {request.user_id}, account {request.instagram_account_id}")
        
        # Prepare analysis parameters
        analysis_params = {
            "instagram_account_id": request.instagram_account_id,
            "max_posts": request.max_posts,
            "include_stories": request.include_stories,
            "include_comments": request.include_comments,
            "force_refresh": request.force_refresh
        }
        
        # Enqueue the batch analysis task
        enqueue_result = enqueue_batch_analysis_task(
            user_id=request.user_id,
            platform="instagram",
            analysis_params=analysis_params
        )
        
        if not enqueue_result.get("success"):
            return JSONResponse(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                content={
                    "status": "error",
                    "error": f"Failed to enqueue batch analysis: {enqueue_result.get('error')}",
                    "task_id": enqueue_result.get("task_id")
                }
            )
        
        task_id = enqueue_result["task_id"]
        
        # Update the analysis status in the database
        try:
            await update_instagram_batch_analysis_status(
                user_id=request.user_id,
                instagram_account_id=request.instagram_account_id,
                task_id=task_id,
                status="processing",
                started_at=datetime.utcnow().isoformat()
            )
        except Exception as e:
            logger.warning(f"Failed to update batch analysis status: {str(e)}")
            # Continue even if status update fails
        
        logger.info(f"Successfully enqueued Instagram batch analysis with task_id: {task_id}")
        
        return {
            "status": "enqueued",
            "task_id": task_id,
            "message": "Batch analysis has been enqueued and will run in the background",
            "enqueued_at": enqueue_result["enqueued_at"]
        }
        
    except Exception as e:
        error_msg = f"An unexpected error occurred while enqueueing batch analysis: {str(e)}"
        logger.error(error_msg)
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={"status": "error", "error": error_msg}
        )

@router.get("/batch-analyze-status/{user_id}/{instagram_account_id}", response_model=BatchAnalysisStatusResponse)
async def get_batch_analysis_status(
    user_id: str,
    instagram_account_id: str
):
    """
    Get the status of a batch analysis task.
    
    Args:
        user_id: The ID of the user
        instagram_account_id: The Instagram account ID
        
    Returns:
        BatchAnalysisStatusResponse with current status and results if completed
    """
    try:
        # Get the batch analysis record
        analysis_result = await get_instagram_batch_analysis(user_id, instagram_account_id)
        
        if not analysis_result or not analysis_result.get("success"):
            return BatchAnalysisStatusResponse(
                status="not_found",
                error="No batch analysis found for this account"
            )
        
        analysis_data = analysis_result.get("data")
        if not analysis_data:
            return BatchAnalysisStatusResponse(
                status="not_found",
                error="No analysis data available"
            )
        
        # Extract status information
        status_info = analysis_data.get("status", {})
        insights = analysis_data.get("insights")
        
        response = BatchAnalysisStatusResponse(
            status=status_info.get("status", "unknown"),
            task_id=status_info.get("task_id"),
            progress=status_info.get("progress"),
            started_at=status_info.get("started_at"),
            completed_at=status_info.get("completed_at"),
            error=status_info.get("error"),
            data=insights if insights else None
        )
        
        return response
        
    except Exception as e:
        logger.error(f"Error getting batch analysis status: {str(e)}")
        return BatchAnalysisStatusResponse(
            status="error",
            error=f"Failed to get status: {str(e)}"
        )

@background_router.post("/instagram/batch-analyze-task")
async def instagram_batch_analyze_task(payload: BatchAnalysisTaskPayload):
    """
    Background task handler for Instagram batch analysis.
    
    This endpoint runs the actual batch analysis in the background and updates
    the status throughout the process.
    """
    logger.info(f"🔥 BACKGROUND TASK ENDPOINT CALLED! Payload: {payload}")
    
    user_id = payload.user_id
    task_id = payload.task_id
    analysis_params = payload.analysis_params
    
    logger.info(f"Starting Instagram batch analysis task {task_id} for user {user_id}")
    
    try:
        # Update status to processing
        await update_instagram_batch_analysis_status(
            user_id=user_id,
            instagram_account_id=analysis_params["instagram_account_id"],
            task_id=task_id,
            status="processing",
            started_at=datetime.utcnow().isoformat(),
            progress=0
        )
        
        # Create a BatchAnalysisRequest from the parameters
        batch_request = BatchAnalysisRequest(
            user_id=user_id,
            instagram_account_id=analysis_params["instagram_account_id"],
            max_posts=analysis_params.get("max_posts", 50),
            include_stories=analysis_params.get("include_stories", True),
            include_comments=analysis_params.get("include_comments", True),
            force_refresh=analysis_params.get("force_refresh", False)
        )
        
        # Run the original batch analysis logic
        logger.info(f"Running Instagram batch analysis for task {task_id}")
        
        # Update progress
        await update_instagram_batch_analysis_status(
            user_id=user_id,
            instagram_account_id=analysis_params["instagram_account_id"],
            task_id=task_id,
            status="processing",
            progress=25
        )
        
        # Run the existing batch analysis logic
        result = await run_instagram_batch_analysis(batch_request)
        
        if result.get("status") == "success":
            # Update status to completed with results
            await update_instagram_batch_analysis_status(
                user_id=user_id,
                instagram_account_id=analysis_params["instagram_account_id"],
                task_id=task_id,
                status="completed",
                completed_at=datetime.utcnow().isoformat(),
                progress=100,
                results=result.get("data")
            )
            
            logger.info(f"Successfully completed Instagram batch analysis task {task_id}")
            
            return {
                "status": "completed",
                "task_id": task_id,
                "results": result.get("data")
            }
        else:
            # Update status to failed
            error_msg = result.get("error", "Unknown error occurred")
            await update_instagram_batch_analysis_status(
                user_id=user_id,
                instagram_account_id=analysis_params["instagram_account_id"],
                task_id=task_id,
                status="failed",
                completed_at=datetime.utcnow().isoformat(),
                error=error_msg
            )
            
            logger.error(f"Instagram batch analysis task {task_id} failed: {error_msg}")
            
            return {
                "status": "failed",
                "task_id": task_id,
                "error": error_msg
            }
        
    except Exception as e:
        error_msg = f"Exception in Instagram batch analysis task {task_id}: {str(e)}"
        logger.exception(error_msg)
        
        # Update status to failed
        try:
            await update_instagram_batch_analysis_status(
                user_id=user_id,
                instagram_account_id=analysis_params["instagram_account_id"],
                task_id=task_id,
                status="failed",
                completed_at=datetime.utcnow().isoformat(),
                error=str(e)
            )
        except Exception as status_error:
            logger.error(f"Failed to update status after task failure: {str(status_error)}")
        
        return {
            "status": "failed",
            "task_id": task_id,
            "error": str(e)
        }

async def run_instagram_batch_analysis(request: BatchAnalysisRequest) -> Dict[str, Any]:
    """
    Run the original Instagram batch analysis logic.
    
    This function contains the core batch analysis logic extracted from the
    original batch_analyze_instagram_posts function.
    """
    try:
        logger.info(f"Starting Instagram batch analysis for user {request.user_id}, account {request.instagram_account_id}")
        
        # Get Instagram tokens
        tokens_response = await get_instagram_tokens(request.user_id)
        if not tokens_response.get("success"):
            logger.error(f"Failed to get Instagram tokens for user {request.user_id}: {tokens_response.get('error')}")
            return {"status": "error", "error": "Failed to get Instagram tokens"}
        
        access_token = tokens_response.get("data", {}).get("tokens", {}).get("accessToken")
        if not access_token:
            logger.error(f"No access token found for user {request.user_id}")
            return {"status": "error", "error": "No Instagram access token found"}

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
                
                # Convert BatchAnalysisResponse object to dictionary for JSON serialization
                if hasattr(insights, 'model_dump'):
                    insights_dict = insights.model_dump()
                elif hasattr(insights, 'dict'):
                    insights_dict = insights.dict()
                else:
                    insights_dict = dict(insights) if insights else {}
                
                # Store the batch analysis results
                store_result = await store_instagram_batch_analysis(
                    user_id=request.user_id,
                    instagram_account_id=request.instagram_account_id,
                    insights=insights_dict
                )
                
                return {
                    "status": "success",
                    "data": insights_dict,
                    "note": f"Using cached analyses to avoid unnecessary API calls. User has {cached_posts_count} posts, requested {requested_posts}.",
                    "analysis_summary": {
                        "total_posts": len(cached_analyses),
                        "existing_analyses_used": len(cached_analyses),
                        "fresh_analyses_created": 0,
                        "fallback_to_cache": False,
                        "optimized_api_usage": True,
                        "cached_posts_available": cached_posts_count,
                        "requested_posts": requested_posts,
                        "storage_result": store_result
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
                return {"status": "error", "error": f"Failed to store posts: {store_result.get('error', {}).get('message')}"}
                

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
            
            # Convert BatchAnalysisResponse object to dictionary for JSON serialization
            if hasattr(insights, 'model_dump'):
                # Pydantic v2 method
                insights_dict = insights.model_dump()
            elif hasattr(insights, 'dict'):
                # Pydantic v1 method
                insights_dict = insights.dict()
            else:
                # Fallback: try to convert to dict directly
                insights_dict = dict(insights) if insights else {}
            
            logger.info(f"Converted batch insights to dict: {type(insights_dict)}")
            
            # Store the batch analysis results in the new instagramBatchAnalysis table
            logger.info("Storing Instagram batch analysis results...")
            store_result = await store_instagram_batch_analysis(
                user_id=request.user_id,
                instagram_account_id=request.instagram_account_id,
                insights=insights_dict
            )
            
            if not store_result.get('success'):
                logger.warning(f"Failed to store Instagram batch analysis: {store_result}")
                # Continue anyway since we have the results
            
            return {
                "status": "success",
                "data": insights_dict,
                "analysis_summary": {
                    "total_posts": len(analyses),
                    "existing_analyses_used": existing_count,
                    "fresh_analyses_created": fresh_count,
                    "force_refresh_enabled": request.force_refresh,
                    "existing_analyses_available": len(existing_analyses_map),
                    "requested_posts": requested_posts,
                    "actual_posts_analyzed": len(analyses),
                    "storage_result": store_result
                }
            }
            
        except Exception as e:
            # For any other error during API fetch, try to use cached data
            logger.warning(f"Error fetching Instagram posts: {str(e)}, falling back to cached analyses")
            
            # Use the same optimization logic for calculating max_posts_int
            max_posts_int = min(requested_posts, cached_posts_count) if has_cached_posts else (requested_posts if requested_posts <= 50 else 50)
            
            cached_analyses = await get_cached_post_analyses(request.user_id, max_posts_int)
            
            if not cached_analyses:
                return {
                    "status": "error",
                    "error": f"Error fetching Instagram posts and no cached analyses found: {str(e)}",
                    "cached_posts_available": cached_posts_count,
                    "requested_posts": requested_posts
                }
            
            # Run batch analysis on cached data
            insights = analyze_post_batch(analyses=cached_analyses)
            
            # Convert BatchAnalysisResponse object to dictionary for JSON serialization
            if hasattr(insights, 'model_dump'):
                insights_dict = insights.model_dump()
            elif hasattr(insights, 'dict'):
                insights_dict = insights.dict()
            else:
                insights_dict = dict(insights) if insights else {}
            
            # Store the batch analysis results
            store_result = await store_instagram_batch_analysis(
                user_id=request.user_id,
                instagram_account_id=request.instagram_account_id,
                insights=insights_dict
            )
            
            return {
                "status": "success",
                "data": insights_dict,
                "note": "Using cached analyses due to error fetching from Instagram API",
                "analysis_summary": {
                    "total_posts": len(cached_analyses),
                    "existing_analyses_used": len(cached_analyses),
                    "fresh_analyses_created": 0,
                    "fallback_to_cache": True,
                    "cached_posts_available": cached_posts_count,
                    "requested_posts": requested_posts,
                    "actual_posts_analyzed": len(cached_analyses),
                    "storage_result": store_result
                }
            }

    except Exception as e:
        logger.error(f"Error in Instagram batch analysis: {str(e)}")
        return {"status": "error", "error": str(e)} 