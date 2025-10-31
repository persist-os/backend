"""
Execution Plan Convex API

Minimal toolkit functions for execution plan storage/retrieval.
Follows existing convex_toolkit patterns and CONVEX_SAVE_ABSOLUTE_LAW.
"""

import logging
from typing import Optional, Dict
from app.convex_toolkit.api.base import call_convex_api
from app.convex_toolkit.convex_response_handler import (
    unwrap_convex_response,
    StandardConvexResponse
)
from app.models.project_execution_models import ExecutionPlanCreate

logger = logging.getLogger(__name__)


async def save_execution_plan(plan: ExecutionPlanCreate) -> StandardConvexResponse:
    """
    Save execution plan to Convex.
    
    Args:
        plan: ExecutionPlanCreate instance (excludes plan_id, created_at, status)
        
    Returns:
        StandardConvexResponse with Convex document ID (_id)
    """
    try:
        # Serialize creation model - already excludes auto-generated fields
        plan_data = plan.model_dump(
            by_alias=True,
            exclude_none=True
        )
        
        logger.debug(f"[save_execution_plan] Sending {len(plan_data)} fields (excludes plan_id, created_at, status)")
        
        response = await call_convex_api(
            path="api/executionPlans/save",
            method="POST",
            args=plan_data
        )
        
        # Returns Convex document ID (_id)
        result = unwrap_convex_response(response, context="save_execution_plan")
        
        if result.success:
            logger.info(f"[save_execution_plan] Created plan with Convex ID: {result.data}")
        
        return result
        
    except Exception as e:
        logger.error(f"save_execution_plan failed: {e}", exc_info=True)
        return StandardConvexResponse(
            success=False,
            error=f"Failed to save plan: {str(e)}"
        )


async def get_latest_execution_plan(
    project_id: str,
    user_id: str
) -> StandardConvexResponse:
    """
    Get latest execution plan for project.
    
    Args:
        project_id: Project Convex ID
        user_id: User ID
        
    Returns:
        StandardConvexResponse with plan data
    """
    try:
        response = await call_convex_api(
            path="api/executionPlans/getLatest",
            method="POST",
            args={
                "projectId": project_id,
                "userId": user_id
            }
        )
        
        return unwrap_convex_response(response, context="get_latest_execution_plan")
        
    except Exception as e:
        logger.error(f"get_latest_execution_plan failed: {e}", exc_info=True)
        return StandardConvexResponse(
            success=False,
            error=f"Failed to get plan: {str(e)}"
        )


async def update_plan_status(
    plan_id: str,
    status: str,
    result: Optional[Dict] = None
) -> StandardConvexResponse:
    """
    Update execution plan status.
    
    Args:
        plan_id: Plan ID
        status: New status ("pending", "executing", "completed", "failed")
        result: Optional execution result data
        
    Returns:
        StandardConvexResponse with success status
    """
    try:
        response = await call_convex_api(
            path="api/executionPlans/updateStatus",
            method="POST",
            args={
                "planId": plan_id,
                "status": status,
                "result": result
            }
        )
        
        return unwrap_convex_response(response, context="update_plan_status")
        
    except Exception as e:
        logger.error(f"update_plan_status failed: {e}", exc_info=True)
        return StandardConvexResponse(
            success=False,
            error=f"Failed to update status: {str(e)}"
        )
