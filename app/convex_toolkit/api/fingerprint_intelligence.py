"""
Fingerprint Intelligence API
Fast queries for A2A coordination and decision-making

✅ FOLLOWS CONVEX_SAVE_ABSOLUTE_LAW.md:
- Uses .success, .data, .error attributes (NEVER .get())
- Uses call_convex_api from base module
"""
from typing import Dict, Any, List, Optional
from app.convex_toolkit.api.base import call_convex_api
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
        response = await call_convex_api(
            path="api/assignment-fingerprints/queryInsights",
            method="POST",
            args={
                "projectId": project_id,
                "userId": user_id,
                "category": category,
                "since": since,
                "minConfidence": min_confidence,
                "limit": limit,
            }
        )
        return response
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
        response = await call_convex_api(
            path="api/assignment-fingerprints/getCurrentPreferences",
            method="POST",
            args={"projectId": project_id, "userId": user_id}
        )
        
        # ✅ Use .success attribute (not .get())
        if response.success:
            return response.data
        
        logger.warning(f"get_current_preferences failed: {response.error}")
        return None
        
    except Exception as e:
        logger.error(f"get_current_preferences error: {e}", exc_info=True)
        return None

