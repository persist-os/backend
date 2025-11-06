"""
Project Widgets API Routes

Thin wrapper for widget generation requests.
All business logic handled by the agent runner.
"""

import logging
from typing import Dict, Any, Optional
from fastapi import APIRouter, Request
from pydantic import BaseModel, Field

from app.auth.auth_service import auth_service
from app.agents.project_widgets.runner import generate_and_save_project_widgets
from app.models.project_widgets import ProjectWidgetsResponse

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/project-widgets", tags=["project-widgets"])


class GenerateWidgetsRequest(BaseModel):
    """Request model for generating project widgets."""
    project_id: str = Field(..., description="ID of the project")
    fingerprint_id: str = Field(..., description="ID of the fingerprint to use")
    fingerprint_data: Optional[Dict[str, Any]] = Field(None, description="Fingerprint data (optional)")
    user_preferences: Optional[Dict[str, Any]] = Field(None, description="User preferences for customization")


@router.post("/generate", response_model=ProjectWidgetsResponse)
async def generate_widgets(
    request: GenerateWidgetsRequest,
    http_request: Request,
) -> ProjectWidgetsResponse:
    """
    Generate and save personalized widgets for a project.
    
    DEPRECATED: Manual widget generation endpoint.
    Use orchestrator for production. Keep for testing only.
    
    This is a thin wrapper that:
    1. Authenticates the user
    2. Fetches fingerprint data if needed
    3. Delegates to the agent runner for generation and saving
    """
    logger.warning("[DEPRECATED] Manual generate endpoint used - prefer orchestrator for production")
    try:
        # Authenticate the request
        auth_result = await auth_service.authenticate_request(http_request)
        user_id = auth_result.get("user_id") if isinstance(auth_result, dict) else str(auth_result)
        logger.info(f"Processing widget generation request for project {request.project_id} by user {user_id}")

        # Get fingerprint data if not provided
        fingerprint_data = request.fingerprint_data
        if not fingerprint_data and request.fingerprint_id:
            try:
                from app.convex_toolkit.api.project_fingerprint import get_fingerprint
                fingerprint_data = await get_fingerprint(request.fingerprint_id, user_id)
                logger.info(f"Retrieved fingerprint data from Convex")
            except Exception as e:
                logger.error(f"Failed to fetch fingerprint data: {str(e)}")
                return ProjectWidgetsResponse(
                    success=False,
                    error=f"Failed to fetch fingerprint data: {str(e)}"
                )

        if not fingerprint_data:
            return ProjectWidgetsResponse(
                success=False,
                error="No fingerprint data available for widget generation"
            )

        # Delegate to agent runner for complete workflow
        result = await generate_and_save_project_widgets(
            project_fingerprint=fingerprint_data,
            project_id=request.project_id,
            fingerprint_id=request.fingerprint_id,
            user_id=user_id,
            user_preferences=request.user_preferences
        )

        logger.info(f"Widget generation completed with success={result.success}")
        return result

    except Exception as e:
        logger.error(f"Unexpected error in widget generation: {str(e)}")
        return ProjectWidgetsResponse(
            success=False,
            error=f"Internal error: {str(e)}"
        )