"""
A2A (Agent-to-Agent) Notes Convex API

Simple storage for agent network communication.
Agents can store and retrieve A2A notes from the shared context.
"""
from typing import Dict, Any, Optional
from app.convex_toolkit.api.base import call_convex_api
from app.convex_toolkit.convex_response_handler import unwrap_convex_response, StandardConvexResponse
import logging

logger = logging.getLogger(__name__)


async def store_a2a_note(
    agent_id: str,
    report: Dict[str, Any],
    conversation_id: Optional[str] = None,
    project_id: Optional[str] = None
) -> StandardConvexResponse:
    """
    Store A2A note for agent network.
    
    Args:
        agent_id: Agent that created the note (chat, orchestrator, nexus, etc.)
        report: Note content (structured dict)
        conversation_id: Optional conversation context
        project_id: Optional project context
    
    Returns:
        StandardConvexResponse with note_id
    """
    try:
        # Build args dict - only include optional fields if they're not None (Pattern 2: Backend-to-Convex Bridge)
        args: Dict[str, Any] = {
            "agentId": agent_id,
            "report": report
        }
        
        if conversation_id is not None:
            args["conversationId"] = conversation_id
        if project_id is not None:
            args["projectId"] = project_id
        
        response = await call_convex_api(
            path="api/a2a/store",
            method="POST",
            args=args
        )
        
        return unwrap_convex_response(response, context="store_a2a_note")
        
    except Exception as e:
        logger.error(f"[A2A] Failed to store note: {e}", exc_info=True)
        return StandardConvexResponse(success=False, error=str(e))


async def get_latest_a2a_notes(
    conversation_id: Optional[str] = None,
    project_id: Optional[str] = None,
    limit: int = 5
) -> StandardConvexResponse:
    """
    Get latest A2A notes for context.
    
    Args:
        conversation_id: Optional conversation filter
        project_id: Optional project filter
        limit: Max notes to return
    
    Returns:
        StandardConvexResponse with list of notes
    """
    try:
        # Build args dict - only include fields if they're not None (Pattern 2: Backend-to-Convex Bridge)
        args: Dict[str, Any] = {
            "limit": limit
        }
        
        if conversation_id is not None:
            args["conversationId"] = conversation_id
        if project_id is not None:
            args["projectId"] = project_id
        
        response = await call_convex_api(
            path="api/a2a/latest",
            method="POST",
            args=args
        )
        
        return unwrap_convex_response(response, context="get_latest_a2a_notes")
        
    except Exception as e:
        logger.error(f"[A2A] Failed to get notes: {e}", exc_info=True)
        return StandardConvexResponse(success=False, error=str(e))

