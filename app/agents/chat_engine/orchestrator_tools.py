"""
Orchestrator Tools - Widget management for background chat orchestration.

Follows Echo's context-enriched widget style from Track 2.
Orchestrator has exactly 2 tools:
1. create_widget - Create new widget families with missions
2. trigger_widget_update - Notify existing widgets of relevant content
"""
from typing import List, Optional, Dict, Any
from agno.tools import tool
import logging

logger = logging.getLogger(__name__)


@tool
async def create_widget(
    mission: str,
    capabilities: List[str],
    initial_config: Optional[Dict[str, Any]] = None
) -> Dict[str, Any]:
    """
    Create a new widget family for the project.
    
    Widgets are agent families - mission defines what they do.
    They work autonomously using context (fingerprint, cognitive fields, semantic search).
    They can create artifacts: timeline, tracker, report, analysis, summary, structured_list.
    
    Args:
        mission: Clear mission statement (e.g. "Track character development across chapters")
        capabilities: List of capabilities (e.g. ["timeline", "analysis"])
        initial_config: Optional initial configuration
    
    Returns:
        dict: {
            "success": bool - Whether widget was created successfully
            "widget_id": str - ID of created widget (None on failure)
            "error": str - Error message if failed (None on success)
        }
    
    Examples:
        - mission="Track timeline of events and chronology"
          capabilities=["timeline", "analysis"]
          
        - mission="Analyze character arcs and development"
          capabilities=["analysis", "structured_list"]
          
        - mission="Monitor project progress and milestones"
          capabilities=["tracker", "report"]
    """
    try:
        from app.convex_toolkit.api.projects import get_project_by_id
        from app.convex_toolkit.api.project_fingerprint import get_fingerprint_by_project
        from app.agents.project_widgets.runner import generate_single_widget_family
        from agno.tools.decorators import get_current_context
        
        # Get conversation_id from tool context (injected by agent framework)
        tool_context = get_current_context()
        conversation_id = tool_context.get("conversation_id")
        
        if not conversation_id:
            logger.error("[Orchestrator Tool] No conversation_id in context")
            return {
                "success": False,
                "widget_id": None,
                "error": "Missing conversation_id in context"
            }
        
        # Get conversation to extract project_id and user_id
        from app.convex_toolkit.api.chat_convex import get_conversation_by_id
        # We need user_id to query, but we can get it from context
        user_id = tool_context.get("user_id")
        if not user_id:
            logger.error("[Orchestrator Tool] No user_id in context")
            return {
                "success": False,
                "widget_id": None,
                "error": "Missing user_id in context"
            }
        
        conv_result = await get_conversation_by_id(user_id, conversation_id)
        if not conv_result.get("success"):
            return {
                "success": False,
                "widget_id": None,
                "error": f"Failed to get conversation: {conv_result.get('error')}"
            }
        
        conversation = conv_result.get("conversation", {})
        project_id = conversation.get("projectId")
        
        if not project_id:
            return {
                "success": False,
                "widget_id": None,
                "error": "Conversation not linked to project"
            }
        
        logger.info(
            f"[Orchestrator Tool] Creating widget | "
            f"mission: {mission[:50]}... | "
            f"capabilities: {capabilities} | "
            f"project: {project_id}"
        )
        
        # Get project fingerprint for context (optional - widget can work without it)
        fingerprint_response = await get_fingerprint_by_project(project_id)
        project_fingerprint = {}
        fingerprint_id = None
        
        if fingerprint_response and fingerprint_response.get("data"):
            fingerprint_data = fingerprint_response["data"]
            fingerprint_id = fingerprint_data.get("_id")
            project_fingerprint = fingerprint_data.get("fingerprint", {})
            logger.info(
                f"[Orchestrator Tool] Using project fingerprint (id: {fingerprint_id}) | "
                f"goals: {len(project_fingerprint.get('goals', []))}, "
                f"constraints: {len(project_fingerprint.get('constraints', []))}"
            )
        else:
            logger.warning(
                f"[Orchestrator Tool] No fingerprint found for project {project_id} - "
                f"proceeding with empty fingerprint (widget will work with available context)"
            )
        
        # Map capabilities to widget_type (use first capability as primary type)
        # If capabilities include "tracker", use "task_tracker", else use first capability
        widget_type = "task_tracker" if "tracker" in capabilities else (capabilities[0] if capabilities else "analysis")
        
        # Build widget need assessment
        widget_need = {
            "widget_type": widget_type,
            "priority": "high",  # Orchestrator-requested widgets are high priority
            "rationale": mission,
            "capabilities": capabilities,
            "config": initial_config or {}
        }
        
        # Generate single widget
        logger.info(f"[Orchestrator Tool] Generating {widget_type} widget...")
        result = await generate_single_widget_family(
            widget_need=widget_need,
            project_fingerprint=project_fingerprint,
            project_id=project_id,
            fingerprint_id=fingerprint_id,
            user_id=user_id
        )
        
        if result.success:
            widgets_id = result.widgets_id
            logger.info(
                f"[Orchestrator Tool] ✅ Created widget {widgets_id} | "
                f"type: {widget_type} | mission: {mission[:50]}..."
            )
            return {
                "success": True,
                "widget_id": widgets_id,
                "error": None
            }
        else:
            logger.error(f"[Orchestrator Tool] Widget creation failed: {result.error}")
            return {
                "success": False,
                "widget_id": None,
                "error": result.error
            }
        
    except Exception as e:
        logger.error(f"[Orchestrator Tool] Failed to create widget: {e}", exc_info=True)
        return {
            "success": False,
            "widget_id": None,
            "error": str(e)
        }


@tool
async def trigger_widget_update(
    widget_id: str,
    reason: Optional[str] = None
) -> bool:
    """
    Trigger an existing widget to check for updates.
    
    Widget decides if update is warranted using Echo's context-enriched monitoring.
    Widget will use semantic search, fingerprint, and cognitive fields to decide.
    
    Args:
        widget_id: ID of widget to trigger
        reason: Optional reason for trigger (for logging and context)
    
    Returns:
        success: True if trigger sent successfully
    
    Examples:
        - trigger_widget_update(
            widget_id="widget_123",
            reason="User discussed new character development"
          )
          
        - trigger_widget_update(
            widget_id="widget_456",
            reason="Timeline event mentioned in conversation"
          )
    """
    try:
        from app.background_jobs.types.job_types import JobType, WidgetExecutionPayload
        from app.background_jobs.job_trigger import trigger_background_job
        from agno.tools.decorators import get_current_context
        from app.convex_toolkit.api.chat_convex import get_conversation_by_id
        
        # Get conversation_id from tool context
        tool_context = get_current_context()
        conversation_id = tool_context.get("conversation_id")
        user_id = tool_context.get("user_id")
        
        if not conversation_id or not user_id:
            logger.error("[Orchestrator Tool] Missing conversation_id or user_id in context")
            return False
        
        # Get project_id from conversation
        conv_result = await get_conversation_by_id(user_id, conversation_id)
        if not conv_result.get("success"):
            logger.error(f"[Orchestrator Tool] Failed to get conversation: {conv_result.get('error')}")
            return False
        
        project_id = conv_result.get("conversation", {}).get("projectId")
        if not project_id:
            logger.error("[Orchestrator Tool] Conversation not linked to project")
            return False
        
        payload = WidgetExecutionPayload(
            widget_id=widget_id,
            project_id=project_id,
            user_id=user_id,
            scheduled=False,
            execution_prompt=f"Orchestrator trigger: {reason or 'Check for updates'}",
            metadata={"trigger_source": "orchestrator", "trigger_reason": reason}
        )
        
        job_id = await trigger_background_job(
            job_type=JobType.WIDGET_EXECUTION,
            user_id=user_id,
            payload=payload.__dict__,
            priority="normal"
        )
        
        if job_id:
            logger.info(
                f"[Orchestrator Tool] Triggered widget {widget_id} as job {job_id} | "
                f"reason: {reason}"
            )
            return True
        else:
            logger.warning(f"[Orchestrator Tool] Failed to queue widget {widget_id}")
            return False
        
    except Exception as e:
        logger.error(f"[Orchestrator Tool] Failed to trigger widget: {e}", exc_info=True)
        # Silent failure
        return False

