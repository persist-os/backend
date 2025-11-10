"""
Fingerprint Intelligence API
Fast queries for A2A coordination and decision-making

✅ FOLLOWS CONVEX_SAVE_ABSOLUTE_LAW.md:
- Uses .success, .data, .error attributes (NEVER .get())
- Uses call_convex_api + unwrap_convex_response pattern
"""
from typing import Dict, Any, List, Optional
from app.convex_toolkit.api.base import call_convex_api
from app.convex_toolkit.convex_response_handler import unwrap_convex_response
from app.convex_toolkit.models.base import ConvexResponse

import logging

logger = logging.getLogger(__name__)


async def query_insights(
    project_id: str,
    user_id: str,
    category: Optional[str] = None,
    since: Optional[int] = None,
    min_confidence: Optional[float] = None,
    limit: Optional[int] = None
) -> ConvexResponse[List[Dict[str, Any]]]:
    """
    Query fingerprint insights with filters.
    
    Args:
        project_id: Project ID
        user_id: User ID (required for security)
        category: Filter by category ("goals", "timeline", etc.)
        since: Filter by timestamp (Unix ms)
        min_confidence: Minimum confidence score (0-1)
        limit: Max results
    
    Returns:
        ConvexResponse with list of insight objects with full history
    """
    try:
        # Build args, excluding None values to avoid Convex validation errors
        args = {
            "projectId": project_id,
            "userId": user_id,
        }
        
        # Only include optional params if they're not None
        if category is not None:
            args["category"] = category
        if since is not None:
            args["since"] = since
        if min_confidence is not None:
            args["minConfidence"] = min_confidence
        if limit is not None:
            args["limit"] = limit
        
        response = await call_convex_api(
            path="api/assignment-fingerprints/queryInsights",
            method="POST",
            args=args
        )
        return unwrap_convex_response(response, context="query_insights")
    except Exception as e:
        logger.error(f"query_insights failed: {e}", exc_info=True)
        return ConvexResponse(success=False, error=str(e))


async def get_current_preferences(
    project_id: str,
    user_id: str
) -> Optional[Dict[str, Any]]:
    """
    Fast query for current project preferences (<10ms).
    Optimized for A2A coordination.
    
    Args:
        project_id: Project ID
        user_id: User ID (required for security)
    
    Returns:
        {
            "currentGoals": [...],
            "currentConstraints": [...],
            "currentTimeline": "...",
            "widgetPreferences": {...},
            "totalInsights": 42,
            "lastEvolution": 1730750000000
        }
        or None if not found
    """
    try:
        raw_response = await call_convex_api(
            path="api/assignment-fingerprints/getCurrentPreferences",
            method="POST",
            args={"projectId": project_id, "userId": user_id}
        )
        
        # ✅ Unwrap response to ConvexResponse object
        response = unwrap_convex_response(raw_response, context="get_current_preferences")
        
        # ✅ Now use .success attribute (not .get())
        if response.success:
            return response.data
        
        logger.warning(f"get_current_preferences failed: {response.error}")
        return None
        
    except Exception as e:
        logger.error(f"get_current_preferences error: {e}", exc_info=True)
        return None

