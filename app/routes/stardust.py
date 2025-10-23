"""
Stardust Ghost State API Routes

Handles user approval/dismissal of stardust in ghost state.
Ghost stardust is ready for promotion but needs user review.
"""

import logging
from typing import Dict, Any, Optional, List
from fastapi import APIRouter, HTTPException, Request, status
from pydantic import BaseModel, Field

from app.auth.auth_service import auth_service
from app.agents.stardust_system.stardust_lifecycle_manager import stardust_lifecycle_manager

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/stardust", tags=["stardust"])


class GhostStardustResponse(BaseModel):
    """Response model for ghost stardust list."""
    success: bool = Field(..., description="Whether the operation was successful")
    ghost_stardust: List[Dict[str, Any]] = Field(default_factory=list, description="List of ghost stardust")
    error: Optional[str] = Field(None, description="Error message if operation failed")


class ApprovalResponse(BaseModel):
    """Response model for stardust approval."""
    success: bool = Field(..., description="Whether the approval was successful")
    message: str = Field(..., description="Human-readable message")
    project_id: Optional[str] = Field(None, description="Created project ID")
    project_name: Optional[str] = Field(None, description="Created project name")
    error: Optional[str] = Field(None, description="Error message if operation failed")


@router.get("/ghost", response_model=GhostStardustResponse)
async def get_ghost_stardust(
    http_request: Request,
) -> GhostStardustResponse:
    """
    Get all stardust in ghost state for the authenticated user.
    
    Ghost stardust is mature stardust awaiting user approval before promotion.
    """
    try:
        # Authenticate the request
        auth_result = await auth_service.authenticate_request(http_request)
        user_id = auth_result.get("user_id") if isinstance(auth_result, dict) else str(auth_result)
        
        logger.info(f"👻 [GHOST API] Fetching ghost stardust for user {user_id}")
        
        # Get ghost stardust
        from app.convex_toolkit.api.stardust_convex import list_stardust
        from app.models.entity_models import LifecycleStage
        
        result = await list_stardust(user_id, include_promoted=False)
        
        if not result.get("success"):
            logger.error(f"❌ [GHOST API] Failed to fetch stardust: {result.get('error')}")
            return GhostStardustResponse(
                success=False,
                error=result.get("error"),
                ghost_stardust=[]
            )
        
        # Filter for ghost state only
        all_stardust = result.get("data", [])
        ghost_stardust = [
            s for s in all_stardust 
            if s.get("lifecycleStage") == LifecycleStage.ghost.value
        ]
        
        logger.info(f"👻 [GHOST API] Found {len(ghost_stardust)} ghost stardust")
        
        return GhostStardustResponse(
            success=True,
            ghost_stardust=ghost_stardust
        )
        
    except Exception as e:
        logger.error(f"❌ [GHOST API] Error fetching ghost stardust: {str(e)}", exc_info=True)
        return GhostStardustResponse(
            success=False,
            error=str(e),
            ghost_stardust=[]
        )


@router.post("/ghost/{stardust_id}/approve", response_model=ApprovalResponse)
async def approve_ghost_stardust(
    stardust_id: str,
    http_request: Request,
) -> ApprovalResponse:
    """
    User approves ghost stardust - promote it to project.
    
    Args:
        stardust_id: ID of the stardust to approve
    """
    try:
        # Authenticate the request
        auth_result = await auth_service.authenticate_request(http_request)
        user_id = auth_result.get("user_id") if isinstance(auth_result, dict) else str(auth_result)
        
        logger.info(f"✅ [GHOST API] User {user_id} approving stardust {stardust_id}")
        
        # Approve via lifecycle manager
        result = await stardust_lifecycle_manager.approve_ghost_stardust(user_id, stardust_id)
        
        if result.get("success"):
            return ApprovalResponse(
                success=True,
                message="Stardust promoted to project successfully",
                project_id=result.get("project_id"),
                project_name=result.get("project_name")
            )
        else:
            return ApprovalResponse(
                success=False,
                message="Failed to approve stardust",
                error=result.get("error")
            )
        
    except Exception as e:
        logger.error(f"❌ [GHOST API] Error approving stardust: {str(e)}", exc_info=True)
        return ApprovalResponse(
            success=False,
            message="Internal error approving stardust",
            error=str(e)
        )


@router.post("/ghost/{stardust_id}/dismiss", response_model=ApprovalResponse)
async def dismiss_ghost_stardust(
    stardust_id: str,
    http_request: Request,
) -> ApprovalResponse:
    """
    User dismisses ghost stardust - archive it.
    
    Args:
        stardust_id: ID of the stardust to dismiss
    """
    try:
        # Authenticate the request
        auth_result = await auth_service.authenticate_request(http_request)
        user_id = auth_result.get("user_id") if isinstance(auth_result, dict) else str(auth_result)
        
        logger.info(f"🗑️ [GHOST API] User {user_id} dismissing stardust {stardust_id}")
        
        # Dismiss via lifecycle manager
        result = await stardust_lifecycle_manager.dismiss_ghost_stardust(user_id, stardust_id)
        
        if result.get("success"):
            return ApprovalResponse(
                success=True,
                message="Stardust dismissed successfully"
            )
        else:
            return ApprovalResponse(
                success=False,
                message="Failed to dismiss stardust",
                error=result.get("error")
            )
        
    except Exception as e:
        logger.error(f"❌ [GHOST API] Error dismissing stardust: {str(e)}", exc_info=True)
        return ApprovalResponse(
            success=False,
            message="Internal error dismissing stardust",
            error=str(e)
        )

