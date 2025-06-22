"""
Instagram Batch Analysis API

Simple, clean implementation that:
1. Fetches posts from Convex
2. Ensures all posts have analysis (creates if missing)
3. Runs batch analysis on complete list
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
    get_instagram_batch_analysis,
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
    max_posts: Optional[int] = Field(50, description="Maximum number of posts to analyze.")
    include_stories: Optional[bool] = Field(True, description="Whether to include stories in the analysis.")
    include_comments: Optional[bool] = Field(True, description="Whether to include comments in the analysis.")
    force_refresh: Optional[bool] = Field(False, description="Force refresh all post analyses.")

class BatchAnalysisTaskPayload(BaseModel):
    user_id: str = Field(..., description="The ID of the user requesting the analysis.")
    task_id: str = Field(..., description="Unique task identifier.")
    analysis_params: Dict[str, Any] = Field(..., description="Parameters for the batch analysis.")
    enqueued_at: str = Field(..., description="When the task was enqueued.")

class BatchAnalysisStatusResponse(BaseModel):
    status: str = Field(..., description="Current status of the analysis.")
    task_id: Optional[str] = Field(None, description="Task ID if available.")
    progress: Optional[float] = Field(None, description="Progress percentage (0-100).")
    started_at: Optional[str] = Field(None, description="When analysis started.")
    completed_at: Optional[str] = Field(None, description="When analysis completed.")
    error: Optional[str] = Field(None, description="Error message if failed.")
    data: Optional[Dict[str, Any]] = Field(None, description="Analysis results if completed.")

async def run_instagram_batch_analysis(request: BatchAnalysisRequest, update_callback=None) -> Dict[str, Any]:
    """
    Simple batch analysis logic:
    1. Fetch posts from Convex
    2. For each post: if has analysis -> add to list, else -> create analysis and add to list
    3. Run batch analysis on complete list
    """
    try:
        print("🔍 BATCH_DEBUG: === STARTING INSTAGRAM BATCH ANALYSIS ===")
        print(f"🔍 BATCH_DEBUG: User ID: {request.user_id}")
        print(f"🔍 BATCH_DEBUG: Instagram Account ID: {request.instagram_account_id}")
        print(f"🔍 BATCH_DEBUG: Requested max_posts: {request.max_posts}")
        logger.info(f"Starting batch analysis for user {request.user_id}")
        
        # Step 1: Fetch posts from Convex
        print("🔍 BATCH_DEBUG: Step 1 - Fetching posts from Convex...")
        posts_response = await get_all_instagram_posts(request.user_id)
        if not posts_response.get("success"):
            print(f"🔍 BATCH_DEBUG: ERROR - Failed to fetch posts: {posts_response.get('error')}")
            return {"status": "error", "error": f"Failed to fetch posts: {posts_response.get('error')}"}
        
        posts_data = posts_response.get("data", [])
        if not posts_data:
            print("🔍 BATCH_DEBUG: ERROR - No Instagram posts found in database")
            return {"status": "error", "error": "No Instagram posts found. Please refresh your posts first."}
        
        print(f"🔍 BATCH_DEBUG: Found {len(posts_data)} total posts in database")
        
        # FIXED: Limit to max_posts but never exceed available posts
        requested_max = request.max_posts or 50
        actual_max_posts = min(requested_max, len(posts_data))
        posts_to_process = posts_data[:actual_max_posts]
        
        print(f"🔍 BATCH_DEBUG: Requested max_posts: {requested_max}")
        print(f"🔍 BATCH_DEBUG: Available posts in DB: {len(posts_data)}")
        print(f"🔍 BATCH_DEBUG: Actual posts to process: {actual_max_posts}")
        logger.info(f"Processing {len(posts_to_process)} posts (requested max: {requested_max}, available: {len(posts_data)})")
        
        # Step 2: Ensure all posts have analysis
        print("🔍 BATCH_DEBUG: Step 2 - Processing individual posts...")
        analyses_list = []
        existing_count = 0
        created_count = 0
        skipped_count = 0
        
        for i, post in enumerate(posts_to_process):
            print(f"🔍 BATCH_DEBUG: Processing post {i+1}/{len(posts_to_process)}: {post.get('postId')}")
            
            # Update progress (individual post analysis uses 0-80%)
            if update_callback:
                progress = int((i / len(posts_to_process)) * 80)
                print(f"🔍 BATCH_DEBUG: Updating progress to {progress}%")
                await update_callback(progress)
            
            logger.info(f"Processing post {i+1}/{len(posts_to_process)}: {post.get('postId')}")
            
            if post.get('analysis'):
                print(f"🔍 BATCH_DEBUG: Post {post.get('postId')} already has analysis - using existing")
                # Post already has analysis - format and add to list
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
                analyses_list.append(formatted_analysis)
                existing_count += 1
                print(f"🔍 BATCH_DEBUG: Successfully added existing analysis for post {post.get('postId')}")
            else:
                print(f"🔍 BATCH_DEBUG: Post {post.get('postId')} needs new analysis - creating...")
                # Post needs analysis - create it
                post_data = post.get("data", {})
                if not post_data:
                    print(f"🔍 BATCH_DEBUG: WARNING - Post {post.get('postId')} has no data, skipping")
                    logger.warning(f"Post {post.get('postId')} has no data, skipping")
                    skipped_count += 1
                    continue
                
                try:
                    print(f"🔍 BATCH_DEBUG: Calling AI agent to analyze post {post.get('postId')}")
                    from app.agents.instagram.instagram_post import analyze_instagram_post
                    analysis = await analyze_instagram_post(post_data=post_data, metrics={})
                    
                    if analysis:
                        print(f"🔍 BATCH_DEBUG: AI analysis successful for post {post.get('postId')}, storing in Convex...")
                        # Store new analysis in Convex
                        try:
                            analysis_data = {
                                "analysis": analysis.__dict__,
                                "markdown": analysis.format_for_display()
                            }
                            await store_instagram_post_analysis(request.user_id, post.get('postId'), analysis_data)
                            print(f"🔍 BATCH_DEBUG: Successfully stored analysis for post {post.get('postId')}")
                            logger.info(f"Stored analysis for post {post.get('postId')}")
                        except Exception as e:
                            print(f"🔍 BATCH_DEBUG: WARNING - Failed to store analysis for post {post.get('postId')}: {str(e)}")
                            logger.warning(f"Failed to store analysis: {str(e)}")
                        
                        # Format for batch processing
                        formatted_analysis = {
                            "id": post.get("postId"),
                            "data": post_data,
                            "statistics": {
                                "likes": post_data.get("like_count", 0),
                                "comments": post_data.get("comments_count", 0)
                            },
                            "analysis": {
                                "contentType": getattr(analysis, 'content_type', ""),
                                "engagementMetrics": getattr(analysis, 'engagement_metrics', {}),
                                "performanceInsights": getattr(analysis, 'performance_insights', []),
                                "recommendations": getattr(analysis, 'recommendations', []),
                                "summary": getattr(analysis, 'summary', ""),
                                "contentThemes": getattr(analysis, 'content_themes', []),
                                "engagementPatterns": getattr(analysis, 'engagement_patterns', {}),
                                "keyPhrases": getattr(analysis, 'key_phrases', [])
                            }
                        }
                        analyses_list.append(formatted_analysis)
                        created_count += 1
                        print(f"🔍 BATCH_DEBUG: Successfully created and added new analysis for post {post.get('postId')}")
                    else:
                        print(f"🔍 BATCH_DEBUG: ERROR - AI analysis failed for post {post.get('postId')}")
                        logger.warning(f"Failed to analyze post {post.get('postId')}")
                        skipped_count += 1
                except Exception as e:
                    print(f"🔍 BATCH_DEBUG: ERROR - Exception analyzing post {post.get('postId')}: {str(e)}")
                    logger.error(f"Error analyzing post {post.get('postId')}: {str(e)}")
                    skipped_count += 1
                    continue
        
        if not analyses_list:
            print("🔍 BATCH_DEBUG: ERROR - No posts could be analyzed (analyses_list is empty)")
            return {"status": "error", "error": "No posts could be analyzed"}
        
        print(f"🔍 BATCH_DEBUG: Individual post processing complete!")
        print(f"🔍 BATCH_DEBUG: Total analyses prepared: {len(analyses_list)}")
        print(f"🔍 BATCH_DEBUG: Existing analyses used: {existing_count}")
        print(f"🔍 BATCH_DEBUG: Fresh analyses created: {created_count}")
        print(f"🔍 BATCH_DEBUG: Posts skipped: {skipped_count}")
        logger.info(f"Prepared {len(analyses_list)} analyses (existing: {existing_count}, created: {created_count}, skipped: {skipped_count})")
        
        # Update progress to 85%
        if update_callback:
            print("🔍 BATCH_DEBUG: Updating progress to 85%")
            await update_callback(85)
        
        # Step 3: Run batch analysis (final step)
        print("🔍 BATCH_DEBUG: Step 3 - Running batch analysis agent...")
        logger.info("Running batch analysis agent...")
        insights = analyze_post_batch(analyses=analyses_list)
        
        if not insights:
            print("🔍 BATCH_DEBUG: ERROR - Batch analysis agent returned no insights")
            return {"status": "error", "error": "Failed to generate batch insights"}
        
        print(f"🔍 BATCH_DEBUG: Batch analysis agent completed successfully")
        print(f"🔍 BATCH_DEBUG: Insights type: {type(insights)}")
        
        # Convert to dict
        if hasattr(insights, 'model_dump'):
            insights_dict = insights.model_dump()
            print("🔍 BATCH_DEBUG: Converted insights using model_dump()")
        elif hasattr(insights, 'dict'):
            insights_dict = insights.dict()
            print("🔍 BATCH_DEBUG: Converted insights using dict()")
        else:
            insights_dict = dict(insights) if insights else {}
            print("🔍 BATCH_DEBUG: Converted insights using dict() fallback")
        
        print(f"🔍 BATCH_DEBUG: Insights dict keys: {list(insights_dict.keys()) if insights_dict else 'No keys'}")
        
        # Update progress to 95%
        if update_callback:
            print("🔍 BATCH_DEBUG: Updating progress to 95%")
            await update_callback(95)
        
        # Store results
        print("🔍 BATCH_DEBUG: Storing results in Convex...")
        store_result = await store_instagram_batch_analysis(
            user_id=request.user_id,
            instagram_account_id=request.instagram_account_id,
            insights=insights_dict
        )
        print(f"🔍 BATCH_DEBUG: Store result: {store_result}")
        
        # Final progress update will be done by caller
        print("🔍 BATCH_DEBUG: === BATCH ANALYSIS COMPLETED SUCCESSFULLY ===")
        
        return {
            "status": "success",
            "data": {
                "insights": insights_dict,
                "analyzed_posts": len(analyses_list),
                "analysis_summary": {
                    "total_posts": len(analyses_list),
                    "existing_analyses_used": existing_count,
                    "fresh_analyses_created": created_count,
                    "posts_skipped": skipped_count,
                    "storage_result": store_result
                }
            }
        }
        
    except Exception as e:
        print(f"🔍 BATCH_DEBUG: CRITICAL ERROR in batch analysis: {str(e)}")
        print(f"🔍 BATCH_DEBUG: Exception type: {type(e)}")
        import traceback
        print(f"🔍 BATCH_DEBUG: Full traceback: {traceback.format_exc()}")
        logger.error(f"Error in batch analysis: {str(e)}")
        return {"status": "error", "error": str(e)}

@router.post("/batch-analyze", response_model=Dict[str, Any])
async def batch_analyze_instagram_posts(request: BatchAnalysisRequest, request_obj: Request):
    """Enqueue Instagram batch analysis as a background task."""
    try:
        print(f"🔍 ENQUEUE_DEBUG: === ENQUEUEING BATCH ANALYSIS ===")
        print(f"🔍 ENQUEUE_DEBUG: User ID: {request.user_id}")
        print(f"🔍 ENQUEUE_DEBUG: Instagram Account ID: {request.instagram_account_id}")
        print(f"🔍 ENQUEUE_DEBUG: Max posts: {request.max_posts}")
        logger.info(f"Enqueueing batch analysis for user {request.user_id}")
        
        analysis_params = {
            "instagram_account_id": request.instagram_account_id,
            "max_posts": request.max_posts,
            "include_stories": request.include_stories,
            "include_comments": request.include_comments,
            "force_refresh": request.force_refresh
        }
        print(f"🔍 ENQUEUE_DEBUG: Analysis params: {analysis_params}")
        
        print(f"🔍 ENQUEUE_DEBUG: Calling enqueue_batch_analysis_task...")
        enqueue_result = enqueue_batch_analysis_task(
            user_id=request.user_id,
            platform="instagram",
            analysis_params=analysis_params
        )
        print(f"🔍 ENQUEUE_DEBUG: Enqueue result: {enqueue_result}")
        
        if not enqueue_result.get("success"):
            print(f"🔍 ENQUEUE_DEBUG: ERROR - Failed to enqueue: {enqueue_result.get('error')}")
            return JSONResponse(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                content={"status": "error", "error": f"Failed to enqueue: {enqueue_result.get('error')}"}
            )
        
        task_id = enqueue_result["task_id"]
        print(f"🔍 ENQUEUE_DEBUG: Successfully enqueued with task_id: {task_id}")
        
        # Update status in database
        try:
            print(f"🔍 ENQUEUE_DEBUG: Updating initial status to 'processing'...")
            await update_instagram_batch_analysis_status(
                user_id=request.user_id,
                instagram_account_id=request.instagram_account_id,
                task_id=task_id,
                status="processing",
                started_at=datetime.utcnow().isoformat()
            )
            print(f"🔍 ENQUEUE_DEBUG: Initial status update successful")
        except Exception as e:
            print(f"🔍 ENQUEUE_DEBUG: WARNING - Failed to update initial status: {str(e)}")
            logger.warning(f"Failed to update status: {str(e)}")
        
        response_data = {
            "status": "enqueued",
            "task_id": task_id,
            "message": "Batch analysis enqueued and will run in background",
            "enqueued_at": enqueue_result["enqueued_at"]
        }
        print(f"🔍 ENQUEUE_DEBUG: === ENQUEUE SUCCESSFUL - RETURNING RESPONSE ===")
        print(f"🔍 ENQUEUE_DEBUG: Response: {response_data}")
        return response_data
        
    except Exception as e:
        print(f"🔍 ENQUEUE_DEBUG: CRITICAL ERROR enqueueing batch analysis: {str(e)}")
        print(f"🔍 ENQUEUE_DEBUG: Exception type: {type(e)}")
        import traceback
        print(f"🔍 ENQUEUE_DEBUG: Full traceback: {traceback.format_exc()}")
        logger.error(f"Error enqueueing batch analysis: {str(e)}")
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={"status": "error", "error": str(e)}
        )

@router.get("/batch-analyze-status/{user_id}/{instagram_account_id}", response_model=BatchAnalysisStatusResponse)
async def get_batch_analysis_status(user_id: str, instagram_account_id: str):
    """Get the status of a batch analysis task."""
    try:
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
        
        status_info = analysis_data.get("status", {})
        insights = analysis_data.get("insights")
        
        return BatchAnalysisStatusResponse(
            status=status_info.get("status", "unknown"),
            task_id=status_info.get("task_id"),
            progress=status_info.get("progress"),
            started_at=status_info.get("started_at"),
            completed_at=status_info.get("completed_at"),
            error=status_info.get("error"),
            data=insights if insights else None
        )
        
    except Exception as e:
        logger.error(f"Error getting status: {str(e)}")
        return BatchAnalysisStatusResponse(
            status="error",
            error=f"Failed to get status: {str(e)}"
        )

@background_router.post("/instagram/batch-analyze-task")
async def instagram_batch_analyze_task(payload: BatchAnalysisTaskPayload):
    """Background task handler for Instagram batch analysis."""
    user_id = payload.user_id
    task_id = payload.task_id
    analysis_params = payload.analysis_params
    
    print(f"🔍 TASK_DEBUG: === BACKGROUND TASK STARTED ===")
    print(f"🔍 TASK_DEBUG: Task ID: {task_id}")
    print(f"🔍 TASK_DEBUG: User ID: {user_id}")
    print(f"🔍 TASK_DEBUG: Analysis params: {analysis_params}")
    logger.info(f"Starting background task {task_id} for user {user_id}")
    
    try:
        # Update to processing
        print(f"🔍 TASK_DEBUG: Updating status to 'processing' with progress 0%")
        await update_instagram_batch_analysis_status(
            user_id=user_id,
            instagram_account_id=analysis_params["instagram_account_id"],
            task_id=task_id,
            status="processing",
            started_at=datetime.utcnow().isoformat(),
            progress=0
        )
        print(f"🔍 TASK_DEBUG: Status update successful")
        
        # Create request from parameters
        print(f"🔍 TASK_DEBUG: Creating BatchAnalysisRequest...")
        batch_request = BatchAnalysisRequest(
            user_id=user_id,
            instagram_account_id=analysis_params["instagram_account_id"],
            max_posts=analysis_params.get("max_posts", 50),
            include_stories=analysis_params.get("include_stories", True),
            include_comments=analysis_params.get("include_comments", True),
            force_refresh=analysis_params.get("force_refresh", False)
        )
        print(f"🔍 TASK_DEBUG: BatchAnalysisRequest created successfully")
        
        # Create progress update callback
        async def update_progress(progress):
            print(f"🔍 TASK_DEBUG: Progress callback called with {progress}%")
            await update_instagram_batch_analysis_status(
                user_id=user_id,
                instagram_account_id=analysis_params["instagram_account_id"],
                task_id=task_id,
                status="processing",
                progress=progress
            )
            print(f"🔍 TASK_DEBUG: Progress update to {progress}% successful")
        
        # Run analysis with progress updates
        print(f"🔍 TASK_DEBUG: Calling run_instagram_batch_analysis...")
        result = await run_instagram_batch_analysis(batch_request, update_progress)
        print(f"🔍 TASK_DEBUG: run_instagram_batch_analysis returned: {result.get('status')}")
        
        if result.get("status") == "success":
            print(f"🔍 TASK_DEBUG: Analysis successful! Updating status to 'completed'")
            await update_instagram_batch_analysis_status(
                user_id=user_id,
                instagram_account_id=analysis_params["instagram_account_id"],
                task_id=task_id,
                status="completed",
                completed_at=datetime.utcnow().isoformat(),
                progress=100,
                results=result.get("data")
            )
            print(f"🔍 TASK_DEBUG: === BACKGROUND TASK COMPLETED SUCCESSFULLY ===")
            return {"status": "completed", "task_id": task_id, "results": result.get("data")}
        else:
            error_msg = result.get("error", "Unknown error")
            print(f"🔍 TASK_DEBUG: Analysis failed with error: {error_msg}")
            await update_instagram_batch_analysis_status(
                user_id=user_id,
                instagram_account_id=analysis_params["instagram_account_id"],
                task_id=task_id,
                status="failed",
                completed_at=datetime.utcnow().isoformat(),
                error=error_msg
            )
            print(f"🔍 TASK_DEBUG: === BACKGROUND TASK FAILED ===")
            return {"status": "failed", "task_id": task_id, "error": error_msg}
        
    except Exception as e:
        print(f"🔍 TASK_DEBUG: CRITICAL EXCEPTION in background task: {str(e)}")
        print(f"🔍 TASK_DEBUG: Exception type: {type(e)}")
        import traceback
        print(f"🔍 TASK_DEBUG: Full traceback: {traceback.format_exc()}")
        logger.exception(f"Exception in task {task_id}: {str(e)}")
        try:
            print(f"🔍 TASK_DEBUG: Attempting to update status to 'failed'")
            await update_instagram_batch_analysis_status(
                user_id=user_id,
                instagram_account_id=analysis_params["instagram_account_id"],
                task_id=task_id,
                status="failed",
                completed_at=datetime.utcnow().isoformat(),
                error=str(e)
            )
            print(f"🔍 TASK_DEBUG: Status update to 'failed' successful")
        except Exception as status_update_error:
            print(f"🔍 TASK_DEBUG: ERROR - Failed to update status to 'failed': {str(status_update_error)}")
            pass
        print(f"🔍 TASK_DEBUG: === BACKGROUND TASK FAILED WITH EXCEPTION ===")
        return {"status": "failed", "task_id": task_id, "error": str(e)}

@router.post("/reset-stuck-status")
async def reset_stuck_instagram_status(
    user_id: str = Query(..., description="User ID"),
    instagram_account_id: str = Query(..., description="Instagram account ID")
):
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
        return {"status": "success", "message": "Instagram batch analysis status has been reset"}
    except Exception as e:
        logger.error(f"Error resetting status: {str(e)}")
        return JSONResponse(status_code=500, content={"status": "error", "error": str(e)}) 