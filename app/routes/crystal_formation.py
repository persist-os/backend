"""
Crystal Formation API Routes

Handles manual crystal formation requests from the frontend.
"""

import logging
from typing import Dict, Any, Optional
from fastapi import APIRouter, HTTPException, Request, status
from pydantic import BaseModel, Field

from app.auth.auth_service import auth_service
from app.agents.persona_crystallization.crystal_formation.formation_orchestrator import CrystalFormationOrchestrator

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/crystal-formation", tags=["crystal-formation"])

# Initialize the crystal formation orchestrator
crystal_orchestrator = CrystalFormationOrchestrator()


class ManualFormationRequest(BaseModel):
    """Request model for manual crystal formation."""
    force: Optional[bool] = Field(False, description="Force formation even if not eligible")


class ManualFormationResponse(BaseModel):
    """Response model for manual crystal formation."""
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
    Trigger manual crystal formation for the authenticated user.
    
    This endpoint enqueues a crystal formation job to the async queue.
    The formation will be processed by a background worker.
    """
    try:
        # Authenticate the request
        auth_result = await auth_service.authenticate_request(http_request)
        user_id = auth_result.get("user_id") if isinstance(auth_result, dict) else str(auth_result)
        logger.info(f"Manual crystal formation requested by user {user_id}")

        # Use unified formation trigger (MAB-driven, activity-based)
        from app.agents.persona_crystallization.crystal_formation.formation_eligibility_hook import (
            trigger_formation_if_eligible
        )
        
        job_id = await trigger_formation_if_eligible(
            user_id=user_id,
            trigger_source="manual"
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
            message=f"Formation job enqueued successfully! Check /api/v1/background-jobs/stats for status.",
            data={"job_id": job_id}
        )

    except HTTPException:
        # Re-raise HTTP exceptions (like authentication failures)
        raise
    except Exception as e:
        logger.error(f"Error in manual crystal formation for user request: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to process manual crystal formation: {str(e)}"
        )


@router.get("/status", response_model=Dict[str, Any])
async def get_formation_status(
    http_request: Request,
) -> Dict[str, Any]:
    """
    Get the current crystal formation status for the authenticated user.
    
    This endpoint provides information about eligibility, shard count,
    time since last formation, and other relevant status information.
    """
    try:
        # Authenticate the request
        auth_result = await auth_service.authenticate_request(http_request)
        user_id = auth_result.get("user_id") if isinstance(auth_result, dict) else str(auth_result)
        logger.info(f"Formation status requested by user {user_id}")

        # Import the eligibility check function
        from app.agents.persona_crystallization.crystal_formation.eligibility import check_formation_eligibility
        
        # Check eligibility without triggering formation
        eligibility_response = await check_formation_eligibility(
            user_id=user_id,
            min_shards=crystal_orchestrator.default_min_shards,
            min_days_since_last_run=crystal_orchestrator.default_cooldown_days
        )
        
        if not eligibility_response.success:
            logger.error(f"Failed to check formation status for user {user_id}: {eligibility_response.error}")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Failed to check formation status: {eligibility_response.error}"
            )
        
        eligibility_data = eligibility_response.data
        is_eligible = eligibility_data.get("eligible", False)
        
        return {
            "success": True,
            "user_id": user_id,
            "eligible": is_eligible,
            "shard_count": eligibility_data.get("shardCount", 0),
            "minimum_shards": eligibility_data.get("minimumShards", crystal_orchestrator.default_min_shards),
            "days_since_last_run": eligibility_data.get("daysSinceLastRun", 0),
            "minimum_days_since_last_run": eligibility_data.get("minimumDaysSinceLastRun", crystal_orchestrator.default_cooldown_days),
            "last_formation_date": eligibility_data.get("lastFormationDate"),
            "circuit_breaker_state": crystal_orchestrator.formation_circuit_breaker.state.value,
            "formation_version": crystal_orchestrator.formation_version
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
