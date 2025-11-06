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
    project_id: str,
    user_id: str,
    initial_config: Optional[Dict[str, Any]] = None
) -> str:
    """
    Create a new widget family for the project.
    
    Widgets are agent families - mission defines what they do.
    They work autonomously using context (fingerprint, cognitive fields, semantic search).
    They can create artifacts: timeline, tracker, report, analysis, summary, structured_list.
    
    Args:
        mission: Clear mission statement (e.g. "Track character development across chapters")
        capabilities: List of capabilities (e.g. ["timeline", "analysis"])
        project_id: Get this from the CONTEXT (context["project_id"])
        user_id: Get this from the CONTEXT (context["user_id"])
        initial_config: Optional initial configuration
    
    Returns:
        widget_id: ID of created widget, or empty string on failure
    
    IMPORTANT: Extract project_id and user_id from the enriched CONTEXT provided in your input.
    They are available as context["project_id"] and context["user_id"].
    
    Examples:
        - mission="Track timeline of events and chronology"
          capabilities=["timeline", "analysis"]
          project_id=context["project_id"]
          user_id=context["user_id"]
          
        - mission="Analyze character arcs and development"
          capabilities=["analysis", "structured_list"]
          project_id=context["project_id"]
          user_id=context["user_id"]
          
        - mission="Monitor project progress and milestones"
          capabilities=["tracker", "report"]
          project_id=context["project_id"]
          user_id=context["user_id"]
    """
    try:
        from app.convex_toolkit.api.project_fingerprint import get_fingerprint_by_project
        from app.agents.project_widgets.runner import generate_single_widget_family
        
        logger.info(
            f"[Orchestrator Tool] Creating widget | "
            f"mission: {mission[:50]}... | "
            f"capabilities: {capabilities} | "
            f"project: {project_id}"
        )
        
        # Get project fingerprint for context
        fingerprint_response = await get_fingerprint_by_project(project_id)
        if not fingerprint_response or not fingerprint_response.get("data"):
            logger.error(f"[Orchestrator Tool] No fingerprint found for project {project_id}")
            return ""
        
        fingerprint_data = fingerprint_response["data"]
        fingerprint_id = fingerprint_data.get("_id")
        project_fingerprint = fingerprint_data.get("fingerprint", {})
        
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
            return widgets_id
        else:
            logger.error(f"[Orchestrator Tool] Widget creation failed: {result.error}")
            return ""
        
    except Exception as e:
        logger.error(f"[Orchestrator Tool] Failed to create widget: {e}", exc_info=True)
        # Silent failure - orchestrator errors don't impact chat
        return ""


@tool
async def trigger_widget_update(
    widget_id: str,
    project_id: str,
    user_id: str,
    reason: Optional[str] = None
) -> bool:
    """
    Trigger an existing widget to check for updates.
    
    Widget decides if update is warranted using Echo's context-enriched monitoring.
    Widget will use semantic search, fingerprint, and cognitive fields to decide.
    
    Args:
        widget_id: ID of widget to trigger
        project_id: Project context
        user_id: User ID
        reason: Optional reason for trigger (for logging and context)
    
    Returns:
        success: True if trigger sent successfully
    
    Examples:
        - trigger_widget_update(
            widget_id="widget_123",
            project_id="proj_456",
            user_id="user_789",
            reason="User discussed new character development"
          )
          
        - trigger_widget_update(
            widget_id="widget_456",
            project_id="proj_789",
            user_id="user_123",
            reason="Timeline event mentioned in conversation"
          )
    """
    try:
        # Trigger via background job system
        # Echo's monitors will use context-enriched intelligence
        from app.background_jobs.types.job_types import JobType, WidgetExecutionPayload
        from app.background_jobs.job_trigger import trigger_background_job
        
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

