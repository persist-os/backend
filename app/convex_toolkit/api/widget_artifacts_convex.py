"""
Widget Artifacts Convex API

Multi-artifact persistence for widget executions.
Supports saving multiple artifacts per widget execution.
Includes distributed locking for artifact updates to prevent race conditions.
"""

from typing import Dict, Any, List
from datetime import datetime
import logging

from .base import call_convex_api
from app.services.artifact_lock_service import get_artifact_lock_service
from app.convex_toolkit.convex_response_handler import unwrap_convex_response
from app.convex_toolkit.models.base import ConvexResponse

logger = logging.getLogger(__name__)


async def create_widget_artifacts(
    widget_id: str,
    project_id: str,
    user_id: str,
    artifacts: List[Dict[str, Any]],
    execution_id: str
) -> List[str]:
    """
    Create multiple artifact outputs for a single widget execution.
    
    All artifacts share the same execution_id (outputId) to group them together.
    Each artifact is saved as a separate widget_output document.
    
    Args:
        widget_id: Widget ID
        project_id: Project ID
        user_id: User ID
        artifacts: List of artifact dicts (each with artifact_type, artifact_schema, artifact_data, metadata)
        execution_id: Shared execution ID for all artifacts from this execution
    
    Returns:
        List of created artifact IDs (_id from Convex)
    """
    try:
        if not artifacts:
            logger.warning(f"[WIDGET_ARTIFACTS] No artifacts to save for widget {widget_id}")
            return []
        
        artifact_ids = []
        operations = []
        lock_service = get_artifact_lock_service()
        
        for artifact in artifacts:
            artifact_type = artifact["artifact_type"]
            
            # CRITICAL: Acquire lock before artifact operation
            async with lock_service.locked(project_id, artifact_type, retry=True):
                # Check collaboration mode
                collaboration_mode = artifact.get("collaboration_mode", "create")
                
                if collaboration_mode == "update" and artifact.get("existing_artifact_id"):
                    # Update existing artifact (multi-widget collaboration)
                    existing_artifact_id = artifact["existing_artifact_id"]
                    existing_contributors = artifact.get("existing_contributors", [])
                    
                    # Append current widget to contributors if not already there
                    updated_contributors = existing_contributors.copy()
                    if widget_id not in updated_contributors:
                        updated_contributors.append(widget_id)
                    
                    update_data = {
                        "artifactData": artifact["artifact_data"],
                        "artifactSchema": artifact["artifact_schema"],
                        "contributors": updated_contributors,
                        "lastContributor": widget_id,
                        "version": artifact.get("version", 1) + 1,  # Increment version
                        "updatedAt": int(datetime.now().timestamp() * 1000)
                    }
                    
                    operations.append({
                        "type": "update",
                        "id": existing_artifact_id,
                        "data": update_data
                    })
                    
                    logger.info(
                        f"[WIDGET_ARTIFACTS] Updating existing artifact {existing_artifact_id} "
                        f"(locked) with widget {widget_id} as contributor"
                    )
                    
                else:
                    # Create new artifact (first widget to create this type)
                    output_data = {
                        "outputId": execution_id,  # Same execution ID for all artifacts
                        "widgetId": widget_id,
                        "projectId": project_id,  # Backend keeps "projectId" naming
                        "userId": user_id,
                        "artifactType": artifact["artifact_type"],
                        "artifactSchema": artifact["artifact_schema"],
                        "artifactData": artifact["artifact_data"],
                        # Collaboration fields
                        "contributors": [widget_id],  # Initialize with current widget
                        "lastContributor": widget_id,
                        "version": 1,  # First version
                        "userApproved": False,  # Not yet approved
                        "createdAt": int(datetime.now().timestamp() * 1000)
                    }
                    
                    operations.append({
                        "type": "create",
                        "data": output_data
                    })
                    
                    logger.info(
                        f"[WIDGET_ARTIFACTS] Creating new artifact of type {artifact_type} "
                        f"(locked) by widget {widget_id}"
                    )
            
            # Lock automatically released after 'with' block
        
        # Call Convex mutation with batch operations
        logger.info(f"[WIDGET_ARTIFACTS] Sending {len(operations)} operations to Convex")
        response = await call_convex_api(
            path="api/widgetOutputs/mutate",
            method="POST",
            args={"operations": operations}
        )
        
        # Log the FULL response for debugging
        logger.info(f"[WIDGET_ARTIFACTS] Raw Convex response: {response}")
        logger.info(f"[WIDGET_ARTIFACTS] Response type: {type(response)}")
        if isinstance(response, dict):
            logger.info(f"[WIDGET_ARTIFACTS] Response keys: {response.keys()}")
        
        # Extract IDs from response
        if isinstance(response, dict) and "results" in response:
            results = response["results"]
            logger.info(f"[WIDGET_ARTIFACTS] Found 'results' key with {len(results)} items")
            # Extract IDs from result objects
            artifact_ids = [r.get("id") for r in results if r.get("success") and r.get("id")]
            logger.info(f"[WIDGET_ARTIFACTS] Extracted {len(artifact_ids)} artifact IDs: {artifact_ids}")
        elif isinstance(response, list):
            artifact_ids = response
            logger.info(f"[WIDGET_ARTIFACTS] Response is list with {len(artifact_ids)} items")
        else:
            logger.warning(f"[WIDGET_ARTIFACTS] Unexpected response format: {type(response)}")
            logger.warning(f"[WIDGET_ARTIFACTS] Response content: {response}")
            artifact_ids = []
        
        logger.info(f"[WIDGET_ARTIFACTS] Created {len(artifact_ids)} artifacts for widget {widget_id}")
        return artifact_ids
        
    except Exception as e:
        logger.error(f"[WIDGET_ARTIFACTS] Failed to save artifacts: {e}", exc_info=True)
        raise


async def find_artifact_by_project_and_type(
    project_id: str,
    artifact_type: str,
    user_id: str
) -> ConvexResponse[Dict[str, Any]]:
    """
    Find existing artifact by projectId and artifactType.
    
    Used for multi-widget collaboration - checks if an artifact of
    this type already exists for the assignment.
    
    Args:
        project_id: Assignment ID
        artifact_type: Type of artifact to find
        user_id: User ID for ownership verification
    
    Returns:
        ConvexResponse with artifact data if found, None otherwise
    """
    try:
        raw_response = await call_convex_api(
            path=f"api/widgetOutputs/findByProjectAndType",
            method="GET",
            args={
                "projectId": project_id,
                "artifactType": artifact_type,
                "userId": user_id
            }
        )
        
        # Unwrap the response properly
        wrapped = unwrap_convex_response(raw_response, context="find_artifact_by_project_and_type")
        
        if not wrapped.success:
            return ConvexResponse.error_response(wrapped.error or "Failed to find artifact")
        
        # Return the artifact data (or None if not found)
        return ConvexResponse.success_response(wrapped.data)
        
    except Exception as e:
        logger.error(
            f"[WIDGET_ARTIFACTS] Failed to find artifact: {e}",
            exc_info=True
        )
        return ConvexResponse.error_response(str(e))


async def get_widget_artifacts(
    widget_id: str,
    user_id: str,
    limit: int = 10
) -> List[Dict[str, Any]]:
    """
    Get artifacts for a widget.
    
    Args:
        widget_id: Widget ID
        user_id: User ID for ownership verification
        limit: Maximum number of artifact outputs to return
    
    Returns:
        List of artifact output documents
    """
    try:
        response = await call_convex_api(
            path="api/widgetOutputs/query",
            method="POST",
            args={
                "userId": user_id,
                "filters": {"widgetId": widget_id},
                "limit": limit,
                "orderBy": {"field": "createdAt", "direction": "desc"}
            }
        )
        
        if isinstance(response, dict) and "data" in response:
            return response["data"]
        elif isinstance(response, list):
            return response
        else:
            logger.warning(f"[WIDGET_ARTIFACTS] Unexpected response format: {type(response)}")
            return []
        
    except Exception as e:
        logger.error(f"[WIDGET_ARTIFACTS] Failed to get artifacts: {e}", exc_info=True)
        return []


async def get_artifacts_by_execution(
    execution_id: str,
    user_id: str
) -> List[Dict[str, Any]]:
    """
    Get all artifacts from a single execution (grouped by outputId).
    
    Args:
        execution_id: Execution ID (outputId)
        user_id: User ID for ownership verification
    
    Returns:
        List of artifact output documents from this execution
    """
    try:
        response = await call_convex_api(
            path="api/widgetOutputs/query",
            method="POST",
            args={
                "userId": user_id,
                "filters": {"outputId": execution_id},
                "orderBy": {"field": "createdAt", "direction": "asc"}
            }
        )
        
        if isinstance(response, dict) and "data" in response:
            return response["data"]
        elif isinstance(response, list):
            return response
        else:
            logger.warning(f"[WIDGET_ARTIFACTS] Unexpected response format: {type(response)}")
            return []
        
    except Exception as e:
        logger.error(f"[WIDGET_ARTIFACTS] Failed to get execution artifacts: {e}", exc_info=True)
        return []


async def update_artifact_collaboration(
    artifact_id: str,
    widget_id: str,
    artifact_data: Dict[str, Any],
    user_id: str
) -> bool:
    """
    Update an existing artifact with new data from a collaborating widget.
    Appends widget_id to contributors array and increments version.
    
    Args:
        artifact_id: Artifact ID to update
        widget_id: Widget ID making the update
        artifact_data: New artifact data
        user_id: User ID for verification
    
    Returns:
        True if successful, False otherwise
    """
    try:
        response = await call_convex_api(
            path="api/widgetOutputs/updateCollaboration",
            method="POST",
            args={
                "artifactId": artifact_id,
                "widgetId": widget_id,
                "artifactData": artifact_data,
                "userId": user_id
            }
        )
        
        if isinstance(response, dict):
            return response.get("success", False)
        return False
        
    except Exception as e:
        logger.error(f"[WIDGET_ARTIFACTS] Failed to update artifact collaboration: {e}", exc_info=True)
        return False

