"""
Background Tasks API Routes

Provides endpoints for triggering background tasks like crystal formation cycles.
These can be called by external schedulers (Google Cloud Scheduler, cron jobs, etc.)
"""

import logging
from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel
from typing import Dict, Any, Optional

from app.agents.persona_crystallization.crystal_formation.background_formation_service import (
    run_background_formation_cycle,
    run_formation_maintenance,
    check_active_user_formations
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/background-tasks", tags=["background-tasks"])


class BackgroundTaskResponse(BaseModel):
    """Response model for background task execution."""
    success: bool
    task_type: str
    users_processed: int
    formations_triggered: int
    duration_seconds: float
    message: str
    error: Optional[str] = None


@router.post("/crystal-formation-cycle", response_model=BackgroundTaskResponse)
async def trigger_crystal_formation_cycle() -> BackgroundTaskResponse:
    """
    Trigger a background crystal formation cycle for all eligible users.
    
    This endpoint is designed to be called by external schedulers every 5 hours.
    It will check all users who might be eligible for crystal formation and
    trigger the process automatically.
    """
    try:
        logger.info("[BACKGROUND TASKS] Crystal formation cycle triggered via API")
        
        result = await run_background_formation_cycle()
        
        if result.get("success", False):
            users_processed = result.get("users_processed", 0)
            formations_triggered = result.get("formations_triggered", 0)
            duration = result.get("duration_seconds", 0)
            
            message = f"Background cycle completed: {formations_triggered}/{users_processed} formations triggered"
            logger.info(f"[BACKGROUND TASKS] {message} in {duration:.2f}s")
            
            return BackgroundTaskResponse(
                success=True,
                task_type="crystal_formation_cycle",
                users_processed=users_processed,
                formations_triggered=formations_triggered,
                duration_seconds=duration,
                message=message
            )
        else:
            error_msg = result.get("error", "Unknown error occurred")
            logger.error(f"[BACKGROUND TASKS] Crystal formation cycle failed: {error_msg}")
            
            return BackgroundTaskResponse(
                success=False,
                task_type="crystal_formation_cycle",
                users_processed=0,
                formations_triggered=0,
                duration_seconds=0,
                message="Background cycle failed",
                error=error_msg
            )
            
    except Exception as e:
        logger.error(f"[BACKGROUND TASKS] Error in crystal formation cycle: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to run crystal formation cycle: {str(e)}"
        )


@router.post("/formation-maintenance", response_model=BackgroundTaskResponse)
async def trigger_formation_maintenance() -> BackgroundTaskResponse:
    """
    Trigger formation maintenance tasks.
    
    This handles cleanup, optimization, and other maintenance operations
    for the crystal formation system.
    """
    try:
        logger.info("[BACKGROUND TASKS] Formation maintenance triggered via API")
        
        result = await run_formation_maintenance()
        
        if result.get("success", False):
            duration = result.get("duration_seconds", 0)
            
            message = "Formation maintenance completed successfully"
            logger.info(f"[BACKGROUND TASKS] {message} in {duration:.2f}s")
            
            return BackgroundTaskResponse(
                success=True,
                task_type="formation_maintenance",
                users_processed=0,  # Maintenance doesn't process users
                formations_triggered=0,  # Maintenance doesn't trigger formations
                duration_seconds=duration,
                message=message
            )
        else:
            error_msg = result.get("error", "Unknown error occurred")
            logger.error(f"[BACKGROUND TASKS] Formation maintenance failed: {error_msg}")
            
            return BackgroundTaskResponse(
                success=False,
                task_type="formation_maintenance",
                users_processed=0,
                formations_triggered=0,
                duration_seconds=0,
                message="Formation maintenance failed",
                error=error_msg
            )
            
    except Exception as e:
        logger.error(f"[BACKGROUND TASKS] Error in formation maintenance: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to run formation maintenance: {str(e)}"
        )


@router.post("/active-user-formations", response_model=BackgroundTaskResponse)
async def trigger_active_user_formations(hours_lookback: int = 24) -> BackgroundTaskResponse:
    """
    Trigger crystal formation checks for recently active users.
    
    This is a more targeted approach that only checks users who have been
    active within the specified time window.
    """
    try:
        logger.info(f"[BACKGROUND TASKS] Active user formations triggered (lookback: {hours_lookback}h)")
        
        result = await check_active_user_formations(hours_lookback)
        
        if result.get("success", False):
            users_processed = result.get("users_processed", 0)
            formations_triggered = result.get("formations_triggered", 0)
            
            message = f"Active user check completed: {formations_triggered}/{users_processed} formations triggered"
            logger.info(f"[BACKGROUND TASKS] {message}")
            
            return BackgroundTaskResponse(
                success=True,
                task_type="active_user_formations",
                users_processed=users_processed,
                formations_triggered=formations_triggered,
                duration_seconds=0,  # Duration not tracked for this task
                message=message
            )
        else:
            error_msg = result.get("error", "Unknown error occurred")
            logger.error(f"[BACKGROUND TASKS] Active user formations failed: {error_msg}")
            
            return BackgroundTaskResponse(
                success=False,
                task_type="active_user_formations",
                users_processed=0,
                formations_triggered=0,
                duration_seconds=0,
                message="Active user formations failed",
                error=error_msg
            )
            
    except Exception as e:
        logger.error(f"[BACKGROUND TASKS] Error in active user formations: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to run active user formations: {str(e)}"
        )


@router.get("/status")
async def get_background_tasks_status() -> Dict[str, Any]:
    """
    Get the status of background task system.
    
    Returns information about the background formation service configuration
    and recent execution statistics.
    """
    try:
        from app.agents.persona_crystallization.crystal_formation.background_formation_service import background_formation_service
        
        return {
            "success": True,
            "service_config": {
                "max_users_per_batch": background_formation_service.max_users_per_batch,
                "processing_delay_seconds": background_formation_service.processing_delay_seconds,
                "check_interval_hours": background_formation_service.check_interval_hours,
            },
            "endpoints": {
                "crystal_formation_cycle": "/api/v1/background-tasks/crystal-formation-cycle",
                "formation_maintenance": "/api/v1/background-tasks/formation-maintenance",
                "active_user_formations": "/api/v1/background-tasks/active-user-formations",
            },
            "scheduling_info": {
                "recommended_interval": "Every 5 hours",
                "manual_cooldown": "6 hours", 
                "note": "Scheduled tasks run every 5 hours to avoid overlap with 6-hour manual cooldown"
            }
        }
        
    except Exception as e:
        logger.error(f"[BACKGROUND TASKS] Error getting status: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get background tasks status: {str(e)}"
        )
