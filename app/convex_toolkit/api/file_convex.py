"""
File Convex API Toolkit

Toolkit functions for accessing files via Convex HTTP API.
Follows Pattern 2 (Backend-to-Convex Bridge) - mirrors Convex HTTP paths exactly.
"""

import logging
from typing import List, Dict, Any
from .base import call_convex_api
from app.convex_toolkit.convex_response_handler import unwrap_convex_response
from app.convex_toolkit.models.base import ConvexResponse

logger = logging.getLogger(__name__)


async def get_project_files(project_id: str, user_id: str) -> ConvexResponse[List[Dict[str, Any]]]:
    """
    Get files attached to a project.
    
    Args:
        project_id: Project ID (Convex ID)
        user_id: User ID (for authorization)
    
    Returns:
        ConvexResponse with list of file dictionaries
    
    Pattern: Pattern 2 (Backend-to-Convex Bridge) - mirrors Convex HTTP path exactly
    """
    try:
        response = await call_convex_api(
            path="api/files/getProjectFiles",
            method="POST",
            args={"projectId": project_id, "userId": user_id}
        )
        return unwrap_convex_response(response, context="get_project_files")
    except Exception as e:
        logger.error(f"[FILE_CONVEX] get_project_files failed: {e}", exc_info=True)
        return ConvexResponse(success=False, error=str(e))

