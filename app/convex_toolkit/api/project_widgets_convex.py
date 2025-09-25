"""
Convex API functions for project widgets operations.
"""

import logging
from typing import Dict, Any, Optional, List
from app.convex_toolkit.api.base import call_convex_api

logger = logging.getLogger(__name__)


async def create_project_widgets(widgets_data: Dict[str, Any]) -> List[str]:
    """
    Create individual widget entries in Convex.
    
    Args:
        widgets_data: The widgets data containing individual widget entries
        
    Returns:
        List of IDs of the created individual widgets
    """
    try:
        logger.info(f"[create_project_widgets] Creating individual widgets for project {widgets_data.get('projectId')}")

        # Call the Convex mutation for creating individual widgets
        result = await call_convex_api(
            path="api/projectWidgetsMutations/createWidgetsFromAgent",
            method="POST",
            args=widgets_data
        )

        logger.info(f"[create_project_widgets] Convex response: {result}")

        # Extract the actual data from the formatted response
        if result and result.get("success") and result.get("data"):
            widget_ids = result["data"]
            logger.info(f"[create_project_widgets] Created {len(widget_ids)} individual widgets")
            return widget_ids
        else:
            error_msg = result.get("error", "Unknown error") if result else "Empty response from Convex"
            logger.error(f"[create_project_widgets] Failed to create widgets: {error_msg}")
            raise Exception(f"Failed to create widgets: {error_msg}")

    except Exception as e:
        logger.error(f"[create_project_widgets] Exception during widgets creation: {str(e)}")
        raise Exception(f"Failed to create widgets: {str(e)}")


async def get_project_widgets(widgets_id: str) -> Optional[Dict[str, Any]]:
    """
    Get project widgets by ID from Convex.
    
    Args:
        widgets_id: The ID of the widgets record
        
    Returns:
        The widgets data or None if not found
    """
    try:
        logger.info(f"[get_project_widgets] Fetching widgets {widgets_id}")

        # Call the Convex query
        result = await call_convex_api(
            path="api/project-widgets/getProjectWidgets",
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


async def get_project_widgets_by_project(project_id: str) -> Optional[List[Dict[str, Any]]]:
    """
    Get individual widgets by project ID from Convex.
    
    Args:
        project_id: The ID of the project
        
    Returns:
        List of individual widget data or None if not found
    """
    try:
        logger.info(f"[get_project_widgets_by_project] Fetching individual widgets for project {project_id}")

        # Call the Convex query for individual widgets
        result = await call_convex_api(
            path="api/projectWidgetsQueries/getWidgetsByProject",
            method="GET",
            args={"projectId": project_id}
        )

        logger.info(f"[get_project_widgets_by_project] Convex response: {result}")
        
        # Extract the actual data from the formatted response
        if result and result.get("success") and result.get("data"):
            widgets_data = result["data"]
            logger.info(f"[get_project_widgets_by_project] Found {len(widgets_data)} individual widgets")
            return widgets_data
        else:
            logger.warning(f"[get_project_widgets_by_project] No widgets found for project: {project_id}")
            return None

    except Exception as e:
        logger.error(f"[get_project_widgets_by_project] Exception during widgets fetch: {str(e)}")
        raise Exception(f"Failed to fetch widgets: {str(e)}")


async def update_project_widgets(widgets_id: str, updates: Dict[str, Any]) -> bool:
    """
    Update project widgets in Convex.
    
    Args:
        widgets_id: The ID of the widgets record
        updates: The updates to apply
        
    Returns:
        True if successful, False otherwise
    """
    try:
        logger.info(f"[update_project_widgets] Updating widgets {widgets_id}")

        # Call the Convex mutation
        result = await call_convex_api(
            path="api/project-widgets/updateProjectWidgets",
            method="POST",
            args={
                "widgetsId": widgets_id,
                **updates
            }
        )

        logger.info(f"[update_project_widgets] Convex response: {result}")
        return bool(result)

    except Exception as e:
        logger.error(f"[update_project_widgets] Exception during widgets update: {str(e)}")
        raise Exception(f"Failed to update widgets: {str(e)}")


async def delete_project_widgets(project_id: str, user_id: str) -> bool:
    """
    Delete all widgets for a project from Convex.
    
    Args:
        project_id: The ID of the project
        user_id: The ID of the user
        
    Returns:
        True if successful, False otherwise
    """
    try:
        logger.info(f"[delete_project_widgets] Deleting all widgets for project {project_id}")

        # Call the Convex mutation
        result = await call_convex_api(
            path="api/projectWidgetsMutations/deleteProjectWidgets",
            method="POST",
            args={"projectId": project_id, "userId": user_id}
        )

        logger.info(f"[delete_project_widgets] Convex response: {result}")
        return bool(result)

    except Exception as e:
        logger.error(f"[delete_project_widgets] Exception during widgets deletion: {str(e)}")
        raise Exception(f"Failed to delete widgets: {str(e)}")
