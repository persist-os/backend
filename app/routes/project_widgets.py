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
from app.agents.project_widgets.runner import generate_single_widget_family
from app.models.project_widgets import ProjectWidgetsResponse

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/project-widgets", tags=["project-widgets"])


class GenerateWidgetsRequest(BaseModel):
    """Request model for generating a single widget family."""
    project_id: str = Field(..., description="ID of the project")
    widget_description: str = Field(..., description="Natural language description of the desired widget family")
    user_id: Optional[str] = Field(None, description="User ID (extracted from auth if not provided)")


@router.post("/generate", response_model=ProjectWidgetsResponse)
async def generate_widgets(
    request: GenerateWidgetsRequest,
    http_request: Request,
) -> ProjectWidgetsResponse:
    """
    Generate a single widget family based on natural language description.
    
    Manual widget generation endpoint - allows users to spawn widgets directly.
    
    This endpoint:
    1. Authenticates the user
    2. Parses the natural language description into a widget need
    3. Delegates to the single-widget runner for generation
    """
    try:
        # Authenticate the request
        auth_result = await auth_service.authenticate_request(http_request)
        user_id = auth_result.get("user_id") if isinstance(auth_result, dict) else str(auth_result)
        logger.info(f"[SPAWN_WIDGET] Manual widget generation for project {request.project_id} by user {user_id}")
        logger.info(f"[SPAWN_WIDGET] Description: {request.widget_description[:100]}...")

        # Get fingerprint ID from project (1:1 relationship)
        try:
            from app.convex_toolkit.api.project_fingerprint import get_fingerprint_by_project
            fingerprint = await get_fingerprint_by_project(request.project_id, user_id)
            fingerprint_id = fingerprint.get("_id") if fingerprint else None
            logger.info(f"[SPAWN_WIDGET] Retrieved fingerprint ID: {fingerprint_id}")
        except Exception as e:
            logger.warning(f"[SPAWN_WIDGET] No fingerprint found, proceeding anyway: {e}")
            fingerprint_id = None

        # Parse description into a widget need
        # For now, use a simple approach - let the agent figure out capabilities
        widget_need = {
            "mission": request.widget_description,
            "capabilities": [],  # Agent will determine these
            "priority": 5
        }

        # Delegate to single-widget runner
        result = await generate_single_widget_family(
            widget_need=widget_need,
            project_id=request.project_id,
            fingerprint_id=fingerprint_id or "",
            user_id=user_id
        )

        logger.info(f"Widget generation completed with success={result.success}")
        return result

    except Exception as e:
        logger.error(f"Unexpected error in widget generation: {str(e)}")
        return ProjectWidgetsResponse(
            success=False,
            error=f"Internal error: {str(e)}"
        )