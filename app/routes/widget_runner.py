"""
Widget Runner API Routes
Handles widget execution and output generation
"""

from fastapi import APIRouter, Request
from pydantic import BaseModel, Field
from typing import List, Dict, Any
import logging

from app.agents.widget_agents.services.widget_api_service import widget_api_service

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/widgets", tags=["Widgets"])


class WidgetRunRequest(BaseModel):
    """Widget execution request."""
    user_id: str = Field(..., min_length=1, description="User ID")
    widget_id: str = Field(..., min_length=1, description="Widget ID")
    project_id: str = Field(..., min_length=1, description="Project ID")


class WidgetRunResponse(BaseModel):
    """Widget execution response."""
    success: bool
    output_id: str
    note_id: str
    prompts: List[Dict[str, Any]]
    user_id: str


class WidgetStatusResponse(BaseModel):
    """Widget status response."""
    success: bool
    widget_id: str
    latest_output: Dict[str, Any] | None
    user_id: str


@router.post("/run", response_model=WidgetRunResponse)
async def run_widget(request: WidgetRunRequest, http_request: Request):
    """
    Execute widget and generate note + conversation prompts.
    
    Flow:
    1. Authenticate user
    2. Fetch widget configuration
    3. Execute widget agent
    4. Generate note and prompts
    5. Store in Convex
    6. Return outputs
    
    Returns:
        Widget execution result with output_id, note_id, and prompts
    """
    logger.info(f"Widget run request: widget={request.widget_id}, user={request.user_id}")
    
    result = await widget_api_service.run_widget(
        request.dict(),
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

