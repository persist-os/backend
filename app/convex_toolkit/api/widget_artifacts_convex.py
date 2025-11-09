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
) -> ConvexResponse[List[str]]:
    """
    Create multiple artifacts for a single widget execution.
    
    Uses the artifacts endpoints (not widgetOutputs).
    Each artifact is saved as a separate artifact document.
    
    Args:
        widget_id: Widget ID
        project_id: Project ID
        user_id: User ID
        artifacts: List of artifact dicts (each with artifact_type, artifact_schema, artifact_data, metadata)
        execution_id: Shared execution ID for all artifacts from this execution (legacy field, not stored)
    
    Returns:
        ConvexResponse containing list of created artifact IDs
    """
    try:
        if not artifacts:
            logger.warning(f"[WIDGET_ARTIFACTS] No artifacts to save for widget {widget_id}")
            return ConvexResponse(success=True, data=[])
        
        artifact_ids = []
        lock_service = get_artifact_lock_service()
        
        for artifact in artifacts:
            artifact_type = artifact["artifact_type"]
            
            # CRITICAL: Acquire lock before artifact operation
            async with lock_service.locked(project_id, artifact_type, retry=True):
                # Check if artifact of this type already exists for collaboration
                # Use find_artifact_by_project_and_type to get the actual Convex ID (_id)
                existing_artifact_result = await find_artifact_by_project_and_type(
                    project_id=project_id,
                    artifact_type=artifact_type,
                    user_id=user_id
                )
                
                existing_artifact = existing_artifact_result.data if existing_artifact_result.success else None
                existing_artifact_id = existing_artifact.get("_id") if existing_artifact else None
                
                # Check collaboration mode - update if artifact exists and collaboration is enabled
                collaboration_mode = artifact.get("collaboration_mode", "create")
                should_update = (
                    collaboration_mode == "update" and 
                    existing_artifact_id is not None
                )
                
                if should_update:
                    # Update existing artifact using its Convex ID (_id)
                    logger.info(
                        f"[WIDGET_ARTIFACTS] Updating existing artifact {existing_artifact_id} "
                        f"(locked) with widget {widget_id} as contributor"
                    )
                    
                    raw_response = await call_convex_api(
                        path=f"api/artifacts/{existing_artifact_id}",
                        method="PATCH",
                        args={
                            "data": artifact["artifact_data"],
                            "tags": artifact.get("tags"),
                            "updatedBy": widget_id,
                        }
                    )
                    
                    # Unwrap response
                    response = unwrap_convex_response(raw_response, context="update_artifact")
                    if response.success:
                        artifact_ids.append(existing_artifact_id)
                    else:
                        logger.error(f"[WIDGET_ARTIFACTS] Failed to update artifact {existing_artifact_id}: {response.error}")
                
                else:
                    # Create new artifact (first widget to create this type, or collaboration disabled)
                    logger.info(
                        f"[WIDGET_ARTIFACTS] Creating new artifact of type {artifact_type} "
                        f"(locked) by widget {widget_id}"
                    )
                    
                    create_data = {
                        "type": artifact["artifact_type"],
                        "title": artifact.get("title"),  # Include title if present
                        "dataModel": artifact["artifact_schema"],
                        "data": artifact["artifact_data"],
                        "tags": artifact.get("tags"),
                        "metadata": {
                            "version": artifact.get("version", 1),
                            "lastUpdatedBy": widget_id,
                        },
                        "projectId": project_id,
                        "widgetId": widget_id,
                        "userId": user_id,
                    }
                    
                    raw_response = await call_convex_api(
                        path="api/artifacts/create",
                        method="POST",
                        args=create_data
                    )
                    
                    # Unwrap response - response.data contains the Convex-generated artifact ID
                    response = unwrap_convex_response(raw_response, context="create_artifact")
                    if response.success and response.data:
                        artifact_ids.append(response.data)
                    else:
                        logger.error(f"[WIDGET_ARTIFACTS] Failed to create artifact: {response.error}")
            
            # Lock automatically released after 'with' block
        
        logger.info(f"[WIDGET_ARTIFACTS] ✅ Created/updated {len(artifact_ids)} artifacts for widget {widget_id}")
        return ConvexResponse(success=True, data=artifact_ids)
        
    except Exception as e:
        logger.error(f"[WIDGET_ARTIFACTS] Failed to save artifacts: {e}", exc_info=True)
        return ConvexResponse(success=False, error=f"Failed to save artifacts: {str(e)}")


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
        # Use artifacts query endpoint to find by project and type
        raw_response = await call_convex_api(
            path="api/artifacts/query",
            method="POST",
            args={
                "userId": user_id,
                "filters": {"projectId": project_id},
                "limit": 100,  # Get all artifacts for project
            }
        )
        
        # Unwrap the response properly
        wrapped = unwrap_convex_response(raw_response, context="find_artifact_by_project_and_type")
        
        if not wrapped.success:
            return ConvexResponse.error_response(wrapped.error or "Failed to find artifact")
        
        # Filter by artifact type from the results
        artifacts = wrapped.data if wrapped.data else []
        matching_artifact = None
        for artifact in artifacts:
            if artifact.get("type") == artifact_type:
                matching_artifact = artifact
                break
        
        # Return the artifact data (or None if not found)
        return ConvexResponse.success_response(matching_artifact)
        
    except Exception as e:
        logger.error(
            f"[WIDGET_ARTIFACTS] Failed to find artifact: {e}",
            exc_info=True
        )
        return ConvexResponse.error_response(str(e))


async def get_project_artifacts(
    project_id: str,
    user_id: str,
    limit: int = 100
) -> ConvexResponse[List[Dict[str, Any]]]:
    """
    Get all artifacts for a project.
    
    Used by widgets to become artifact-aware - see what's already been created.
    
    Args:
        project_id: Project ID
        user_id: User ID for ownership verification
        limit: Maximum number of artifacts to return (default 100)
    
    Returns:
        ConvexResponse containing list of artifact documents
    """
    try:
        # ✅ FIX: Use correct artifacts endpoint (widgetOutputs doesn't exist)
        response = await call_convex_api(
            path="api/artifacts/query",
            method="POST",
            args={
                "userId": user_id,
                "filters": {"projectId": project_id},
                "limit": limit,
                "orderBy": "desc"  # Just "asc" or "desc", not an object
            }
        )
        
        if isinstance(response, dict) and "data" in response:
            return ConvexResponse(success=True, data=response["data"])
        elif isinstance(response, list):
            return ConvexResponse(success=True, data=response)
        else:
            logger.warning(f"[WIDGET_ARTIFACTS] Unexpected response format: {type(response)}")
            return ConvexResponse(success=True, data=[])
        
    except Exception as e:
        logger.error(f"[WIDGET_ARTIFACTS] Failed to get project artifacts: {e}", exc_info=True)
        return ConvexResponse(success=False, error=str(e), data=[])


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
        # ✅ FIX: Use correct artifacts endpoint (widgetOutputs doesn't exist)
        response = await call_convex_api(
            path="api/artifacts/query",
            method="POST",
            args={
                "userId": user_id,
                "filters": {"widgetId": widget_id},
                "limit": limit,
                "orderBy": "desc"  # Just "asc" or "desc", not an object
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
    Get all artifacts from a single execution.
    
    DEPRECATED: Artifacts schema doesn't have outputId field.
    This function is kept for backward compatibility but returns empty list.
    Use get_widget_artifacts() or get_project_artifacts() instead.
    
    Args:
        execution_id: Execution ID (legacy outputId - not supported in artifacts schema)
        user_id: User ID for ownership verification
    
    Returns:
        Empty list (artifacts don't support execution grouping)
    """
    logger.warning(
        f"[WIDGET_ARTIFACTS] get_artifacts_by_execution called with execution_id={execution_id} - "
        f"artifacts schema doesn't support outputId. Use get_widget_artifacts() or get_project_artifacts() instead."
    )
    return []


async def save_artifacts_batch(
    artifacts: List[Dict[str, Any]],
    user_id: str,
    project_id: str
) -> ConvexResponse[List[str]]:
    """
    Save multiple artifacts in a single batch.
    
    Simplified version for artifact_executor_v2.
    Handles both create and update operations based on presence of _id field.
    Uses artifacts endpoints (not widgetOutputs).
    
    Args:
        artifacts: List of artifact dicts with type, dataModel, data, widgetId
        user_id: User ID
        project_id: Project ID
    
    Returns:
        ConvexResponse containing list of artifact IDs
    """
    try:
        if not artifacts:
            logger.warning(f"[SAVE_BATCH] No artifacts to save")
            return ConvexResponse(success=True, data=[])
        
        artifact_ids = []
        
        for artifact in artifacts:
            # Check if this is an update (has _id) or create
            artifact_id = artifact.get("_id")
            
            if artifact_id:
                # Update existing artifact using PATCH endpoint
                logger.info(f"[SAVE_BATCH] Updating artifact {artifact_id}")
                raw_response = await call_convex_api(
                    path=f"api/artifacts/{artifact_id}",
                    method="PATCH",
                    args={
                        "data": artifact.get("data") or artifact.get("artifactData"),
                        "tags": artifact.get("tags"),
                        "updatedBy": artifact.get("widgetId") or user_id,
                    }
                )
                
                response = unwrap_convex_response(raw_response, context="update_artifact_batch")
                if response.success:
                    artifact_ids.append(artifact_id)
                else:
                    logger.error(f"[SAVE_BATCH] Failed to update artifact {artifact_id}: {response.error}")
            else:
                # Create new artifact using POST endpoint
                logger.info(f"[SAVE_BATCH] Creating new artifact of type {artifact.get('type') or artifact.get('artifactType')}")
                
                create_data = {
                    "type": artifact.get("type") or artifact.get("artifactType"),
                    "title": artifact.get("title"),  # Include title if present
                    "dataModel": artifact.get("dataModel") or artifact.get("artifactSchema"),
                    "data": artifact.get("data") or artifact.get("artifactData"),
                    "tags": artifact.get("tags"),
                    "metadata": {
                        "version": artifact.get("metadata", {}).get("version", 1) if isinstance(artifact.get("metadata"), dict) else 1,
                        "lastUpdatedBy": artifact.get("widgetId") or user_id,
                    },
                    "projectId": project_id,
                    "widgetId": artifact.get("widgetId"),
                    "userId": user_id,
                }
                
                raw_response = await call_convex_api(
                    path="api/artifacts/create",
                    method="POST",
                    args=create_data
                )
                
                response = unwrap_convex_response(raw_response, context="create_artifact_batch")
                if response.success and response.data:
                    artifact_ids.append(response.data)
                else:
                    logger.error(f"[SAVE_BATCH] Failed to create artifact: {response.error}")
        
        logger.info(f"[SAVE_BATCH] Saved {len(artifact_ids)} artifacts")
        return ConvexResponse(success=True, data=artifact_ids)
        
    except Exception as e:
        logger.error(f"[SAVE_BATCH] Failed to save artifacts: {e}", exc_info=True)
        return ConvexResponse(success=False, error=str(e), data=[])


async def update_artifact_collaboration(
    artifact_id: str,
    widget_id: str,
    artifact_data: Dict[str, Any],
    user_id: str
) -> bool:
    """
    Update an existing artifact with new data from a collaborating widget.
    Uses artifacts PATCH endpoint (not widgetOutputs).
    
    DEPRECATED: Use artifacts_convex.update_artifact() instead for edit_source tracking.
    This function is kept for backward compatibility.
    
    Args:
        artifact_id: Artifact ID to update
        widget_id: Widget ID making the update
        artifact_data: New artifact data
        user_id: User ID for verification
    
    Returns:
        True if successful, False otherwise
    """
    try:
        # PHASE 2: Use enhanced update_artifact with edit_source tracking
        from app.convex_toolkit.api.artifacts_convex import update_artifact
        
        update_response = await update_artifact(
            artifact_id=artifact_id,
            data=artifact_data,
            updated_by=widget_id,
            edit_source="widget",  # Track that this is a widget edit
            expected_version=None  # No version check for backward compatibility
        )
        
        return update_response.success
        
    except Exception as e:
        logger.error(f"[WIDGET_ARTIFACTS] Failed to update artifact collaboration: {e}", exc_info=True)
        return False
