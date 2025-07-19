"""
Instagram Batch Analysis API

Simple, clean implementation that:
1. Fetches posts from Convex
2. Ensures all posts have analysis (creates if missing)
3. Runs batch analysis on complete list

Note: Status tracking is handled via Convex real-time subscriptions.
The frontend uses useQuery hooks to get real-time status updates directly
from the database without polling REST endpoints.
"""

from fastapi import APIRouter, HTTPException, status, Request, Query
from fastapi.responses import JSONResponse
from typing import Dict, Any, List, Optional
from pydantic import BaseModel, Field
import logging
from datetime import datetime

from app.convex_toolkit.api.insta_convex import (
    get_all_instagram_posts,
    store_instagram_post_analysis,
    store_instagram_batch_analysis,
    update_instagram_batch_analysis_status
)
from app.agents.instagram.batch_analysis import analyze_post_batch
from app.utility.task_enqueue import enqueue_batch_analysis_task

router = APIRouter(tags=["Instagram"], responses={404: {"description": "Not found"}})
background_router = APIRouter(tags=["Instagram"], responses={404: {"description": "Not found"}})

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)

class BatchAnalysisRequest(BaseModel):
    user_id: str = Field(..., description="The ID of the user requesting the analysis.")
    instagram_account_id: str = Field(..., description="The Instagram account ID to analyze.")
    max_posts: Optional[int] = Field(5, description="Maximum number of posts to analyze. Hard limit: 20 posts.")
    include_stories: Optional[bool] = Field(True, description="Whether to include stories in the analysis.")
    include_comments: Optional[bool] = Field(True, description="Whether to include comments in the analysis.")
    force_refresh: Optional[bool] = Field(False, description="Force refresh all post analyses.")
    # New fields for manual selection
    selection_mode: Optional[str] = Field("auto", description="Selection mode: 'auto' or 'manual'")
    selected_post_ids: Optional[List[str]] = Field([], description="List of post IDs for manual selection")

class BatchAnalysisTaskPayload(BaseModel):
    user_id: str = Field(..., description="The ID of the user requesting the analysis.")
    task_id: str = Field(..., description="Unique task identifier.")
    analysis_params: Dict[str, Any] = Field(..., description="Parameters for the batch analysis.")
    enqueued_at: str = Field(..., description="When the task was enqueued.")



async def run_instagram_batch_analysis(request: BatchAnalysisRequest, update_callback=None) -> Dict[str, Any]:
    # Runs the core Instagram batch analysis logic.
    """
    Simple batch analysis logic:
    1. Fetch posts from Convex
    2. For each post: if has analysis -> add to list, else -> create analysis and add to list
    3. Run batch analysis on complete list
    """
    try:
        logger.info(f"Starting batch analysis for user {request.user_id}")
        
        # Step 1: Fetch posts from Convex
        logger.info("Step 1 - Fetching posts from Convex...")
        posts_response = await get_all_instagram_posts(request.user_id)
        if not posts_response.get("success"):
            logger.error(f"Failed to fetch posts: {posts_response.get('error')}")
            return {"status": "error", "error": f"Failed to fetch posts: {posts_response.get('error')}"}
        
        posts_data = posts_response.get("data", [])
        if not posts_data:
            logger.warning("No Instagram posts found in database")
            return {"status": "error", "error": "We didn't spot any Instagram posts yet. No worries—this just means you're ahead of the curve! Keep creating amazing content and we'll be here when you're ready for insights! ✨"}
        
        # Handle case where posts_data might be wrapped in additional structure
        if isinstance(posts_data, dict) and "data" in posts_data:
            posts_data = posts_data["data"]
        elif isinstance(posts_data, dict) and not isinstance(posts_data, list):
            logger.error(f"posts_data is a dict but not the expected format: {list(posts_data.keys())}")
            # If it's a dict with other keys, it might be an error response or unexpected format
            return {"status": "error", "error": "Oops! Our Instagram data got a little mixed up. No biggie—our small but mighty dev team is on it! Thanks for your patience! 🚀"}
        
        # Ensure posts_data is a list to avoid slice errors
        if not isinstance(posts_data, list):
            logger.error(f"posts_data is still not a list after processing: {type(posts_data)}")
            return {"status": "error", "error": "Our Instagram data is taking a creative detour! Thanks for your patience while we get everything back on track! ✨"}
        
        logger.info(f"Found {len(posts_data)} total posts in database")
        
        # Determine which posts to process based on selection mode
        selection_mode = request.selection_mode or "auto"
        
        if selection_mode == "manual":
            # Manual selection mode - filter posts by selected IDs
            selected_ids = request.selected_post_ids or []
            if not selected_ids:
                return {"status": "error", "error": "Please select at least one post for manual analysis! 🎯"}
            
            # Filter posts to only include selected ones
            posts_to_process = []
            for post in posts_data:
                if isinstance(post, dict) and post.get('postId') in selected_ids:
                    posts_to_process.append(post)
            
            if not posts_to_process:
                return {"status": "error", "error": "None of the selected posts were found in your Instagram data. Please try refreshing your posts and selecting again! 🔄"}
            
            logger.info(f"Manual selection: Processing {len(posts_to_process)} posts from {len(selected_ids)} selected IDs")
        else:
            # Auto selection mode - use existing logic
            # HARD LIMIT: Enforce maximum of 20 posts
            requested_max = request.max_posts or 5
            # Ensure we have valid integer values for slicing and enforce hard limit
            if not isinstance(requested_max, int) or requested_max < 1:
                requested_max = 5
            
            # HARD LIMIT: Never allow more than 20 posts
            requested_max = min(requested_max, 20)
            
            actual_max_posts = min(requested_max, len(posts_data))
            
            # Safe slicing with explicit conversion to list if needed
            try:
                posts_to_process = list(posts_data[:actual_max_posts])
            except (TypeError, ValueError) as e:
                logger.error(f"Failed to slice posts_data: {str(e)}")
                return {"status": "error", "error": "Your Instagram posts are being a bit shy today! No worries—we'll get them sorted out and ready for analysis! 🎨"}
            
            logger.info(f"Auto selection: Processing {len(posts_to_process)} posts (requested max: {requested_max}, available: {len(posts_data)})")
        
        # Step 2: Ensure all posts have analysis
        analyses_list = []
        existing_count = 0
        created_count = 0
        skipped_count = 0
        
        for i, post in enumerate(posts_to_process):
            # Ensure post is a dictionary
            if not isinstance(post, dict):
                skipped_count += 1
                continue
                
            post_id = post.get('postId', f'unknown_post_{i}')
            logger.info(f"Processing post {i+1}/{len(posts_to_process)}: {post_id}")
            
            # Update progress based on posts requested (individual post analysis uses 0-80%)
            if update_callback:
                # Calculate progress based on the number of posts requested (posts_to_process), not total media count
                progress = int((i / len(posts_to_process)) * 80)
                await update_callback(progress)
            
            logger.info(f"Processing post {i+1}/{len(posts_to_process)}: {post_id}")
            
            # Always include both analysis and post data for batch agent
            analysis_data = post.get('analysis', {})
            post_data = post.get('data', {})
            if analysis_data:
                logger.info(f"Post {post_id} already has analysis - using existing")
                formatted_analysis = {
                    "id": post_id,
                    "data": post_data,
                    "analysis": analysis_data
                }
                analyses_list.append(formatted_analysis)
                existing_count += 1
                logger.info(f"Successfully added existing analysis for post {post_id}")
            else:
                logger.info(f"Post {post_id} needs new analysis - creating...")
                if not post_data or not isinstance(post_data, dict):
                    logger.warning(f"Post {post_id} has no valid data, skipping")
                    skipped_count += 1
                    continue
                try:
                    logger.info(f"Calling AI agent to analyze post {post_id}")
                    from app.agents.instagram.instagram_post import analyze_instagram_post
                    
                    # Fetch persona data for personalized analysis
                    persona_data = None
                    try:
                        from app.convex_toolkit.api.persona_convex import get_persona_convex
                        persona_data = await get_persona_convex(request.user_id)
                        if persona_data:
                            logger.info(f"Fetched persona data for user {request.user_id}")
                        else:
                            logger.info(f"No persona data found for user {request.user_id}")
                    except Exception as e:
                        logger.warning(f"Failed to fetch persona data: {str(e)}")
                    
                    analysis = await analyze_instagram_post(post_data=post_data, persona_data=persona_data)
                    if analysis:
                        logger.info(f"AI analysis successful for post {post_id}, storing in Convex...")
                        try:
                            analysis_data = {
                                "analysis": analysis.__dict__,
                                "markdown": analysis.format_for_display()
                            }
                            await store_instagram_post_analysis(request.user_id, post_id, analysis_data)
                            logger.info(f"Stored analysis for post {post_id}")
                        except Exception as e:
                            logger.warning(f"Failed to store analysis: {str(e)}")
                        formatted_analysis = {
                            "id": post_id,
                            "data": post_data,
                            "analysis": analysis.__dict__
                        }
                        analyses_list.append(formatted_analysis)
                        created_count += 1
                        logger.info(f"Successfully created and added new analysis for post {post_id}")
                    else:
                        logger.warning(f"Failed to analyze post {post_id}")
                        skipped_count += 1
                except Exception as e:
                    logger.error(f"Error analyzing post {post_id}: {str(e)}")
                    skipped_count += 1
        
                    continue
        if not analyses_list:
            logger.error("No posts could be analyzed (analyses_list is empty)")
            return {"status": "error", "error": "Your Instagram content is being a bit mysterious today! No worries—sometimes our AI needs a moment to work its magic. Keep creating amazing content! ✨"}
        
        logger.info(f"Prepared {len(analyses_list)} analyses (existing: {existing_count}, created: {created_count}, skipped: {skipped_count})")
        
        # Update progress to 85% - individual post analysis complete
        if update_callback:
            await update_callback(85)
        
        # Step 3: Run batch analysis (final step)
        logger.info("Running batch analysis agent...")
        
        try:
            logger.info("=== STARTING BATCH ANALYSIS AGENT ===")
            batch_insights = analyze_post_batch(analyses=analyses_list)
            
            if not batch_insights:
                logger.error("Batch analysis agent returned no insights")
                return {"status": "error", "error": "Our AI is taking a creative coffee break! ☕ Sometimes great insights need a moment to brew. Thanks for your patience—your insights will be worth the wait! ✨"}
            
            # Debug logging for the response
            logger.info(f"Batch analysis agent returned type: {type(batch_insights)}")
            logger.info(f"Batch analysis agent returned: {batch_insights}")
            
            # Use the new format_insights_for_display function that returns direct array
            from app.agents.instagram.batch_analysis import format_insights_for_display
            try:
                insights_array = format_insights_for_display(batch_insights)
                logger.info(f"Successfully formatted insights array with {len(insights_array)} items")
            except Exception as format_error:
                logger.error(f"Error formatting insights for display: {str(format_error)}")
                logger.error(f"Batch insights type: {type(batch_insights)}")
                logger.error(f"Batch insights content: {batch_insights}")
                
                # Create a fallback insights array
                fallback_insight = {
                    "platform": "instagram",
                    "title": "Content Analysis Complete",
                    "impact": "Impact: medium",
                    "highlightColor": "bg-heycontent-light-yellow",
                    "whyNow": ["Analysis of your Instagram content has been completed"],
                    "actionSteps": ["Review the individual post analyses for specific recommendations"],
                    "expectedOutcome": "Better understanding of your content performance",
                    "outcomeColor": "bg-heycontent-light-green",
                    "sourceDetails": ["Based on analysis of your Instagram posts"],
                    "relatedItems": [{"label": "Posts Analyzed", "value": str(len(analyses_list))}]
                }
                insights_array = [fallback_insight]
                logger.info("Using fallback insights array due to formatting error")
            
        except Exception as e:
            logger.error(f"Exception in batch analysis agent: {str(e)}")
            import traceback
            logger.error(f"Full traceback: {traceback.format_exc()}")
            
            # Provide more specific error messages based on the exception type
            if "validation" in str(e).lower() or "pydantic" in str(e).lower():
                error_msg = "Your Instagram data is being a bit creative with its format! No worries—our team is on it and we'll get everything sorted out! 🎨"
            elif "agent" in str(e).lower():
                error_msg = "Our AI is having a moment of creative inspiration! Sometimes the best insights need a little extra time to develop. Thanks for your patience! ✨"
            else:
                error_msg = "Your Instagram insights are brewing! ☕ Sometimes our AI needs a moment to work its magic. Keep creating amazing content—your insights will be worth the wait! 🚀"
                
            return {"status": "error", "error": error_msg}
        
        # Update progress to 95% - batch analysis complete, preparing response
        if update_callback:
            await update_callback(95)
        
        # Import universal data structure helpers
        from app.models.batch_analysis_models import create_batch_analysis_response
        
        # Create optimization details
        optimizations = {
            "cachedPostsUsed": existing_count,
            "apiCallsSaved": existing_count,  # Each cached post saves an API call
            "rateLimited": False,  # Instagram doesn't typically hit rate limits with our usage
            "fallbackToCache": existing_count > 0
        }
        
        # Create standardized response using universal format
        standardized_response = create_batch_analysis_response(
            platform="instagram",
            insights_array=insights_array,
            analyzed_count=len(analyses_list),
            requested_count=requested_max,  # Use actual requested count after hard limit enforcement
            total_available=existing_count + created_count,
            task_id=f"instagram-batch-{request.user_id}",
            optimizations=optimizations
        )
        
        # Store results using universal format
        store_result = await store_instagram_batch_analysis(
            user_id=request.user_id,
            instagram_account_id=request.instagram_account_id,
            insights=standardized_response
        )
        
        # Final progress update will be done by caller
        logger.info("=== BATCH ANALYSIS COMPLETED SUCCESSFULLY ===")
        
        # Return the standardized response
        return {
            "status": "success",
            "data": standardized_response
        }
        
    except Exception as e:
        logger.error(f"CRITICAL ERROR in batch analysis: {str(e)}")
        logger.error(f"Exception type: {type(e)}")
        import traceback
        logger.error(f"Full traceback: {traceback.format_exc()}")
        logger.error(f"Error in batch analysis: {str(e)}")
        return {"status": "error", "error": "Your Instagram insights are brewing! ☕ Sometimes our AI needs a moment to work its magic. Keep creating amazing content—your insights will be worth the wait! 🚀"}

@router.post("/batch-analyze", response_model=Dict[str, Any])
async def batch_analyze_instagram_posts(request: BatchAnalysisRequest, request_obj: Request):
    # Enqueues Instagram batch analysis as a background task.
    """Enqueue Instagram batch analysis as a background task."""
    try:
        logger.info(f"Enqueueing batch analysis for user {request.user_id}")
        
        # Enforce hard limit of 20 posts
        max_posts = request.max_posts or 5
        max_posts = min(max_posts, 20)
        
        analysis_params = {
            "instagram_account_id": request.instagram_account_id,
            "max_posts": max_posts,
            "include_stories": request.include_stories,
            "include_comments": request.include_comments,
            "force_refresh": request.force_refresh,
            "selection_mode": request.selection_mode or "auto",
            "selected_post_ids": request.selected_post_ids or []
        }
        
        enqueue_result = enqueue_batch_analysis_task(
            user_id=request.user_id,
            platform="instagram",
            analysis_params=analysis_params
        )
        
        if not enqueue_result.get("success"):
            logger.error(f"Failed to enqueue: {enqueue_result.get('error')}")
            return JSONResponse(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                content={"status": "error", "error": "Your Instagram analysis is taking a creative detour! No worries—our team is on it and we'll get everything sorted out! 🚀"}
            )
        
        task_id = enqueue_result["task_id"]
        
        # Update status in database
        try:
            logger.info(f"Updating initial status to 'processing'...")
            await update_instagram_batch_analysis_status(
                user_id=request.user_id,
                instagram_account_id=request.instagram_account_id,
                task_id=task_id,
                status="processing",
                started_at=datetime.utcnow().isoformat()
            )
        except Exception as e:
            logger.warning(f"Failed to update status: {str(e)}")
        
        response_data = {
            "status": "enqueued",
            "task_id": task_id,
            "message": "Batch analysis enqueued and will run in background",
            "enqueued_at": enqueue_result["enqueued_at"]
        }
        return response_data
        
    except Exception as e:
        logger.error(f"CRITICAL ERROR enqueueing batch analysis: {str(e)}")
        logger.error(f"Exception type: {type(e)}")
        import traceback
        logger.error(f"Full traceback: {traceback.format_exc()}")
        logger.error(f"Error enqueueing batch analysis: {str(e)}")
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={"status": "error", "error": "Oops! Even the best creators hit a snag sometimes. Thanks for being awesome and sticking with us. Your insights will be worth the wait! ✨"}
        )


@background_router.post("/instagram/batch-analyze-task")
async def instagram_batch_analyze_task(payload: BatchAnalysisTaskPayload):
    # Handles the background task for Instagram batch analysis.
    """Background task handler for Instagram batch analysis."""
    user_id = payload.user_id
    task_id = payload.task_id
    analysis_params = payload.analysis_params
    
    logger.info(f"Starting background task {task_id} for user {user_id}")
    
    try:
        # Update to processing
        logger.info(f"Updating status to 'processing' with progress 0%")
        await update_instagram_batch_analysis_status(
            user_id=user_id,
            instagram_account_id=analysis_params["instagram_account_id"],
            task_id=task_id,
            status="processing",
            started_at=datetime.utcnow().isoformat(),
            progress=0
        )
        
        # Create request from parameters (max_posts already enforced in enqueue function)
        batch_request = BatchAnalysisRequest(
            user_id=user_id,
            instagram_account_id=analysis_params["instagram_account_id"],
            max_posts=analysis_params.get("max_posts", 5),  # Fallback to 5 (matching new default)
            include_stories=analysis_params.get("include_stories", True),
            include_comments=analysis_params.get("include_comments", True),
            force_refresh=analysis_params.get("force_refresh", False),
            selection_mode=analysis_params.get("selection_mode", "auto"),
            selected_post_ids=analysis_params.get("selected_post_ids", [])
        )
        
        # Create progress update callback
        async def update_progress(progress):
            await update_instagram_batch_analysis_status(
                user_id=user_id,
                instagram_account_id=analysis_params["instagram_account_id"],
                task_id=task_id,
                status="processing",
                progress=progress
            )
        
        # Run analysis with progress updates
        result = await run_instagram_batch_analysis(batch_request, update_progress)
        
        if result.get("status") == "success":
            logger.info(f"Analysis successful! Updating status to 'completed'")
            await update_instagram_batch_analysis_status(
                user_id=user_id,
                instagram_account_id=analysis_params["instagram_account_id"],
                task_id=task_id,
                status="completed",
                completed_at=datetime.utcnow().isoformat(),
                progress=100,
                results=result.get("data")
            )
            logger.info(f"=== BACKGROUND TASK COMPLETED SUCCESSFULLY ===")
            return {"status": "completed", "task_id": task_id, "results": result.get("data")}
        else:
            error_msg = result.get("error", "Unknown error")
            logger.warning(f"Analysis failed with error: {error_msg}")
            await update_instagram_batch_analysis_status(
                user_id=user_id,
                instagram_account_id=analysis_params["instagram_account_id"],
                task_id=task_id,
                status="failed",
                completed_at=datetime.utcnow().isoformat(),
                error=error_msg
            )
            logger.info(f"=== BACKGROUND TASK FAILED ===")
            return {"status": "failed", "task_id": task_id, "error": error_msg}
        
    except Exception as e:
        logger.exception(f"EXCEPTION in background task: {str(e)}")
        logger.exception(f"Exception type: {type(e)}")
        import traceback
        logger.exception(f"Full traceback: {traceback.format_exc()}")
        try:
            logger.info(f"Attempting to update status to 'failed'")
            await update_instagram_batch_analysis_status(
                user_id=user_id,
                instagram_account_id=analysis_params["instagram_account_id"],
                task_id=task_id,
                status="failed",
                completed_at=datetime.utcnow().isoformat(),
                error=str(e)
            )
            logger.info(f"Status update to 'failed' successful")
        except Exception as status_update_error:
            logger.warning(f"WARNING - Failed to update status to 'failed': {str(status_update_error)}")
            pass
        logger.info(f"=== BACKGROUND TASK FAILED WITH EXCEPTION ===")
        return {"status": "failed", "task_id": task_id, "error": "Your Instagram insights are brewing! ☕ Sometimes our AI needs a moment to work its magic. Keep creating amazing content—your insights will be worth the wait! 🚀"}

@router.post("/reset-stuck-status")
async def reset_stuck_instagram_status(
    user_id: str = Query(..., description="User ID"),
    instagram_account_id: str = Query(..., description="Instagram account ID")
):
    # Resets a stuck processing status for Instagram batch analysis.
    """Reset stuck processing status for Instagram batch analysis."""
    try:
        await update_instagram_batch_analysis_status(
            user_id=user_id,
            instagram_account_id=instagram_account_id,
            task_id="manual-reset",
            status="failed",
            completed_at=datetime.utcnow().isoformat(),
            error="Status reset due to stuck processing state"
        )
        return {"status": "success", "message": "Your Instagram analysis status has been refreshed! Ready to unlock those amazing insights! ✨"}
    except Exception as e:
        logger.error(f"Error resetting status: {str(e)}")
        return JSONResponse(status_code=500, content={"status": "error", "error": "Oops! Even the best creators hit a snag sometimes. Thanks for being awesome and sticking with us! ✨"})

