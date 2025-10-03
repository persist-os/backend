"""
Convex API functions for project widgets operations.
"""

import logging
from typing import Dict, Any, Optional, List
from app.convex_toolkit.api.base import call_convex_api
from app.convex_toolkit.convex_response_handler import unwrap_convex_response, unwrap_convex_dict

logger = logging.getLogger(__name__)


async def create_project_widgets(widgets_data: Dict[str, Any]) -> str:
    """
    Create or update project widgets in Convex using the clean upsert endpoint.
    
    Args:
        widgets_data: The widgets data for the project
        
    Returns:
        The widgets ID (creates new or updates existing)
    """
    try:
        logger.info(f"[create_project_widgets] Upserting widgets for project {widgets_data.get('projectId')}")

        # Call the clean upsert endpoint
        result = await call_convex_api(
            path="api/project-widgets/upsert",
            method="POST",
            args=widgets_data
        )

        logger.info(f"[create_project_widgets] Convex response: {result}")

        # Extract the actual data from the formatted response (handle double-wrapping)
        if result and result.get("success") and result.get("data"):
            data = result["data"]
            # Handle double-wrapped response structure
            if isinstance(data, dict) and data.get("success") and data.get("data"):
                convex_result = data["data"]
            else:
                convex_result = data
            
            # ✅ Handle new Convex response structure: {layoutId, widgetIds, widgetCount}
            if isinstance(convex_result, dict) and "layoutId" in convex_result:
                widgets_id = convex_result["layoutId"]
                logger.info(f"[create_project_widgets] Upserted widgets with layout ID: {widgets_id}, widget count: {convex_result.get('widgetCount', 0)}")
            else:
                # Legacy: single string ID
                widgets_id = convex_result
                logger.info(f"[create_project_widgets] Upserted widgets with ID: {widgets_id}")
            
            return widgets_id
        else:
            error_msg = result.get("error", "Unknown error") if result else "Empty response from Convex"
            logger.error(f"[create_project_widgets] Failed to upsert widgets: {error_msg}")
            raise Exception(f"Failed to upsert widgets: {error_msg}")

    except Exception as e:
        logger.error(f"[create_project_widgets] Exception during widgets upsert: {str(e)}")
        raise Exception(f"Failed to upsert widgets: {str(e)}")


async def get_project_widgets(widgets_id: str) -> Optional[Dict[str, Any]]:
    """
    Get project widgets by ID from Convex using the clean get endpoint.
    
    Args:
        widgets_id: The ID of the widgets record
        
    Returns:
        The widgets data or None if not found
    """
    try:
        logger.info(f"[get_project_widgets] Fetching widgets {widgets_id}")

        # Call the clean get endpoint
        result = await call_convex_api(
            path="api/project-widgets/get",
            method="GET",
            args={"widgetsId": widgets_id}
        )

        logger.info(f"[get_project_widgets] Convex response: {result}")
        
        # Extract the actual data from the formatted response
        if result and result.get("success") and result.get("data"):
            return result["data"]
        else:
            logger.warning(f"[get_project_widgets] No widgets found for ID: {widgets_id}")
            return None

    except Exception as e:
        logger.error(f"[get_project_widgets] Exception during widgets fetch: {str(e)}")
        raise Exception(f"Failed to fetch widgets: {str(e)}")


async def get_widget_by_id(project_id: str, widget_id: str, user_id: Optional[str] = None) -> Optional[Dict[str, Any]]:
    """
    Get a single widget by Convex widget ID.
    
    Args:
        project_id: The ID of the project (used for validation)
        widget_id: The Convex widget ID (e.g., "k18xxxxx")
        user_id: Optional user ID for access validation
        
    Returns:
        Widget data or None if not found
    """
    try:
        logger.info(f"[get_widget_by_id] Fetching widget {widget_id} from project {project_id}")

        # ✅ Use the new widgets endpoint that accepts Convex IDs directly
        args = {"widgetId": widget_id}
        if user_id:
            args["userId"] = user_id
            
        result = await call_convex_api(
            path=f"api/widgets/{widget_id}",  # ✅ Updated to use new endpoint
            method="GET",
            args=args
        )

        logger.info(f"[get_widget_by_id] Raw Convex response: {result}")
        
        # Use response handler to unwrap nested response
        wrapped = unwrap_convex_response(result, context="widget_by_id")
        
        if wrapped.success and wrapped.data:
            # ✅ Verify widget belongs to the project
            widget_data = wrapped.data
            if widget_data.get("projectId") != project_id:
                logger.warning(f"[get_widget_by_id] Widget {widget_id} does not belong to project {project_id}")
                return None
            
            logger.info(f"[get_widget_by_id] Successfully retrieved widget {widget_id}")
            return widget_data
        else:
            logger.warning(f"[get_widget_by_id] Widget not found: {wrapped.error}")
            return None

    except Exception as e:
        logger.error(f"[get_widget_by_id] Exception during widget fetch: {str(e)}")
        raise Exception(f"Failed to fetch widget: {str(e)}")


async def get_project_widgets_by_project(project_id: str, user_id: Optional[str] = None) -> Optional[Dict[str, Any]]:
    """
    Get project widgets by project ID from Convex using the clean getByProject endpoint.
    
    Args:
        project_id: The ID of the project
        user_id: Optional user ID for access validation
        
    Returns:
        Project widgets data or None if not found
    """
    try:
        logger.info(f"[get_project_widgets_by_project] Fetching widgets for project {project_id}")

        # Call the clean getByProject endpoint
        args = {"projectId": project_id}
        if user_id:
            args["userId"] = user_id
            
        result = await call_convex_api(
            path="api/project-widgets/getByProject",
            method="GET",
            args=args
        )

        logger.info(f"[get_project_widgets_by_project] Raw Convex response: {result}")
        
        # Use response handler to unwrap nested response
        wrapped = unwrap_convex_response(result, context="project_widgets")
        
        if wrapped.success and wrapped.data:
            logger.info(f"[get_project_widgets_by_project] Successfully unwrapped widgets for project {project_id}")
            return wrapped.data
        else:
            logger.warning(f"[get_project_widgets_by_project] Failed to get widgets: {wrapped.error}")
            return None

    except Exception as e:
        logger.error(f"[get_project_widgets_by_project] Exception during widgets fetch: {str(e)}")
        raise Exception(f"Failed to fetch widgets: {str(e)}")


async def update_project_widgets(widgets_data: Dict[str, Any]) -> str:
    """
    Update project widgets in Convex using the clean upsert endpoint.
    Note: The upsert endpoint handles both create and update operations.
    
    Args:
        widgets_data: The complete widgets data including all required fields
        
    Returns:
        The widgets ID if successful
    """
    try:
        logger.info(f"[update_project_widgets] Updating widgets for project {widgets_data.get('projectId')}")

        # Use the same upsert endpoint for updates - it handles both create and update
        result = await call_convex_api(
            path="api/project-widgets/upsert",
            method="POST",
            args=widgets_data
        )

        logger.info(f"[update_project_widgets] Convex response: {result}")
        
        # Extract the actual data from the formatted response
        if result and result.get("success") and result.get("data"):
            widgets_id = result["data"]
            logger.info(f"[update_project_widgets] Updated widgets with ID: {widgets_id}")
            return widgets_id
        else:
            error_msg = result.get("error", "Unknown error") if result else "Empty response from Convex"
            logger.error(f"[update_project_widgets] Failed to update widgets: {error_msg}")
            raise Exception(f"Failed to update widgets: {error_msg}")

    except Exception as e:
        logger.error(f"[update_project_widgets] Exception during widgets update: {str(e)}")
        raise Exception(f"Failed to update widgets: {str(e)}")


async def delete_project_widgets(project_id: str, user_id: str) -> bool:
    """
    Delete all widgets for a project from Convex using the clean delete endpoint.
    
    Args:
        project_id: The ID of the project
        user_id: The ID of the user
        
    Returns:
        True if successful, False otherwise
    """
    try:
        logger.info(f"[delete_project_widgets] Deleting all widgets for project {project_id}")

        # Call the clean delete endpoint
        result = await call_convex_api(
            path="api/project-widgets/delete",
            method="DELETE",
            args={"projectId": project_id, "userId": user_id}
        )

        logger.info(f"[delete_project_widgets] Convex response: {result}")
        return result.get("success", False) if result else False

    except Exception as e:
        logger.error(f"[delete_project_widgets] Exception during widgets deletion: {str(e)}")
        raise Exception(f"Failed to delete widgets: {str(e)}")
