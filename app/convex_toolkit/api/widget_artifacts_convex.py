"""
Widget Artifacts Convex API

Multi-artifact persistence for widget executions.
Supports saving multiple artifacts per widget execution.
Includes distributed locking for artifact updates to prevent race conditions.
"""

from typing import Dict, Any, List
import logging

from .base import call_convex_api
from app.services.unified_artifact_service import get_unified_artifact_service
from app.models.artifacts import ArtifactCreate, ArtifactMetadataCreate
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
    
    Uses unified artifact service for all artifact operations.
    Maintains backward compatibility with existing function signature.
    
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
        
        unified_service = get_unified_artifact_service()
        artifact_ids = []
        artifacts_to_create = []
        
        # Process artifacts: separate into update and create operations
        for artifact in artifacts:
            # Handle both formats: artifact_type/artifact_data/artifact_schema OR type/data/dataModel
            artifact_type = artifact.get("artifact_type") or artifact.get("type")
            artifact_data = artifact.get("artifact_data") or artifact.get("data")
            artifact_schema = artifact.get("artifact_schema") or artifact.get("dataModel") or artifact.get("data_model", {})
            artifact_title = artifact.get("title")  # Title should be preserved
            
            # Log title extraction for debugging
            logger.debug(
                f"[WIDGET_ARTIFACTS] Processing artifact - type: {artifact_type}, "
                f"title: '{artifact_title}', "
                f"has_title: {artifact_title is not None and artifact_title != ''}"
            )
            
            if not artifact_type:
                logger.error(f"[WIDGET_ARTIFACTS] Artifact missing type field: {list(artifact.keys())}")
                continue
            
            collaboration_mode = artifact.get("collaboration_mode", "create")
            
            # Check if artifact of this type already exists for collaboration
            existing_artifact_result = await find_artifact_by_project_and_type(
                project_id=project_id,
                artifact_type=artifact_type,
                user_id=user_id
            )
            
            existing_artifact = existing_artifact_result.data if existing_artifact_result.success else None
            existing_artifact_id = existing_artifact.get("_id") if existing_artifact else None
            
            # Log decision-making process
            logger.info(
                f"[WIDGET_ARTIFACTS] Artifact decision for {artifact_type}: "
                f"collaboration_mode={collaboration_mode}, "
                f"existing_artifact_id={existing_artifact_id}, "
                f"should_update={collaboration_mode == 'update' and existing_artifact_id is not None}"
            )
            
            # Check if we should update existing artifact
            should_update = (
                collaboration_mode == "update" and 
                existing_artifact_id is not None
            )
            
            if should_update:
                # Update existing artifact using unified service (uses per-artifact locking internally)
                logger.info(
                    f"[WIDGET_ARTIFACTS] Updating existing artifact {existing_artifact_id} "
                    f"with widget {widget_id} as contributor"
                )
                
                update_response = await unified_service.update_artifact(
                    artifact_id=existing_artifact_id,
                    data=artifact_data,  # Use extracted artifact_data
                    tags=artifact.get("tags"),
                    updated_by=widget_id,
                    edit_source="widget",
                    expected_version=None  # No version check for backward compatibility
                )
                
                if update_response.get("success"):
                    artifact_ids.append(existing_artifact_id)
                else:
                    logger.error(f"[WIDGET_ARTIFACTS] Failed to update artifact {existing_artifact_id}: {update_response.get('error')}")
            else:
                # Create new artifact (convert dict to ArtifactCreate model)
                logger.info(
                    f"[WIDGET_ARTIFACTS] Creating new artifact {artifact_type} "
                    f"(collaboration_mode={collaboration_mode}, existing_artifact_id={existing_artifact_id})"
                )
                artifact_create = ArtifactCreate(
                    type=artifact_type,
                    title=artifact_title,  # Use extracted title
                    data_model=artifact_schema,
                    data=artifact_data,
                    tags=artifact.get("tags"),
                    metadata=ArtifactMetadataCreate(
                        last_updated_by=widget_id,
                        edit_source="widget"
                    ),
                    project_id=project_id,
                    widget_id=widget_id,
                    user_id=user_id
                )
                artifacts_to_create.append(artifact_create)
        
        # Create new artifacts in batch using unified service
        if artifacts_to_create:
            logger.info(
                f"[WIDGET_ARTIFACTS] Creating {len(artifacts_to_create)} new artifacts "
                f"for widget {widget_id}"
            )
            
            batch_response = await unified_service.create_artifacts_batch(
                artifacts=artifacts_to_create,
                edit_source="widget"
            )
            
            if batch_response.get("success") and batch_response.get("artifact_ids"):
                artifact_ids.extend(batch_response["artifact_ids"])
            else:
                logger.error(f"[WIDGET_ARTIFACTS] Failed to create artifacts batch: {batch_response.get('error')}")
        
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
        
        # 🔴 CRITICAL FIX (TASK 0.1): Use unwrap_convex_response to properly handle response
        # This ensures we always get a list, not a dict
        wrapped_response = unwrap_convex_response(response, context="get_project_artifacts")
        
        if wrapped_response.success and wrapped_response.data:
            # Ensure data is a list
            if isinstance(wrapped_response.data, list):
                return ConvexResponse(success=True, data=wrapped_response.data)
            elif isinstance(wrapped_response.data, dict):
                # If data is a dict, check if it has a "data" key with a list
                if "data" in wrapped_response.data and isinstance(wrapped_response.data["data"], list):
                    logger.warning(
                        f"[WIDGET_ARTIFACTS] Response data is dict with nested 'data' list. Extracting list."
                    )
                    return ConvexResponse(success=True, data=wrapped_response.data["data"])
                else:
                    logger.error(
                        f"[WIDGET_ARTIFACTS] Response data is dict but doesn't contain list. "
                        f"Dict keys: {list(wrapped_response.data.keys())}. Returning empty list."
                    )
                    return ConvexResponse(success=True, data=[])
            else:
                logger.warning(
                    f"[WIDGET_ARTIFACTS] Unexpected data type: {type(wrapped_response.data)}. Returning empty list."
                )
                return ConvexResponse(success=True, data=[])
        
        return ConvexResponse(success=wrapped_response.success, error=wrapped_response.error, data=[])
        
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
    Uses unified artifact service.
    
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
        
        unified_service = get_unified_artifact_service()
        artifact_ids = []
        artifacts_to_create = []
        
        # Separate artifacts into update and create operations
        for artifact in artifacts:
            artifact_id = artifact.get("_id")
            widget_id = artifact.get("widgetId")
            
            if artifact_id:
                # Update existing artifact using unified service
                logger.info(f"[SAVE_BATCH] Updating artifact {artifact_id}")
                
                update_response = await unified_service.update_artifact(
                    artifact_id=artifact_id,
                    data=artifact.get("data") or artifact.get("artifactData"),
                    tags=artifact.get("tags"),
                    updated_by=widget_id or user_id,
                    edit_source="widget",
                    expected_version=None
                )
                
                if update_response.get("success"):
                    artifact_ids.append(artifact_id)
                else:
                    logger.error(f"[SAVE_BATCH] Failed to update artifact {artifact_id}: {update_response.get('error')}")
            else:
                # Create new artifact (convert dict to ArtifactCreate model)
                artifact_type = artifact.get("type") or artifact.get("artifactType")
                artifact_data = artifact.get("data") or artifact.get("artifactData")
                artifact_data_model = artifact.get("dataModel") or artifact.get("artifactSchema")
                
                artifact_create = ArtifactCreate(
                    type=artifact_type,
                    title=artifact.get("title"),
                    data_model=artifact_data_model or {},
                    data=artifact_data or {},
                    tags=artifact.get("tags"),
                    metadata=ArtifactMetadataCreate(
                        last_updated_by=widget_id or user_id,
                        edit_source="widget"
                    ),
                    project_id=project_id,
                    widget_id=widget_id,
                    user_id=user_id
                )
                artifacts_to_create.append(artifact_create)
        
        # Create new artifacts in batch using unified service
        if artifacts_to_create:
            logger.info(f"[SAVE_BATCH] Creating {len(artifacts_to_create)} new artifacts")
            
            batch_response = await unified_service.create_artifacts_batch(
                artifacts=artifacts_to_create,
                edit_source="widget"
            )
            
            if batch_response.get("success") and batch_response.get("artifact_ids"):
                artifact_ids.extend(batch_response["artifact_ids"])
            else:
                logger.error(f"[SAVE_BATCH] Failed to create artifacts batch: {batch_response.get('error')}")
        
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
    
    DEPRECATED: Use unified_artifact_service.update_artifact() directly instead.
    This function is kept for backward compatibility.
    
    Args:
        artifact_id: Artifact ID to update
        widget_id: Widget ID making the update
        artifact_data: New artifact data
        user_id: User ID for verification (not used, kept for backward compatibility)
    
    Returns:
        True if successful, False otherwise
    """
    try:
        # Use unified service for consistent artifact operations
        unified_service = get_unified_artifact_service()
        
        update_response = await unified_service.update_artifact(
            artifact_id=artifact_id,
            data=artifact_data,
            updated_by=widget_id,
            edit_source="widget",  # Track that this is a widget edit
            expected_version=None,  # No version check for backward compatibility
            merge_strategy="overwrite"  # Default to overwrite for backward compatibility
        )
        
        return update_response.get("success", False)
        
    except Exception as e:
        logger.error(f"[WIDGET_ARTIFACTS] Failed to update artifact collaboration: {e}", exc_info=True)
        return False
