"""
Artifacts Convex API Toolkit

CRITICAL: Follows CONVEX_SAVE_ABSOLUTE_LAW.md
- Returns ConvexResponse (never Dict)
- Uses .success, .data, .error attributes
- Create models exclude auto-generated fields
- All camelCase aliases match TypeScript

Integration with convex/artifactMutations.ts and artifactQueries.ts
"""

from typing import List, Dict, Any, Optional
import logging

from app.convex_toolkit.api.base import call_convex_api
from app.convex_toolkit.convex_response_handler import unwrap_convex_response
from app.convex_toolkit.models.base import ConvexResponse
from app.models.artifacts import ArtifactCreate, Artifact

logger = logging.getLogger(__name__)


async def create_artifact(artifact: ArtifactCreate) -> ConvexResponse[str]:
    """
    Create new artifact in Convex.
    
    Args:
        artifact: ArtifactCreate model (excludes auto-generated fields)
    
    Returns:
        ConvexResponse with artifact ID
    
    Usage:
        artifact = ArtifactCreate(
            type="structured_list",
            data_model={"layout": "table", "fields": [...]},
            data=[...],
            tags=["important"],
            metadata=ArtifactMetadataCreate(last_updated_by=widget_id),
            project_id=project_id,
            widget_id=widget_id,
            user_id=user_id
        )
        response = await create_artifact(artifact)
        if response.success:
            artifact_id = response.data
    """
    try:
        # Serialize with camelCase aliases
        args = artifact.model_dump(by_alias=True, exclude_none=True)
        
        response = await call_convex_api(
            path="api/artifacts/create",
            method="POST",
            args=args
        )
        
        return unwrap_convex_response(response, context="create_artifact")
        
    except Exception as e:
        logger.error(f"create_artifact failed: {e}", exc_info=True)
        return ConvexResponse(success=False, error=f"Failed to create artifact: {str(e)}")


async def update_artifact(
    artifact_id: str,
    data: Optional[Any] = None,
    data_model: Optional[Any] = None,  # ✅ NEW: Allow dataModel updates
    tags: Optional[List[str]] = None,
    updated_by: str = "",
    edit_source: Optional[str] = "widget",
    expected_version: Optional[int] = None,
    skip_version: Optional[bool] = False  # Skip version creation (e.g., for sends, not content edits)
) -> ConvexResponse[bool]:
    """
    Update artifact data and/or tags with edit source tracking and conflict resolution.
    
    Args:
        artifact_id: Convex artifact ID
        data: Optional new data
        data_model: Optional new dataModel structure
        tags: Optional new tags
        updated_by: Widget/user ID making update
        edit_source: Edit source ("widget" or "user") - defaults to "widget"
        expected_version: Optional expected version for optimistic concurrency control
    
    Returns:
        ConvexResponse with success boolean
    """
    try:
        args = {
            "artifactId": artifact_id,
            "updatedBy": updated_by,
            "editSource": edit_source or "widget"
        }
        
        if data is not None:
            args["data"] = data
        
        if data_model is not None:  # ✅ NEW: Include dataModel if provided
            args["dataModel"] = data_model
        
        if tags is not None:
            args["tags"] = tags
        
        if expected_version is not None:
            args["expectedVersion"] = expected_version
        
        if skip_version:
            args["skipVersion"] = True
        
        response = await call_convex_api(
            path=f"api/artifacts/{artifact_id}",
            method="PATCH",
            args=args
        )
        
        return unwrap_convex_response(response, context="update_artifact")
        
    except Exception as e:
        logger.error(f"update_artifact failed: {e}", exc_info=True)
        # Check if error is version conflict
        if "Version mismatch" in str(e):
            return ConvexResponse(success=False, error="VERSION_CONFLICT", data={"error": str(e)})
        return ConvexResponse(success=False, error=f"Failed to update artifact: {str(e)}")


async def delete_artifact(artifact_id: str) -> ConvexResponse[bool]:
    """
    Delete artifact.
    
    Args:
        artifact_id: Convex artifact ID
    
    Returns:
        ConvexResponse with success boolean
    """
    try:
        response = await call_convex_api(
            path=f"api/artifacts/{artifact_id}",
            method="DELETE",
            args={"artifactId": artifact_id}
        )
        
        return unwrap_convex_response(response, context="delete_artifact")
        
    except Exception as e:
        logger.error(f"delete_artifact failed: {e}", exc_info=True)
        return ConvexResponse(success=False, error=f"Failed to delete artifact: {str(e)}")


async def get_project_artifacts(project_id: str) -> ConvexResponse[List[Dict[str, Any]]]:
    """
    Get all artifacts for a project.
    
    Args:
        project_id: Convex project ID
    
    Returns:
        ConvexResponse with list of artifacts
    """
    try:
        response = await call_convex_api(
            path=f"api/artifacts/project/{project_id}",
            method="GET",
            args={}
        )
        
        return unwrap_convex_response(response, context="get_project_artifacts")
        
    except Exception as e:
        logger.error(f"get_project_artifacts failed: {e}", exc_info=True)
        return ConvexResponse(success=False, error=f"Failed to get project artifacts: {str(e)}")


async def get_widget_artifacts(widget_id: str) -> ConvexResponse[List[Dict[str, Any]]]:
    """
    Get all artifacts for a widget/family.
    
    Args:
        widget_id: Convex widget ID
    
    Returns:
        ConvexResponse with list of artifacts
    """
    try:
        response = await call_convex_api(
            path=f"api/artifacts/widget/{widget_id}",
            method="GET",
            args={}
        )
        
        return unwrap_convex_response(response, context="get_widget_artifacts")
        
    except Exception as e:
        logger.error(f"get_widget_artifacts failed: {e}", exc_info=True)
        return ConvexResponse(success=False, error=f"Failed to get widget artifacts: {str(e)}")


async def get_artifact_by_id(artifact_id: str, user_id: str) -> ConvexResponse[Dict[str, Any]]:
    """
    Get a single artifact by ID.
    
    Args:
        artifact_id: Convex artifact ID
        user_id: User ID (required for Convex endpoint)
    
    Returns:
        ConvexResponse with artifact data
    """
    try:
        # Use direct GET endpoint for artifact by ID
        # Convex endpoint requires userId as query parameter
        response = await call_convex_api(
            path=f"api/artifacts/{artifact_id}",
            method="GET",
            args={"userId": user_id}
        )
        
        return unwrap_convex_response(response, context="get_artifact_by_id")
        
    except Exception as e:
        logger.error(f"get_artifact_by_id failed: {e}", exc_info=True)
        return ConvexResponse(success=False, error=f"Failed to get artifact: {str(e)}")


async def query_artifacts_by_fingerprint(
    fingerprint: str,
    artifact_type: str,
    project_id: str,
    user_id: str
) -> ConvexResponse[List[Dict[str, Any]]]:
    """
    Query artifacts by fingerprint (PHASE 2: Deduplication).
    
    Finds existing artifacts with same content fingerprint for duplicate detection.
    
    Args:
        fingerprint: Content fingerprint (hash of artifact data + type)
        artifact_type: Artifact type identifier
        project_id: Project ID for deduplication scope
        user_id: User ID (required for access control)
    
    Returns:
        ConvexResponse with list of matching artifacts
    """
    try:
        response = await call_convex_api(
            path="api/artifacts/queryByFingerprint",
            method="POST",
            args={
                "fingerprint": fingerprint,
                "artifactType": artifact_type,
                "projectId": project_id,
                "userId": user_id
            }
        )
        
        return unwrap_convex_response(response, context="query_artifacts_by_fingerprint")
        
    except Exception as e:
        logger.error(f"query_artifacts_by_fingerprint failed: {e}", exc_info=True)
        return ConvexResponse(success=False, error=f"Failed to query artifacts by fingerprint: {str(e)}")


async def create_artifacts_batch(artifacts: List[ArtifactCreate]) -> ConvexResponse[List[str]]:
    """
    Create multiple artifacts in batch.
    
    Args:
        artifacts: List of ArtifactCreate models
    
    Returns:
        ConvexResponse with list of artifact IDs
    
    Usage:
        artifacts = [
            StructuredListArtifactCreate(...),
            ReportArtifactCreate(...),
        ]
        response = await create_artifacts_batch(artifacts)
        if response.success:
            artifact_ids = response.data
    """
    try:
        # Serialize all artifacts with camelCase
        artifacts_data = [a.model_dump(by_alias=True, exclude_none=True) for a in artifacts]
        
        response = await call_convex_api(
            path="api/artifacts/batch",
            method="POST",
            args={"artifacts": artifacts_data}
        )
        
        return unwrap_convex_response(response, context="create_artifacts_batch")
        
    except Exception as e:
        logger.error(f"create_artifacts_batch failed: {e}", exc_info=True)
        return ConvexResponse(success=False, error=f"Failed to create artifacts batch: {str(e)}")

