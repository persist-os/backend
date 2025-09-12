"""
Project Widgets API Routes

Handles widget generation requests from the frontend.
"""

import logging
from typing import Dict, Any, Optional
from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from app.auth.auth_service import auth_service
from app.agents.project_widgets.runner import generate_project_widgets
from app.convex_toolkit.api.project_widgets_convex import create_project_widgets

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/project-widgets", tags=["project-widgets"])


class GenerateWidgetsRequest(BaseModel):
    """Request model for generating project widgets."""
    project_id: str = Field(..., description="ID of the project")
    fingerprint_id: str = Field(..., description="ID of the fingerprint to use")
    fingerprint_data: Optional[Dict[str, Any]] = Field(None, description="Fingerprint data (optional)")
    user_preferences: Optional[Dict[str, Any]] = Field(None, description="User preferences for customization")


class GenerateWidgetsResponse(BaseModel):
    """Response model for widget generation."""
    success: bool = Field(..., description="Whether the operation was successful")
    widgets: Optional[Dict[str, Any]] = Field(None, description="Generated widgets data")
    widgets_id: Optional[str] = Field(None, description="ID of the created widgets record")
    error: Optional[str] = Field(None, description="Error message if unsuccessful")


async def _save_widgets_to_convex(
    widgets_data: Dict[str, Any],
    project_id: str,
    fingerprint_id: str,
    user_id: str
) -> str:
    """
    Save the generated widgets to Convex.
    """
    try:
        logger.info(f"Saving widgets to Convex for project {project_id}")

        # Prepare the widgets data for Convex
        convex_widgets = {
            "projectId": project_id,
            "fingerprintId": fingerprint_id,
            "userId": user_id,
            "categories": widgets_data.get("categories", []),
            "widgets": widgets_data.get("widgets", []),
            "layout_type": widgets_data.get("layout_type", "grid"),
            "columns": widgets_data.get("columns", 3),
            "rows": widgets_data.get("rows", 4),
            "global_theme": widgets_data.get("global_theme", "clean"),
            "color_scheme": widgets_data.get("color_scheme", "monochrome"),
            "font_style": widgets_data.get("font_style", "modern"),
            "allow_customization": widgets_data.get("allow_customization", True),
            "allow_reordering": widgets_data.get("allow_reordering", True),
            "allow_resizing": widgets_data.get("allow_resizing", True),
            "required_integrations": widgets_data.get("required_integrations", []),
            "data_refresh_strategy": widgets_data.get("data_refresh_strategy", "daily"),
            "version": widgets_data.get("version", "1.0.0"),
            "confidence": widgets_data.get("confidence", 0.8)
        }

        # Call Convex API to create the widgets
        widgets_id = await create_project_widgets(convex_widgets)
        logger.info(f"[_save_widgets_to_convex] Created widgets with ID: {widgets_id} (type: {type(widgets_id)})")

        if not widgets_id:
            raise Exception("Convex did not return a widgets ID")

        # Widgets are stored as separate rows in project_widgets table
        # No need to update project with widgetId since the relationship is through projectId in widgets
        
        logger.info(f"Widgets saved to Convex with ID: {widgets_id}")
        return widgets_id

    except Exception as e:
        logger.error(f"Failed to save widgets to Convex: {str(e)}")
        raise Exception(f"Failed to save widgets: {str(e)}")


async def _update_widgets_in_convex(
    widgets_data: Dict[str, Any],
    existing_widgets: Dict[str, Any],
    project_id: str,
    fingerprint_id: str,
    user_id: str
) -> str:
    """
    Update existing widgets in Convex.
    """
    try:
        logger.info(f"Updating widgets in Convex for project {project_id}")

        # Get the existing widgets ID
        existing_widgets_id = existing_widgets.get("_id")
        if not existing_widgets_id:
            raise Exception("Existing widgets record has no ID")

        # Prepare the update data for Convex
        updates = {
            "fingerprintId": fingerprint_id,
            "categories": widgets_data.get("categories", []),
            "widgets": widgets_data.get("widgets", []),
            "layout_type": widgets_data.get("layout_type", "grid"),
            "columns": widgets_data.get("columns", 3),
            "rows": widgets_data.get("rows", 4),
            "global_theme": widgets_data.get("global_theme", "clean"),
            "color_scheme": widgets_data.get("color_scheme", "monochrome"),
            "font_style": widgets_data.get("font_style", "modern"),
            "allow_customization": widgets_data.get("allow_customization", True),
            "allow_reordering": widgets_data.get("allow_reordering", True),
            "allow_resizing": widgets_data.get("allow_resizing", True),
            "required_integrations": widgets_data.get("required_integrations", []),
            "data_refresh_strategy": widgets_data.get("data_refresh_strategy", "daily"),
            "version": widgets_data.get("version", "1.0.0"),
            "confidence": widgets_data.get("confidence", 0.8),
            "generated_at": int(widgets_data.get("generated_at", datetime.now().timestamp() * 1000)),
            "status": "active"
        }

        # Call Convex API to update the widgets
        from app.convex_toolkit.api.project_widgets_convex import update_project_widgets
        success = await update_project_widgets(existing_widgets_id, updates)
        
        if not success:
            raise Exception("Convex did not successfully update widgets")

        logger.info(f"Widgets updated in Convex with ID: {existing_widgets_id}")
        return existing_widgets_id

    except Exception as e:
        logger.error(f"Failed to update widgets in Convex: {str(e)}")
        raise Exception(f"Failed to update widgets: {str(e)}")


@router.post("/generate", response_model=GenerateWidgetsResponse)
async def generate_widgets(
    request: GenerateWidgetsRequest,
    http_request: Request,
) -> GenerateWidgetsResponse:
    """
    Generate personalized widgets for a project based on its fingerprint.
    """
    try:
        # Authenticate the request
        user_id = await auth_service.authenticate_request(http_request)
        logger.info(f"Generating widgets for project {request.project_id} by user {user_id}")

        # If no fingerprint data provided, fetch it from Convex by project ID
        fingerprint_data = request.fingerprint_data
        if not fingerprint_data:
            try:
                from app.convex_toolkit.api.project_fingerprint import get_fingerprint_by_project
                fingerprint_data = await get_fingerprint_by_project(request.project_id, user_id)
                logger.info(f"Retrieved fingerprint data by project from Convex: {fingerprint_data is not None}")
                
                if not fingerprint_data:
                    return GenerateWidgetsResponse(
                        success=False,
                        error="No fingerprint found for this project. Please complete the project discovery first."
                    )
            except Exception as e:
                logger.error(f"Failed to fetch fingerprint data by project: {str(e)}")
                return GenerateWidgetsResponse(
                    success=False,
                    error=f"Failed to fetch fingerprint data: {str(e)}"
                )

        # Check if widgets already exist for this project
        existing_widgets = None
        try:
            from app.convex_toolkit.api.project_widgets_convex import get_project_widgets_by_project
            existing_widgets = await get_project_widgets_by_project(request.project_id)
            if existing_widgets:
                logger.info(f"Widgets exist for project {request.project_id}, will update existing widgets")
            else:
                logger.info(f"No existing widgets found for project {request.project_id}, will create new widgets")
        except Exception as e:
            logger.info(f"Error checking for existing widgets for project {request.project_id}: {str(e)}")

        # Debug: Log the fingerprint data being passed to the widget agent
        logger.info(f"[WIDGET DEBUG] Project ID: {request.project_id}")
        logger.info(f"[WIDGET DEBUG] Fingerprint ID: {request.fingerprint_id}")
        logger.info(f"[WIDGET DEBUG] Fingerprint data keys: {list(fingerprint_data.keys()) if fingerprint_data else 'None'}")
        if fingerprint_data:
            logger.info(f"[WIDGET DEBUG] Project name: {fingerprint_data.get('name', 'Not found')}")
            logger.info(f"[WIDGET DEBUG] Project domain: {fingerprint_data.get('domain', 'Not found')}")
            logger.info(f"[WIDGET DEBUG] Project description: {fingerprint_data.get('description', 'Not found')}")

        # Generate widgets using the agent
        result = await generate_project_widgets(
            project_fingerprint=fingerprint_data or {},
            project_id=request.project_id,
            fingerprint_id=request.fingerprint_id,
            user_preferences=request.user_preferences
        )

        if result['success']:
            widgets_data = result['widgets']
            
            # Save the generated widgets to Convex
            if existing_widgets:
                # Update existing widgets
                widgets_id = await _update_widgets_in_convex(
                    widgets_data=widgets_data,
                    existing_widgets=existing_widgets,
                    project_id=request.project_id,
                    fingerprint_id=request.fingerprint_id,
                    user_id=user_id
                )
            else:
                # Create new widgets
                widgets_id = await _save_widgets_to_convex(
                    widgets_data=widgets_data,
                    project_id=request.project_id,
                    fingerprint_id=request.fingerprint_id,
                    user_id=user_id
                )

            return GenerateWidgetsResponse(
                success=True,
                widgets=widgets_data,
                widgets_id=widgets_id
            )
        else:
            logger.error(f"Widget generation failed: {result.get('error', 'Unknown error')}")
            return GenerateWidgetsResponse(
                success=False,
                error=result.get('error', 'Widget generation failed')
            )

    except Exception as e:
        logger.error(f"Failed to generate widgets: {str(e)}")
        return GenerateWidgetsResponse(
            success=False,
            error=str(e)
        )
