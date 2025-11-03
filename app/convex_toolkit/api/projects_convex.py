"""
Projects Convex API Toolkit

Provides functions for interacting with projects in Convex database.
Follows CONVEX_SAVE_ABSOLUTE_LAW.md patterns.
"""

from typing import Dict, Any, Optional, Union
import logging
from .base import call_convex_api
from app.convex_toolkit.convex_response_handler import unwrap_convex_response
from app.convex_toolkit.models.base import ConvexResponse
from app.models.project_models import ProjectUpdate

logger = logging.getLogger(__name__)


async def get_project(project_id: str, user_id: str) -> ConvexResponse[Dict[str, Any]]:
    """
    Get project by ID.
    
    Args:
        project_id: Project ID (Convex ID)
        user_id: User ID (for authorization)
    
    Returns:
        ConvexResponse with project data dict
    """
    try:
        response = await call_convex_api(
            path="api/projects/getById",
            method="POST",
            args={"projectId": project_id, "userId": user_id}
        )
        return unwrap_convex_response(response, context="get_project")
    except Exception as e:
        logger.error(f"[PROJECTS_CONVEX] get_project failed: {e}", exc_info=True)
        return ConvexResponse(success=False, error=str(e))


async def update_project(
    project_id: str,
    user_id: str,
    updates: Union[ProjectUpdate, Dict[str, Any]]
) -> ConvexResponse[Dict[str, Any]]:
    """
    Update project fields.
    
    Args:
        project_id: Project ID (Convex ID)
        user_id: User ID (for authorization)
        updates: ProjectUpdate model or dict of fields to update
                 (e.g., {"status": "working", "llmCallsToday": 0})
    
    Returns:
        ConvexResponse with success status and updated project ID
    
    Example:
        # Using Pydantic model (type-safe)
        update_model = ProjectUpdate(status=ProjectStatus.WORKING, llm_calls_today=0)
        response = await update_project(project_id, user_id, update_model)
        
        # Using dict (flexible)
        response = await update_project(project_id, user_id, {"status": "working"})
    """
    try:
        # Convert Pydantic model to dict if needed
        if isinstance(updates, ProjectUpdate):
            updates_dict = updates.model_dump(by_alias=True, exclude_none=True)
        else:
            updates_dict = updates
        
        response = await call_convex_api(
            path="api/projects/updateProject",
            method="POST",
            args={
                "projectId": project_id,
                "userId": user_id,
                "updates": updates_dict
            }
        )
        return unwrap_convex_response(response, context="update_project")
    except Exception as e:
        logger.error(f"[PROJECTS_CONVEX] update_project failed: {e}", exc_info=True)
        return ConvexResponse(success=False, error=str(e))

