"""
Cognitive Field Formation API Routes

Handles manual cognitive field formation requests from the frontend.
Replaces crystal formation with dynamic cognitive field processing.
"""

import logging
from typing import Dict, Any, Optional
from fastapi import APIRouter, HTTPException, Request, status
from pydantic import BaseModel, Field

from app.auth.auth_service import auth_service
from app.background_jobs.job_trigger import trigger_background_job
from app.background_jobs.types.job_types import JobType, JobPriority

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/cognitive-field-formation", tags=["cognitive-field-formation"])


class ManualFormationRequest(BaseModel):
    """Request model for manual cognitive field formation."""
    force: Optional[bool] = Field(False, description="Force formation even if not eligible")


class ManualFormationResponse(BaseModel):
    """Response model for manual cognitive field formation."""
    success: bool = Field(..., description="Whether the operation was successful")
    triggered: bool = Field(..., description="Whether formation was actually triggered")
    message: str = Field(..., description="Human-readable message about the result")
    data: Optional[Dict[str, Any]] = Field(None, description="Additional formation data")
    error: Optional[str] = Field(None, description="Error message if operation failed")


@router.post("/manual", response_model=ManualFormationResponse)
async def trigger_manual_formation(
    request: ManualFormationRequest,
    http_request: Request,
) -> ManualFormationResponse:
    """
    Trigger manual cognitive field formation for the authenticated user.
    
    This endpoint enqueues a cognitive field formation job to the async queue.
    The formation will be processed by a background worker.
    """
    try:
        # Authenticate the request
        auth_result = await auth_service.authenticate_request(http_request)
        user_id = auth_result.get("user_id") if isinstance(auth_result, dict) else str(auth_result)
        logger.info(f"Manual cognitive field formation requested by user {user_id}")

        # Trigger cognitive field formation job directly
        job_id = await trigger_background_job(
            job_type=JobType.COGNITIVE_FIELD_FORMATION,
            user_id=user_id,
            payload={
                "trigger_source": "manual",
                "content": "",  # Manual formation processes existing shards
                "source_type": "manual",
                "force_formation": request.force,
                "max_fields": 10
            },
            priority=JobPriority.LOW  # DEPRIORITIZED: Cognitive field updates are background work
        )
        
        if not job_id:
            return ManualFormationResponse(
                success=False,
                triggered=False,
                message="Failed to enqueue formation job (Redis unavailable)",
                error="Job queue unavailable"
            )
        
        logger.info(f"Manual formation job enqueued for user {user_id}: {job_id}")
        return ManualFormationResponse(
            success=True,
            triggered=True,
            message=f"Cognitive field formation job enqueued successfully! Check /api/v1/background-jobs/stats for status.",
            data={"job_id": job_id}
        )

    except HTTPException:
        # Re-raise HTTP exceptions (like authentication failures)
        raise
    except Exception as e:
        logger.error(f"Error in manual cognitive field formation for user request: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to process manual cognitive field formation: {str(e)}"
        )


@router.get("/status", response_model=Dict[str, Any])
async def get_formation_status(
    http_request: Request,
) -> Dict[str, Any]:
    """
    Get the current cognitive field formation status for the authenticated user.
    
    This endpoint provides information about shard count and formation readiness.
    """
    try:
        # Authenticate the request
        auth_result = await auth_service.authenticate_request(http_request)
        user_id = auth_result.get("user_id") if isinstance(auth_result, dict) else str(auth_result)
        logger.info(f"Formation status requested by user {user_id}")

        # Get shard count for formation readiness using Convex API
        from app.convex_toolkit.api.shard_convex import get_shards
        
        try:
            shards_response = await get_shards({"userId": user_id, "limit": 1000})
            if shards_response.success:
                shard_count = len(shards_response.data) if shards_response.data else 0
            else:
                logger.warning(f"Could not get shards for user {user_id}: {shards_response.error}")
                shard_count = 0
        except Exception as e:
            logger.warning(f"Could not get shard count for user {user_id}: {e}")
            shard_count = 0
        
        # Simple eligibility check (can be enhanced later)
        min_shards_required = 2  # Cognitive field system needs at least 2 shards
        is_eligible = shard_count >= min_shards_required
        
        return {
            "success": True,
            "user_id": user_id,
            "eligible": is_eligible,
            "shard_count": shard_count,
            "minimum_shards": min_shards_required,
            "formation_version": "cognitive_field",
            "system_type": "cognitive_field_formation",
            "message": f"Cognitive field formation system ready. {shard_count} unprocessed shards available."
        }

    except HTTPException:
        # Re-raise HTTP exceptions (like authentication failures)
        raise
    except Exception as e:
        logger.error(f"Error getting formation status for user request: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get formation status: {str(e)}"
        )
