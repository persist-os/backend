"""
Background task endpoints for YouTube Batch Analysis.
"""
from fastapi import APIRouter, status
from fastapi.responses import JSONResponse
from datetime import datetime
import logging
from app.agents.youtube.youtube_batch_core import run_youtube_batch_analysis
from app.convex_toolkit.api.youtube_convex import update_youtube_batch_analysis_status
from app.models.youtube_batch_models import BatchAnalysisTaskPayload, BatchAnalysisRequest

background_router = APIRouter(
    tags=["Youtube"],
    responses={404: {"description": "Not found"}},
)

logger = logging.getLogger(__name__)

@background_router.post("/youtube/batch-analyze-task")
async def youtube_batch_analyze_task(payload: BatchAnalysisTaskPayload):
    """
    Background task handler for YouTube batch analysis.
    This endpoint runs the actual batch analysis in the background and updates
    the status throughout the process.
    """
    user_id = payload.user_id
    task_id = payload.task_id
    analysis_params = payload.analysis_params
    logger.info(f"Starting YouTube batch analysis task {task_id} for user {user_id}")
    try:
        await update_youtube_batch_analysis_status(
            user_id=user_id,
            channel_id=analysis_params.get("channel_id"),
            task_id=task_id,
            status="processing",
            started_at=datetime.utcnow().isoformat(),
            progress=0
        )
        # Convert analysis_params dict to BatchAnalysisRequest object
        batch_request = BatchAnalysisRequest(
            user_id=user_id,
            channel_id=analysis_params.get("channel_id"),
            max_videos=analysis_params.get("max_videos", 10),
            include_captions=analysis_params.get("include_captions", False),
            include_comments=analysis_params.get("include_comments", False),
            force_refresh=analysis_params.get("force_refresh", False)
        )
        result = await run_youtube_batch_analysis(batch_request)
        if result.get("status") == "success":
            await update_youtube_batch_analysis_status(
                user_id=user_id,
                channel_id=analysis_params.get("channel_id"),
                task_id=task_id,
                status="completed",
                completed_at=datetime.utcnow().isoformat(),
                progress=100,
                results=result.get("data")
            )
            logger.info(f"Successfully completed YouTube batch analysis task {task_id}")
            return {
                "status": "completed",
                "task_id": task_id,
                "results": result.get("data")
            }
        else:
            error_msg = result.get("error", "Unknown error occurred")
            await update_youtube_batch_analysis_status(
                user_id=user_id,
                channel_id=analysis_params.get("channel_id"),
                task_id=task_id,
                status="failed",
                completed_at=datetime.utcnow().isoformat(),
                error=error_msg
            )
            logger.error(f"YouTube batch analysis task {task_id} failed: {error_msg}")
            return {
                "status": "failed",
                "task_id": task_id,
                "error": error_msg
            }
    except Exception as e:
        error_msg = f"Exception in YouTube batch analysis task {task_id}: {str(e)}"
        logger.exception(error_msg)
        try:
            await update_youtube_batch_analysis_status(
                user_id=user_id,
                channel_id=analysis_params.get("channel_id"),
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