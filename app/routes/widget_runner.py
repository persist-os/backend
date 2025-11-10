"""
Widget Runner API Routes
Handles widget execution and output generation
"""

from fastapi import APIRouter, Request, HTTPException
from pydantic import BaseModel, Field
from typing import List, Dict, Any
import logging

from app.agents.widget_agents.services.widget_api_service import widget_api_service
from app.auth.auth_service import auth_service

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/widgets", tags=["Widgets"])


class WidgetRunRequest(BaseModel):
    """Widget execution request."""
    widget_id: str = Field(..., min_length=1, description="Widget ID")
    project_id: str = Field(..., min_length=1, description="Project ID")
    execution_prompt: str | None = Field(None, description="Optional custom user prompt for widget execution")


class WidgetRunResponse(BaseModel):
    """Widget execution response with artifacts."""
    success: bool
    output_id: str
    artifacts: List[Dict[str, Any]]
    artifact_ids: List[str]
    artifact_count: int
    user_id: str


class WidgetStatusResponse(BaseModel):
    """Widget status response."""
    success: bool
    widget_id: str
    latest_output: Dict[str, Any] | None
    user_id: str


class WidgetRateRequest(BaseModel):
    """Widget output rating request."""
    output_id: str = Field(..., min_length=1, description="Widget output ID")
    rating: int = Field(..., ge=0, le=1, description="Rating: 0 = thumbs down, 1 = thumbs up")
    feedback_text: str | None = Field(None, description="Optional feedback text")


class WidgetRateResponse(BaseModel):
    """Widget rating response."""
    success: bool
    message: str


@router.post("/run", response_model=WidgetRunResponse)
async def run_widget(request: WidgetRunRequest, http_request: Request):
    """
    Execute widget and generate artifacts.
    
    Flow:
    1. Authenticate user
    2. Fetch widget configuration
    3. Execute widget agent
    4. Generate artifacts based on widget output_artifacts specification
    5. Store artifacts in Convex
    6. Return artifact data
    
    Returns:
        Widget execution result with output_id, artifacts, and artifact_ids
    """
    # Auth via http_request (LAW II)
    auth_result = await auth_service.authenticate_request(http_request)
    user_id = auth_result.get("user_id") if isinstance(auth_result, dict) else str(auth_result)
    
    if not user_id:
        raise HTTPException(status_code=401, detail="Authentication required")
    
    logger.info(f"Widget run request: widget={request.widget_id}, user={user_id}")
    
    result = await widget_api_service.run_widget(
        {**request.dict(), "user_id": user_id},  # Inject user_id from auth
        http_request
    )
    
    return result


@router.get("/status/{widget_id}", response_model=WidgetStatusResponse)
async def get_widget_status(
    widget_id: str,
    user_id: str,
    http_request: Request
):
    """
    Get widget execution status and latest output.
    
    Args:
        widget_id: Widget ID
        user_id: User ID (query parameter)
    
    Returns:
        Widget status with latest output information
    """
    logger.info(f"Widget status request: widget={widget_id}, user={user_id}")
    
    result = await widget_api_service.get_widget_status(
        user_id=user_id,
        widget_id=widget_id,
        http_request=http_request
    )
    
    return result


@router.post("/rate", response_model=WidgetRateResponse)
async def rate_widget_output(request: WidgetRateRequest, http_request: Request):
    """
    Rate a widget output with thumbs up/down and optional feedback.
    
    Flow:
    1. Authenticate user
    2. Verify output ownership
    3. Update rating in Convex
    4. Return success
    
    Args:
        request: Rating request with output_id, rating, and optional feedback_text
    
    Returns:
        Success response with message
    """
    # Auth via http_request (LAW II)
    auth_result = await auth_service.authenticate_request(http_request)
    user_id = auth_result.get("user_id") if isinstance(auth_result, dict) else str(auth_result)
    
    if not user_id:
        raise HTTPException(status_code=401, detail="Authentication required")
    
    logger.info(
        f"Widget rating request: output={request.output_id}, "
        f"user={user_id}, rating={request.rating}, "
        f"has_feedback={bool(request.feedback_text)}"
    )
    
    from app.convex_toolkit.api.widget_outputs_convex import rate_widget_output as rate_output
    
    result = await rate_output(
        user_id=user_id,
        output_id=request.output_id,
        rating=request.rating,
        feedback_text=request.feedback_text
    )
    
    if not result.success:
        logger.error(f"Widget rating failed: {result.error}")
        return WidgetRateResponse(
            success=False,
            message=f"Rating failed: {result.error}"
        )
    
    logger.info(f"Widget rating successful: output={request.output_id}")
    return WidgetRateResponse(
        success=True,
        message="Rating saved successfully"
    )

