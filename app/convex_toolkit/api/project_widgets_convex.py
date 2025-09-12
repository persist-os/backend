"""
Convex API functions for project widgets operations.
"""

import logging
from typing import Dict, Any, Optional
from app.convex_toolkit.api.base import call_convex_api

logger = logging.getLogger(__name__)


async def create_project_widgets(widgets_data: Dict[str, Any]) -> str:
    """
    Create a new project widgets record in Convex.
    
    Args:
        widgets_data: The widgets data to store
        
    Returns:
        The ID of the created widgets record
    """
    try:
        logger.info(f"[create_project_widgets] Creating widgets for project {widgets_data.get('projectId')}")

        # Call the Convex mutation
        result = await call_convex_api(
            path="api/project-widgets/createProjectWidgets",
            method="POST",
            args=widgets_data
        )

        logger.info(f"[create_project_widgets] Convex response: {result}")

        # Extract the actual data from the formatted response
        if result and result.get("success") and result.get("data"):
            # The data might be wrapped again, so extract the actual widget ID
            widgets_data = result["data"]
            if isinstance(widgets_data, dict) and "data" in widgets_data:
                widgets_id = widgets_data["data"]
            else:
                widgets_id = widgets_data
            logger.info(f"[create_project_widgets] Created widgets with ID: {widgets_id}")
            return widgets_id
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


async def get_project_widgets_by_project(project_id: str) -> Optional[Dict[str, Any]]:
    """
    Get project widgets by project ID from Convex.
    
    Args:
        project_id: The ID of the project
        
    Returns:
        The widgets data or None if not found
    """
    try:
        logger.info(f"[get_project_widgets_by_project] Fetching widgets for project {project_id}")

        # Call the Convex query
        result = await call_convex_api(
            path="api/project-widgets/getProjectWidgetsByProject",
            method="GET",
            args={"projectId": project_id}
        )

        logger.info(f"[get_project_widgets_by_project] Convex response: {result}")
        
        # Extract the actual data from the formatted response
        if result and result.get("success") and result.get("data"):
            # The data might be wrapped again, so extract the actual widgets data
            widgets_data = result["data"]
            if isinstance(widgets_data, dict) and "data" in widgets_data:
                actual_data = widgets_data["data"]
                if actual_data is None:
                    logger.warning(f"[get_project_widgets_by_project] No widgets found for project: {project_id}")
                    return None
                return actual_data
            else:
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


async def delete_project_widgets(widgets_id: str) -> bool:
    """
    Delete project widgets from Convex.
    
    Args:
        widgets_id: The ID of the widgets record
        
    Returns:
        True if successful, False otherwise
    """
    try:
        logger.info(f"[delete_project_widgets] Deleting widgets {widgets_id}")

        # Call the Convex mutation
        result = await call_convex_api(
            path="api/project-widgets/deleteProjectWidgets",
            method="POST",
            args={"widgetsId": widgets_id}
        )

        logger.info(f"[delete_project_widgets] Convex response: {result}")
        return bool(result)

    except Exception as e:
        logger.error(f"[delete_project_widgets] Exception during widgets deletion: {str(e)}")
        raise Exception(f"Failed to delete widgets: {str(e)}")
