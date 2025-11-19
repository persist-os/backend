"""
Convex API functions for project widgets operations.
"""

import asyncio
import logging
from typing import Dict, Any, Optional, List
from app.convex_toolkit.api.base import call_convex_api
from app.convex_toolkit.convex_response_handler import unwrap_convex_response, unwrap_convex_dict, StandardConvexResponse

logger = logging.getLogger(__name__)


async def create_project_widgets(widgets_data: Dict[str, Any]) -> Dict[str, Any]:
    """
    Create or update project widgets in Convex.
    
    For single widget creation (orchestrator), uses append endpoint to preserve existing widgets.
    For batch creation (initial generation), uses upsert endpoint to replace all widgets.
    
    Args:
        widgets_data: The widgets data for the project
        
    Returns:
        The widgets ID (creates new or updates existing)
    """
    try:
        project_id = widgets_data.get('projectId')
        widgets = widgets_data.get('widgets', [])
        is_single_widget = len(widgets) == 1
        
        if is_single_widget:
            # ✅ Single widget creation - use append to preserve existing widgets
            logger.info(f"[create_project_widgets] Appending single widget to project {project_id}")
            endpoint = "api/project-widgets/append"
        else:
            # Batch creation - use upsert to replace all widgets
            logger.info(f"[create_project_widgets] Upserting {len(widgets)} widgets for project {project_id}")
            endpoint = "api/project-widgets/upsert"

        # Call the appropriate endpoint
        result = await call_convex_api(
            path=endpoint,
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
                widget_ids = convex_result.get("widgetIds", [])
                logger.info(f"[create_project_widgets] {'Appended' if is_single_widget else 'Upserted'} widgets with layout ID: {widgets_id}, widget count: {len(widget_ids)}, widget IDs: {widget_ids}")
                # Return dict with both layoutId and widgetIds for single widget creation
                if widget_ids:
                    return {"layoutId": widgets_id, "widgetIds": widget_ids, "widgetId": widget_ids[0]}
                return {"layoutId": widgets_id, "widgetIds": [], "widgetId": widgets_id}
            else:
                # Legacy: single string ID
                widgets_id = convex_result
                logger.info(f"[create_project_widgets] {'Appended' if is_single_widget else 'Upserted'} widgets with ID: {widgets_id}")
                return {"layoutId": widgets_id, "widgetIds": [], "widgetId": widgets_id}
        else:
            error_msg = result.get("error", "Unknown error") if result else "Empty response from Convex"
            logger.error(f"[create_project_widgets] Failed to {'append' if is_single_widget else 'upsert'} widgets: {error_msg}")
            raise Exception(f"Failed to {'append' if is_single_widget else 'upsert'} widgets: {error_msg}")

    except Exception as e:
        is_single_widget = len(widgets_data.get('widgets', [])) == 1
        logger.error(f"[create_project_widgets] Exception during widgets {'append' if is_single_widget else 'upsert'}: {str(e)}")
        raise Exception(f"Failed to {'append' if is_single_widget else 'upsert'} widgets: {str(e)}")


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
        
        # Check if result indicates failure before unwrapping
        if not result or not result.get("success"):
            error_detail = result.get("error") if result else None
            message_detail = result.get("message") if result else None
            error_detail = error_detail or message_detail or "Unknown error"
            logger.warning(
                f"[get_project_widgets_by_project] Convex API returned failure: {error_detail}\n"
                f"  Full response: {result}"
            )
            return None
        
        # Use response handler to unwrap nested response
        wrapped = unwrap_convex_response(result, context="project_widgets")
        
        if wrapped.success and wrapped.data:
            logger.info(f"[get_project_widgets_by_project] Successfully unwrapped widgets for project {project_id}")
            return wrapped.data
        else:
            # Preserve error from wrapped OR fall back to raw result
            error_detail = (
                wrapped.error 
                or (result.get("error") if isinstance(result, dict) else None)
                or (result.get("message") if isinstance(result, dict) else None)
                or f"Unknown error (status: {result.get('status_code', 'N/A') if isinstance(result, dict) else 'N/A'})"
            )
            logger.warning(
                f"[get_project_widgets_by_project] Failed to get widgets: {error_detail}\n"
                f"  Wrapped response: success={wrapped.success}, error={wrapped.error}, data={wrapped.data is not None}\n"
                f"  Raw response: {result}"
            )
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


# ============================================================================
# Orchestration Query Methods
# ============================================================================

async def get_all_project_widgets(
    project_id: str,
    user_id: Optional[str] = None
) -> StandardConvexResponse[List[Dict[str, Any]]]:
    """
    Get all widgets for a project (no filtering).
    
    Args:
        project_id: The ID of the project
        user_id: Optional user ID for access validation
        
    Returns:
        StandardConvexResponse containing list of all widgets for the project
    """
    try:
        logger.info(f"[get_all_project_widgets] Fetching all widgets for project {project_id}")
        
        args = {"userId": user_id} if user_id else {}
        result = await call_convex_api(
            path=f"api/widgets/project/{project_id}",
            method="GET",
            args=args
        )
        
        response = unwrap_convex_response(result, context="all_project_widgets")
        
        if response.success and response.data:
            logger.info(f"[get_all_project_widgets] Found {len(response.data) if isinstance(response.data, list) else 0} widgets")
        
        return response
        
    except Exception as e:
        logger.error(f"[get_all_project_widgets] Exception: {str(e)}", exc_info=True)
        return StandardConvexResponse(success=False, error=str(e))


async def get_widgets_by_workflow_stage(
    project_id: str,
    workflow_stage: str,
    user_id: Optional[str] = None
) -> List[Dict[str, Any]]:
    """
    Get all widgets for a project filtered by workflow stage.
    
    Args:
        project_id: The ID of the project
        workflow_stage: The workflow stage (gathering, analysis, synthesis, tracking, reporting)
        user_id: Optional user ID for access validation
        
    Returns:
        List of widgets in the specified workflow stage
    """
    try:
        logger.info(f"[get_widgets_by_workflow_stage] Fetching {workflow_stage} widgets for project {project_id}")
        
        # Get all widgets first (using StandardConvexResponse)
        widgets_result = await get_all_project_widgets(project_id, user_id)
        
        if not widgets_result.success or not widgets_result.data:
            return []
        
        # Filter by workflow stage
        filtered_widgets = [
            w for w in widgets_result.data
            if w.get("workflow_stage") == workflow_stage
        ]
        
        logger.info(
            f"[get_widgets_by_workflow_stage] Found {len(filtered_widgets)} widgets in stage '{workflow_stage}'"
        )
        return filtered_widgets
        
    except Exception as e:
        logger.error(f"[get_widgets_by_workflow_stage] Exception: {str(e)}", exc_info=True)
        return []


async def get_widget_dependencies(
    project_id: str,
    widget_id: str,
    user_id: Optional[str] = None
) -> Dict[str, List[Dict[str, Any]]]:
    """
    Get all widgets that this widget depends on (should run after).
    
    Args:
        project_id: The ID of the project
        widget_id: The widget ID (not Convex ID) to get dependencies for
        user_id: Optional user ID for access validation
        
    Returns:
        Dict with "dependencies" key containing list of widgets this one depends on
    """
    try:
        logger.info(f"[get_widget_dependencies] Finding dependencies for widget {widget_id}")
        
        # Get all widgets for the project
        args = {"userId": user_id} if user_id else {}
        result = await call_convex_api(
            path=f"api/widgets/project/{project_id}",
            method="GET",
            args=args
        )
        
        wrapped = unwrap_convex_response(result, context="widget_dependencies")
        
        if not wrapped.success or not wrapped.data:
            return {"dependencies": []}
        
        all_widgets = wrapped.data if isinstance(wrapped.data, list) else []
        
        # Find the target widget
        target_widget = next((w for w in all_widgets if w.get("widget_id") == widget_id), None)
        if not target_widget:
            logger.warning(f"[get_widget_dependencies] Widget {widget_id} not found")
            return {"dependencies": []}
        
        # Get dependency hints
        dep_hints = target_widget.get("dependency_hints", {})
        should_run_after = dep_hints.get("should_run_after", []) if dep_hints else []
        
        # Find the actual widget objects
        dependencies = [
            w for w in all_widgets
            if w.get("widget_id") in should_run_after
        ]
        
        logger.info(
            f"[get_widget_dependencies] Widget {widget_id} depends on {len(dependencies)} widgets"
        )
        return {"dependencies": dependencies}
        
    except Exception as e:
        logger.error(f"[get_widget_dependencies] Exception: {str(e)}")
        return {"dependencies": []}


async def get_dependent_widgets(
    project_id: str,
    widget_id: str,
    user_id: Optional[str] = None
) -> Dict[str, List[Dict[str, Any]]]:
    """
    Get all widgets that depend on this widget (should run after this one).
    
    Args:
        project_id: The ID of the project
        widget_id: The widget ID (not Convex ID) to find dependents for
        user_id: Optional user ID for access validation
        
    Returns:
        Dict with "dependents" key containing list of widgets that depend on this one
    """
    try:
        logger.info(f"[get_dependent_widgets] Finding widgets that depend on {widget_id}")
        
        # Get all widgets for the project
        args = {"userId": user_id} if user_id else {}
        result = await call_convex_api(
            path=f"api/widgets/project/{project_id}",
            method="GET",
            args=args
        )
        
        wrapped = unwrap_convex_response(result, context="dependent_widgets")
        
        if not wrapped.success or not wrapped.data:
            return {"dependents": []}
        
        all_widgets = wrapped.data if isinstance(wrapped.data, list) else []
        
        # Find widgets that list this widget in their should_run_after
        dependents = []
        for widget in all_widgets:
            dep_hints = widget.get("dependency_hints", {})
            should_run_after = dep_hints.get("should_run_after", []) if dep_hints else []
            if widget_id in should_run_after:
                dependents.append(widget)
        
        logger.info(
            f"[get_dependent_widgets] Found {len(dependents)} widgets that depend on {widget_id}"
        )
        return {"dependents": dependents}
        
    except Exception as e:
        logger.error(f"[get_dependent_widgets] Exception: {str(e)}")
        return {"dependents": []}


async def get_parallel_executable_widgets(
    project_id: str,
    user_id: Optional[str] = None
) -> Dict[str, List[List[str]]]:
    """
    Get groups of widgets that can run in parallel (no dependencies between them).
    
    Args:
        project_id: The ID of the project
        user_id: Optional user ID for access validation
        
    Returns:
        Dict with "parallel_groups" key containing groups of widget IDs that can run together
    """
    try:
        logger.info(f"[get_parallel_executable_widgets] Finding parallel execution groups for project {project_id}")
        
        # Get all widgets for the project
        args = {"userId": user_id} if user_id else {}
        result = await call_convex_api(
            path=f"api/widgets/project/{project_id}",
            method="GET",
            args=args
        )
        
        wrapped = unwrap_convex_response(result, context="parallel_widgets")
        
        if not wrapped.success or not wrapped.data:
            return {"parallel_groups": []}
        
        all_widgets = wrapped.data if isinstance(wrapped.data, list) else []
        
        # Group widgets by workflow stage (widgets in same stage can often run in parallel)
        stage_groups: Dict[str, List[str]] = {}
        for widget in all_widgets:
            stage = widget.get("workflow_stage", "unknown")
            if stage not in stage_groups:
                stage_groups[stage] = []
            
            # Only include if widget explicitly allows parallel execution or has no dependencies
            dep_hints = widget.get("dependency_hints", {})
            can_parallel = dep_hints.get("can_run_parallel_with", []) if dep_hints else []
            should_run_after = dep_hints.get("should_run_after", []) if dep_hints else []
            
            # Widget can run in parallel if it either declares parallel partners or has no dependencies
            if can_parallel or not should_run_after:
                stage_groups[stage].append(widget.get("widget_id"))
        
        # Convert to list of groups
        parallel_groups = [widgets for stage, widgets in stage_groups.items() if len(widgets) > 1]
        
        logger.info(
            f"[get_parallel_executable_widgets] Found {len(parallel_groups)} parallel execution groups"
        )
        return {"parallel_groups": parallel_groups}
        
    except Exception as e:
        logger.error(f"[get_parallel_executable_widgets] Exception: {str(e)}")
        return {"parallel_groups": []}


async def get_widget(widget_id: str, user_id: Optional[str] = None) -> StandardConvexResponse[Dict[str, Any]]:
    """
    Get a single widget by Convex widget ID (simplified wrapper without project_id requirement).
    
    Args:
        widget_id: The Convex widget ID (e.g., "k18xxxxx")
        user_id: Optional user ID for access validation
        
    Returns:
        StandardConvexResponse containing widget data
    """
    try:
        logger.info(f"[get_widget] Fetching widget {widget_id}")
        
        args = {"widgetId": widget_id}
        if user_id:
            args["userId"] = user_id
            
        result = await call_convex_api(
            path=f"api/widgets/{widget_id}",
            method="GET",
            args=args
        )
        
        wrapped = unwrap_convex_response(result, context="get_widget")
        
        if wrapped.success and wrapped.data:
            logger.info(f"[get_widget] Successfully retrieved widget {widget_id}")
        else:
            logger.warning(f"[get_widget] Widget not found: {wrapped.error}")
        
        return wrapped
        
    except Exception as e:
        logger.error(f"[get_widget] Exception during widget fetch: {str(e)}")
        return StandardConvexResponse(success=False, error=str(e))


async def update_widget(widget_id: str, updates: Dict[str, Any], user_id: str) -> StandardConvexResponse[bool]:
    """
    Update a single widget by Convex widget ID.
    
    Handles concurrent update conflicts gracefully with retry logic and exponential backoff.
    Provides defense-in-depth in addition to mutation-side retry logic.
    
    Args:
        widget_id: The Convex widget ID (e.g., "k18xxxxx")
        updates: Dictionary of fields to update
        user_id: User ID for access validation
        
    Returns:
        StandardConvexResponse with success boolean
    """
    max_retries = 3
    last_error: Optional[Exception] = None
    
    for attempt in range(max_retries):
        try:
            logger.info(f"[update_widget] Preparing to update widget {widget_id} with fields: {list(updates.keys())} (attempt {attempt + 1}/{max_retries})")
            logger.debug(f"[update_widget] Full updates payload: {updates}")
            
            result = await call_convex_api(
                path=f"api/widgets/{widget_id}",
                method="PATCH",
                args={
                    "userId": user_id,
                    "updates": updates
                }
            )
            
            wrapped = unwrap_convex_response(result, context="update_widget")
            
            if wrapped.success:
                logger.info(f"[update_widget] Successfully updated widget {widget_id}")
                return wrapped
            else:
                # Check if this is a Convex conflict error
                error_msg = wrapped.error or ""
                if "changed while this mutation" in error_msg and attempt < max_retries - 1:
                    # Exponential backoff: 50ms, 100ms, 200ms
                    delay_ms = 50 * (2 ** attempt)
                    logger.warning(
                        f"[update_widget] Conflict detected on attempt {attempt + 1}, "
                        f"retrying after {delay_ms}ms delay"
                    )
                    await asyncio.sleep(delay_ms / 1000.0)
                    last_error = Exception(error_msg)
                    continue
                else:
                    logger.error(f"[update_widget] Failed to update widget: {wrapped.error}")
                    return wrapped
        
        except Exception as e:
            error_msg = str(e)
            # Check if this is a Convex conflict error
            if "changed while this mutation" in error_msg and attempt < max_retries - 1:
                # Exponential backoff: 50ms, 100ms, 200ms
                delay_ms = 50 * (2 ** attempt)
                logger.warning(
                    f"[update_widget] Conflict exception on attempt {attempt + 1}, "
                    f"retrying after {delay_ms}ms delay: {error_msg}"
                )
                await asyncio.sleep(delay_ms / 1000.0)
                last_error = e
                continue
            else:
                logger.error(f"[update_widget] Exception during widget update: {error_msg}")
                return StandardConvexResponse(success=False, error=error_msg)
    
    # Max retries exceeded
    error_msg = str(last_error) if last_error else "Failed to update widget after retries"
    logger.error(f"[update_widget] Max retries exceeded: {error_msg}")
    return StandardConvexResponse(success=False, error=error_msg)
