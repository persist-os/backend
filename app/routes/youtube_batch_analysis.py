"""
API route handlers and HTTP logic for YouTube Batch Analysis.
Business logic is in youtube_batch_core.py, models in youtube_batch_models.py, and background tasks in youtube_batch_tasks.py.
"""
from fastapi import APIRouter, HTTPException, status, Request, Query
from fastapi.responses import JSONResponse
from typing import Dict, Any
from datetime import datetime
import logging
from app.agents.youtube.youtube_batch_core import run_youtube_batch_analysis, get_cached_analyses
from app.models.youtube_batch_models import BatchAnalysisRequest, CachedAnalysesRequest
from app.utility.task_enqueue import enqueue_batch_analysis_task
from app.convex_toolkit.api.youtube_convex import update_youtube_batch_analysis_status

router = APIRouter(
    prefix="/youtube",
    tags=["Youtube"],
    responses={404: {"description": "Not found"}},
)

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)

@router.get("/cached-analyses", response_model=Dict[str, Any])
async def get_cached_video_analyses(
    user_id: str = Query(..., description="The ID of the user requesting the cached analyses"),
    max_videos: int = Query(10, description="Maximum number of videos to return (quota limit: 10)"),
    include_raw: bool = Query(False, description="Whether to include raw analysis data")
):
    """
    Get cached video analyses for a user.
    Delegates to core logic for data retrieval and formatting.
    """
    try:
        analyses = await get_cached_analyses(user_id, max_videos)
        if not analyses:
            return JSONResponse(
                status_code=status.HTTP_404_NOT_FOUND,
                content={
                    "status": "error",
                    "error": "No cached analyses found for this user"
                }
            )
        sorted_analyses = sorted(
            analyses,
            key=lambda x: x.get('snippet', {}).get('published_at', ''),
            reverse=True
        )
        limited_analyses = sorted_analyses[:max_videos]
        formatted_analyses = []
        for analysis in limited_analyses:
            formatted = {
                "videoId": analysis.get("id"),
                "title": analysis.get("snippet", {}).get("title", "Untitled Video"),
                "publishedAt": analysis.get("snippet", {}).get("published_at", ""),
                "statistics": analysis.get("statistics", {}),
            }
            if include_raw:
                formatted["raw_analysis"] = analysis.get("analysis", {})
            else:
                ai_analysis = analysis.get("analysis", {})
                formatted["analysis"] = {
                    "mainTopics": ai_analysis.get("mainTopics", []),
                    "contentType": ai_analysis.get("contentType", ""),
                    "engagementTriggers": ai_analysis.get("engagementTriggers", []),
                    "performanceScore": ai_analysis.get("performanceScore", 0),
                    "performanceScoreExplanation": ai_analysis.get("performanceScoreExplanation", ""),
                    "audienceReaction": ai_analysis.get("audienceReaction", {}),
                    "competitiveEdge": ai_analysis.get("competitiveEdge", {}),
                    "narrativeAnalysis": ai_analysis.get("narrativeAnalysis", {}),
                    "optimizationRecommendations": ai_analysis.get("optimizationRecommendations", {}),
                    "suggestionsForNextVideos": ai_analysis.get("suggestionsForNextVideos", {})
                }
            formatted_analyses.append(formatted)
        if not formatted_analyses:
            return JSONResponse(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                content={
                    "status": "error",
                    "error": "Failed to format any analyses"
                }
            )
        return {
            "status": "success",
            "data": formatted_analyses,
            "total": len(sorted_analyses),
            "returned": len(formatted_analyses)
        }
    except Exception as e:
        logger.error(f"Error fetching cached analyses: {str(e)}")
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={"status": "error", "error": str(e)}
        )

@router.post("/batch-analyze", response_model=Dict[str, Any])
async def batch_analyze_youtube_videos(
    request: BatchAnalysisRequest,
    request_obj: Request
):
    """
    Enqueue YouTube batch analysis as a background task.
    Delegates task enqueueing and status update to utility/core logic.
    """
    try:
        logger.info(f"Enqueueing YouTube batch analysis for user {request.user_id}")
        analysis_params = {
            "channel_id": request.channel_id,
            "max_videos": request.max_videos,
            "include_captions": request.include_captions,
            "include_comments": request.include_comments,
            "force_refresh": request.force_refresh
        }
        enqueue_result = enqueue_batch_analysis_task(
            user_id=request.user_id,
            platform="youtube",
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
        try:
            await update_youtube_batch_analysis_status(
                user_id=request.user_id,
                channel_id=request.channel_id,
                task_id=task_id,
                status="processing",
                started_at=datetime.utcnow().isoformat()
            )
        except Exception as e:
            logger.warning(f"Failed to update batch analysis status: {str(e)}")
        logger.info(f"Successfully enqueued YouTube batch analysis with task_id: {task_id}")
        return {
            "status": "enqueued",
            "task_id": task_id,
            "message": "Batch analysis has been enqueued and will run in the background",
            "enqueued_at": enqueue_result["enqueued_at"]
        }
    except Exception as e:
        logger.error(f"Error enqueueing batch analysis: {str(e)}")
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={"status": "error", "error": str(e)}
        )

@router.post("/batch-analyze-local", response_model=Dict[str, Any])
async def batch_analyze_youtube_videos_local(
    request: BatchAnalysisRequest,
    request_obj: Request
):
    """
    Local synchronous YouTube batch analysis for testing.
    Delegates to core logic for direct analysis and storage.
    """
    try:
        logger.info(f"Running synchronous YouTube batch analysis for user {request.user_id}")
        task_id = f"youtube-local-{request.user_id}-{int(datetime.utcnow().timestamp())}"
        result = await run_youtube_batch_analysis(request)
        if result.get("status") == "success":
            try:
                from app.convex_toolkit.api.youtube_convex import store_youtube_batch_analysis
                await store_youtube_batch_analysis(
                    user_id=request.user_id,
                    channel_id=request.channel_id,
                    insights=result.get("data")
                )
            except Exception as store_error:
                logger.warning(f"Failed to store in Convex: {str(store_error)}")
            return {
                "status": "success",
                "task_id": task_id,
                "data": result.get("data"),
                "message": "Analysis completed synchronously (local test mode)"
            }
        else:
            error_msg = result.get("error", "Unknown error occurred")
            return {
                "status": "error",
                "task_id": task_id,
                "error": error_msg,
                "message": "Analysis failed (local test mode)"
            }
    except Exception as e:
        logger.error(f"Exception in local YouTube batch analysis: {str(e)}")
        return JSONResponse(
            status_code=500,
            content={
                "status": "error",
                "error": str(e),
                "message": "Analysis failed with exception (local test mode)"
            }
        ) 