"""
Widget Scheduling Routes - User control over widget execution schedules.

Allows users to schedule widgets for recurring execution with full visibility.
"""

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field
from typing import Dict, Any, Optional
import logging
from app.auth.auth_service import auth_service
from app.services.widget_scheduler import WidgetScheduler
from app.convex_toolkit.api.base import call_convex_api

router = APIRouter(prefix="/widgets", tags=["widget_scheduling"])
logger = logging.getLogger(__name__)

# Admin-only frequencies for testing purposes
ADMIN_ONLY_FREQUENCIES = ["5min", "15min"]
STANDARD_FREQUENCIES = ["hourly", "daily", "weekly", "monthly"]


class ScheduleWidgetRequest(BaseModel):
    """Request to schedule a widget for recurring execution."""
    frequency: str = Field(..., description="Execution frequency: hourly, daily, weekly, or monthly")
    execution_prompt: Optional[str] = Field(None, description="Optional custom prompt for this execution")


@router.post("/{widget_id}/schedule")
async def schedule_widget(
    widget_id: str,
    request: ScheduleWidgetRequest,
    http_request: Request
):
    """
    Schedule a widget for recurring execution.
    
    Args:
        widget_id: ID of the widget to schedule
        request: Schedule configuration (frequency)
        http_request: FastAPI request object for auth
    
    Returns:
        Schedule status with next run time
    """
    # Auth via http_request (LAW II)
    auth_result = await auth_service.authenticate_request(http_request)
    user_id = auth_result.get("user_id") if isinstance(auth_result, dict) else str(auth_result)
    
    if not user_id:
        raise HTTPException(status_code=401, detail="Authentication required")
    
    # Check if user is admin (required for admin-only frequencies)
    is_admin = False
    if request.frequency in ADMIN_ONLY_FREQUENCIES:
        try:
            # Query Convex to get user role
            role_response = await call_convex_api(
                path="api/auth/getUserRole",
                method="GET",
                args={"userId": user_id}
            )
            if role_response.get("success") and role_response.get("data"):
                user_role = role_response["data"].get("role", "user")
                is_admin = user_role in ["admin", "super_admin"]
        except Exception as e:
            logger.warning(f"[WIDGET_SCHEDULING] Failed to check admin status: {e}")
            # Fail securely - assume not admin if check fails
            is_admin = False
        
        # CRITICAL: Block non-admin users from using admin frequencies
        if not is_admin:
            raise HTTPException(
                status_code=403,
                detail=f"Frequency '{request.frequency}' requires admin privileges. Admin-only frequencies: {', '.join(ADMIN_ONLY_FREQUENCIES)}"
            )
    
    # Validate frequency
    all_frequencies = STANDARD_FREQUENCIES + ADMIN_ONLY_FREQUENCIES
    if request.frequency not in all_frequencies:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid frequency: {request.frequency}. Must be one of: {', '.join(STANDARD_FREQUENCIES)}"
        )
    
    try:
        scheduler = WidgetScheduler()
        
        # Get widget to verify ownership and get project_id
        from app.convex_toolkit.api.project_widgets_convex import get_widget
        widget_response = await get_widget(widget_id, user_id)
        
        if not widget_response.success or not widget_response.data:
            raise HTTPException(status_code=404, detail=widget_response.error or "Widget not found")
        
        widget = widget_response.data
        
        # Verify ownership
        if widget.get("userId") != user_id:
            raise HTTPException(status_code=403, detail="You can only schedule your own widgets")
        
        project_id = widget.get("projectId")
        if not project_id:
            raise HTTPException(status_code=400, detail="Widget has no project_id")
        
        # Schedule the widget
        result = await scheduler.schedule_widget_execution(
            widget_id=widget_id,
            user_id=user_id,
            project_id=project_id,
            frequency=request.frequency,
            force=False,
            execution_prompt=request.execution_prompt
        )
        
        if not result.get("success"):
            error_detail = result.get("error", "Failed to schedule widget")
            logger.warning(f"[WIDGET_SCHEDULING] Scheduling failed: {error_detail}")
            # Use 400 for client errors (missing conversationId), 500 for server errors
            status_code = 400 if "conversationId" in error_detail.lower() or "not found" in error_detail.lower() else 500
            raise HTTPException(
                status_code=status_code,
                detail=error_detail
            )
        
        return {
            "success": True,
            "widget_id": widget_id,
            "frequency": request.frequency,
            "next_run": result.get("next_run"),
            "job_id": result.get("job_id")
        }
        
    except HTTPException:
        raise
    except Exception as e:
        import logging
        import traceback
        logger = logging.getLogger(__name__)
        error_trace = traceback.format_exc()
        logger.error(
            f"[WIDGET_SCHEDULING] Failed to schedule widget {widget_id}: {str(e)}\n{error_trace}",
            exc_info=True
        )
        raise HTTPException(status_code=500, detail=f"Failed to schedule widget: {str(e)}")


@router.delete("/{widget_id}/schedule")
async def unschedule_widget(
    widget_id: str,
    http_request: Request
):
    """
    Unschedule a widget's recurring execution.
    
    Args:
        widget_id: ID of the widget to unschedule
        http_request: FastAPI request object for auth
    
    Returns:
        Success status
    """
    # Auth via http_request (LAW II)
    auth_result = await auth_service.authenticate_request(http_request)
    user_id = auth_result.get("user_id") if isinstance(auth_result, dict) else str(auth_result)
    
    if not user_id:
        raise HTTPException(status_code=401, detail="Authentication required")
    
    try:
        scheduler = WidgetScheduler()
        
        # Get widget to verify ownership
        from app.convex_toolkit.api.project_widgets_convex import get_widget
        widget_response = await get_widget(widget_id, user_id)
        
        if not widget_response.success or not widget_response.data:
            raise HTTPException(status_code=404, detail=widget_response.error or "Widget not found")
        
        widget = widget_response.data
        
        # Verify ownership
        if widget.get("userId") != user_id:
            raise HTTPException(status_code=403, detail="You can only unschedule your own widgets")
        
        # Unschedule the widget
        result = await scheduler.unschedule_widget(widget_id)
        
        if not result.get("success"):
            raise HTTPException(
                status_code=500,
                detail=result.get("error", "Failed to unschedule widget")
            )
        
        return {
            "success": True,
            "widget_id": widget_id,
            "message": "Widget schedule removed"
        }
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to unschedule widget: {str(e)}")


@router.get("/{widget_id}/suggested-schedule")
async def get_suggested_schedule(
    widget_id: str,
    http_request: Request
):
    """
    Get suggested schedule frequency for a widget.
    
    Args:
        widget_id: ID of the widget
        http_request: FastAPI request object for auth
    
    Returns:
        Suggested frequency or null
    """
    # Auth via http_request (LAW II)
    auth_result = await auth_service.authenticate_request(http_request)
    user_id = auth_result.get("user_id") if isinstance(auth_result, dict) else str(auth_result)
    
    if not user_id:
        raise HTTPException(status_code=401, detail="Authentication required")
    
    try:
        scheduler = WidgetScheduler()
        suggested = await scheduler.get_suggested_schedule(widget_id)
        
        return {
            "suggested_frequency": suggested
        }
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get suggested schedule: {str(e)}")

