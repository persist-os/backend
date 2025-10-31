"""
Execution Plan Convex API

Minimal toolkit functions for execution plan storage/retrieval.
Follows existing convex_toolkit patterns.
"""

import logging
from typing import Optional
from app.convex_toolkit.api.base import call_convex_api
from app.convex_toolkit.convex_response_handler import (
    unwrap_convex_response,
    StandardConvexResponse
)
from app.models.project_execution_models import ExecutionPlan

logger = logging.getLogger(__name__)


async def save_execution_plan(plan: ExecutionPlan) -> StandardConvexResponse:
    """
    Save execution plan to Convex.
    
    Args:
        plan: ExecutionPlan instance
        
    Returns:
        StandardConvexResponse with plan ID
    """
    try:
        # Serialize plan
        plan_data = plan.model_dump(by_alias=True, exclude_none=True)
        
        response = await call_convex_api(
            path="api/executionPlans/save",
            method="POST",
            args=plan_data
        )
        
        return unwrap_convex_response(response, context="save_execution_plan")
        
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

