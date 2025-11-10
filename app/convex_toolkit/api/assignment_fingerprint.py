"""
Assignment Fingerprint Convex API Toolkit

Python wrapper for Convex assignment fingerprint operations.
Following Pattern 2 (Backend-to-Convex Bridge) from patterns.md

✅ FOLLOWS CONVEX_SAVE_ABSOLUTE_LAW.md:
- ALL functions return ConvexResponse
- Use .success, .data, .error attributes (NEVER .get())
- Use call_convex_api() + unwrap_convex_response() pattern
"""

from typing import Dict, Any, Optional
from app.convex_toolkit.api.base import call_convex_api
from app.convex_toolkit.convex_response_handler import unwrap_convex_response
from app.convex_toolkit.models.base import ConvexResponse
import logging

logger = logging.getLogger(__name__)


async def create_assignment_fingerprint(
    project_id: str,
    user_id: str,
    data: Dict[str, Any]
) -> ConvexResponse[str]:
    """
    Create a new assignment fingerprint.
    
    ✅ SECURITY: Requires userId for ownership validation
    
    Args:
        project_id: Project ID
        user_id: User ID (required for ownership validation)
        data: Fingerprint data (goals, constraints, artifactsNeeded, etc.)
    
    Returns:
        ConvexResponse with fingerprint ID on success
    """
    try:
        response = await call_convex_api(
            path="api/assignment-fingerprints/mutate",
            method="POST",
            args={
                "operation": "create",
                "projectId": project_id,
                "userId": user_id,  # ✅ SECURITY: Pass userId for validation
                "createData": {
                    "projectId": project_id,
                    "userId": user_id,
                    "messageCount": data.get("messageCount", 0),
                    **{k: v for k, v in data.items() if k not in ["projectId", "userId", "messageCount"]}
                }
            }
        )
        return unwrap_convex_response(response, context="create_assignment_fingerprint")
    except Exception as e:
        logger.error(f"create_assignment_fingerprint failed: {e}", exc_info=True)
        return ConvexResponse(success=False, error=f"Failed to create: {str(e)}")


async def update_assignment_fingerprint(
    project_id: str,
    user_id: str,
    updates: Dict[str, Any]
) -> ConvexResponse[str]:
    """
    Update an existing assignment fingerprint.
    
    Merges provided fields with existing fingerprint data.
    
    ✅ SECURITY: Requires userId for ownership validation
    
    Args:
        project_id: Project ID
        user_id: User ID (required for ownership validation)
        updates: Fields to update (goals, constraints, artifactsNeeded, etc.)
    
    Returns:
        ConvexResponse with fingerprint ID on success
    """
    try:
        response = await call_convex_api(
            path="api/assignment-fingerprints/mutate",
            method="POST",
            args={
                "operation": "update",
                "projectId": project_id,
                "userId": user_id,  # ✅ SECURITY: Pass userId for validation
                "updateData": updates
            }
        )
        return unwrap_convex_response(response, context="update_assignment_fingerprint")
    except Exception as e:
        logger.error(f"update_assignment_fingerprint failed: {e}", exc_info=True)
        return ConvexResponse(success=False, error=f"Failed to update: {str(e)}")


async def get_assignment_fingerprint(
    project_id: str,
    user_id: str
) -> ConvexResponse[Dict[str, Any]]:
    """
    Get assignment fingerprint by project ID.
    
    ✅ SECURITY: Requires userId for ownership validation
    ✅ FOLLOWS CONVEX_SAVE_ABSOLUTE_LAW: Returns ConvexResponse with .success, .data, .error
    
    Args:
        project_id: Project ID
        user_id: User ID (required for ownership validation)
    
    Returns:
        ConvexResponse with fingerprint dict in .data on success
    """
    try:
        response = await call_convex_api(
            path="api/assignment-fingerprints/getByProject",
            method="POST",
            args={
                "projectId": project_id,
                "userId": user_id
            }
        )
        
        # ✅ Unwrap response to ConvexResponse object
        return unwrap_convex_response(response, context="get_assignment_fingerprint")
        
    except Exception as e:
        logger.error(f"get_assignment_fingerprint failed: {e}", exc_info=True)
        return ConvexResponse(success=False, error=f"Failed to get: {str(e)}")

