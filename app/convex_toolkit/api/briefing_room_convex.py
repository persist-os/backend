"""
Briefing Room Convex API - Python interface for publishing briefing events.

Allows backend Python code to publish events to the briefing room.
Follows schema-first architecture with proper response handling.
"""

import logging
from typing import Optional, Dict, Any, List

from app.convex_toolkit.api.base import call_convex_api
from app.convex_toolkit.convex_response_handler import unwrap_convex_response, unwrap_convex_id

logger = logging.getLogger(__name__)


async def publish_system_intelligence_briefing(
    user_id: str,
    alert_type: str,
    title: str,
    description: str,
    priority: str = "medium",
    metadata: Optional[Dict[str, Any]] = None,
) -> Optional[str]:
    """
    Publish a system intelligence briefing event.
    
    Args:
        user_id: User ID
        alert_type: Type of alert (e.g., "dam_threshold_reached", "pattern_detected")
        title: Briefing title
        description: Briefing description
        priority: Priority level ("critical", "high", "medium", "low")
        metadata: Additional metadata
    
    Returns:
        Event ID if successful, None otherwise
    """
    try:
        # Call Convex API using standard toolkit pattern
        raw_response = await call_convex_api(
            path="api/briefing/publishSystemIntelligence",
            method="POST",
            args={
                "userId": user_id,
                "alertType": alert_type,
                "title": title,
                "description": description,
                "priority": priority,
                "metadata": metadata or {},
            }
        )
        
        # Unwrap response using standard handler
        response = unwrap_convex_response(raw_response, context="publish_system_briefing")
        
        if not response.success:
            logger.error(
                f"❌ [BRIEFING_CONVEX] Failed to publish system briefing: "
                f"{response.error or response.message}"
            )
            return None
        
        event_id = unwrap_convex_id(response.data, context="briefing_event_id")
        logger.info(f"✅ [BRIEFING_CONVEX] Published system intelligence briefing {event_id} for user {user_id}")
        return event_id
        
    except Exception as e:
        logger.error(f"❌ [BRIEFING_CONVEX] Unexpected error: {e}", exc_info=True)
        return None


async def publish_crystal_formation_briefing(
    user_id: str,
    crystal_id: str,
    crystal_name: str,
    crystal_type: str,
    confidence_score: str,
    core_insight: str,
    shard_count: int,
) -> Optional[str]:
    """
    Publish a crystal formation briefing event.
    
    Args:
        user_id: User ID
        crystal_id: Crystal ID
        crystal_name: Crystal name
        crystal_type: Crystal type
        confidence_score: Confidence score
        core_insight: Core insight
        shard_count: Number of shards
    
    Returns:
        Event ID if successful, None otherwise
    """
    try:
        # Call Convex API using standard toolkit pattern
        raw_response = await call_convex_api(
            path="api/briefing/publishCrystalFormation",
            method="POST",
            args={
                "userId": user_id,
                "crystalId": crystal_id,
                "crystalName": crystal_name,
                "crystalType": crystal_type,
                "confidenceScore": confidence_score,
                "coreInsight": core_insight,
                "shardCount": shard_count,
            }
        )
        
        # Unwrap response using standard handler
        response = unwrap_convex_response(raw_response, context="publish_crystal_briefing")
        
        if not response.success:
            logger.error(
                f"❌ [BRIEFING_CONVEX] Failed to publish crystal briefing: "
                f"{response.error or response.message}"
            )
            return None
        
        event_id = unwrap_convex_id(response.data, context="briefing_event_id")
        logger.info(f"✅ [BRIEFING_CONVEX] Published crystal formation briefing {event_id} for user {user_id}")
        return event_id
        
    except Exception as e:
        logger.error(f"❌ [BRIEFING_CONVEX] Unexpected error: {e}", exc_info=True)
        return None


async def publish_widget_completion_briefing(
    user_id: str,
    widget_id: str,
    widget_title: str,
    widget_type: str,
    completed_at: int,
    summary: str,
    project_id: Optional[str] = None,
) -> Optional[str]:
    """
    Publish a widget completion briefing event.
    
    Args:
        user_id: User ID
        widget_id: Widget ID
        widget_title: Widget title
        widget_type: Widget type
        completed_at: Completion timestamp
        summary: Completion summary
        project_id: Optional project ID
    
    Returns:
        Event ID if successful, None otherwise
    """
    try:
        # Call Convex API using standard toolkit pattern
        raw_response = await call_convex_api(
            path="api/briefing/publishWidgetCompletion",
            method="POST",
            args={
                "userId": user_id,
                "widgetId": widget_id,
                "widgetTitle": widget_title,
                "widgetType": widget_type,
                "completedAt": completed_at,
                "summary": summary,
                "projectId": project_id,
            }
        )
        
        # Unwrap response using standard handler
        response = unwrap_convex_response(raw_response, context="publish_widget_briefing")
        
        # Add detailed logging of the response
        logger.info(f"[BRIEFING_CONVEX] Raw response type: {type(raw_response).__name__}")
        logger.info(f"[BRIEFING_CONVEX] Raw response content: {raw_response}")
        logger.info(f"[BRIEFING_CONVEX] Unwrapped response: {response}")
        
        if not response.success:
            logger.error(
                f"❌ [BRIEFING_CONVEX] Failed to publish widget briefing: "
                f"{response.error or response.message}"
            )
            return None
        
        # Log the data we're about to unwrap
        logger.info(f"[BRIEFING_CONVEX] Response data type: {type(response.data).__name__ if response.data is not None else 'None'}")
        logger.info(f"[BRIEFING_CONVEX] Response data content: {response.data}")
        
        event_id = unwrap_convex_id(response.data, context="briefing_event_id")
        logger.info(f"[BRIEFING_CONVEX] Extracted event_id: {event_id}")
        logger.info(f"✅ [BRIEFING_CONVEX] Published widget completion briefing {event_id} for user {user_id}")
        return event_id
        
    except Exception as e:
        logger.error(f"❌ [BRIEFING_CONVEX] Unexpected error: {e}", exc_info=True)
        return None

