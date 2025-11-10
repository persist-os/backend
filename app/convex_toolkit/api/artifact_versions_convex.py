"""
Artifact Versions Convex API Toolkit

CRITICAL: Follows CONVEX_SAVE_ABSOLUTE_LAW.md
- Returns ConvexResponse (never Dict)
- Uses .success, .data, .error attributes
- All camelCase aliases match TypeScript

Integration with convex/artifactVersionQueries.ts
"""

from typing import List, Dict, Any, Optional
import logging

from app.convex_toolkit.api.base import call_convex_api
from app.convex_toolkit.convex_response_handler import unwrap_convex_response
from app.convex_toolkit.models.base import ConvexResponse

logger = logging.getLogger(__name__)


async def get_artifact_versions(
    artifact_id: str,
    limit: int = 100
) -> ConvexResponse[List[Dict[str, Any]]]:
    """
    Get all versions for an artifact.
    
    Args:
        artifact_id: Artifact ID
        limit: Maximum number of versions to return (default 100)
    
    Returns:
        ConvexResponse containing list of version records
    
    Usage:
        response = await get_artifact_versions(artifact_id="xxx")
        if response.success:
            versions = response.data
    """
    try:
        response = await call_convex_api(
            path=f"api/artifacts/{artifact_id}/versions",
            method="GET",
            args={"limit": limit}
        )
        return unwrap_convex_response(response, context="get_artifact_versions")
    except Exception as e:
        logger.error(f"get_artifact_versions failed: {e}", exc_info=True)
        return ConvexResponse(success=False, error=str(e))


async def get_version_by_number(
    artifact_id: str,
    version_number: int
) -> ConvexResponse[Dict[str, Any]]:
    """
    Get specific version by number.
    
    Args:
        artifact_id: Artifact ID
        version_number: Version number (1, 2, 3...)
    
    Returns:
        ConvexResponse containing single version record
    
    Usage:
        response = await get_version_by_number(artifact_id="xxx", version_number=2)
        if response.success:
            version = response.data
    """
    try:
        response = await call_convex_api(
            path=f"api/artifacts/{artifact_id}/versions/{version_number}",
            method="GET"
        )
        return unwrap_convex_response(response, context="get_version_by_number")
    except Exception as e:
        logger.error(f"get_version_by_number failed: {e}", exc_info=True)
        return ConvexResponse(success=False, error=str(e))

