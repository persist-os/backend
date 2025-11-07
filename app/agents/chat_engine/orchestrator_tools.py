"""
Orchestrator Tools - Widget management for background chat orchestration.

Follows Echo's context-enriched widget style from Track 2.
Orchestrator has exactly 2 tools:
1. create_widget - Create new widget families with missions
2. trigger_widget_update - Notify existing widgets of relevant content

SAFETY GUARANTEES:
- All tools return success/error dicts (never raise exceptions)
- All operations are non-blocking (background jobs)
- Built-in deduplication prevents infinite loops
- Timeouts prevent hanging operations
"""
from typing import List, Optional, Dict, Any
from agno.tools import tool
import logging
import asyncio

logger = logging.getLogger(__name__)

# Safety: Tool call tracking to prevent loops
_recent_tool_calls = {}
_MAX_DUPLICATE_CALLS = 3  # Max times same operation can be called in 60 seconds


@tool
async def create_widget(
    mission: str,
    capabilities: List[str],
    initial_config: Optional[Dict[str, Any]] = None,
    user_id: Optional[str] = None,
    project_id: Optional[str] = None
) -> Dict[str, Any]:
    """
    Create a new widget family for the project.
    
    Widgets are agent families - mission defines what they do.
    They work autonomously using context (fingerprint, cognitive fields, semantic search).
    They can create artifacts: timeline, tracker, report, analysis, summary, structured_list.
    
    SAFETY: Non-blocking, returns immediately with success/error.
    Widget creation happens in background. Deduplication prevents loops.
    
    Args:
        mission: Clear mission statement (e.g. "Track character development across chapters")
        capabilities: List of capabilities (e.g. ["timeline", "analysis"])
        initial_config: Optional initial configuration
        user_id: User ID (injected by orchestrator)
        project_id: Project ID (injected by orchestrator)
    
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
        # SAFETY: Deduplication check to prevent loops
        import time
        call_key = f"create_widget:{mission[:50]}"
        current_time = time.time()
        
        if call_key in _recent_tool_calls:
            last_call_time, call_count = _recent_tool_calls[call_key]
            if current_time - last_call_time < 60:  # Within 60 seconds
                if call_count >= _MAX_DUPLICATE_CALLS:
                    logger.warning(
                        f"[create_widget] LOOP PREVENTION: Duplicate call blocked | "
                        f"mission: {mission[:50]}... | count: {call_count}"
                    )
                    return {
                        "success": False,
                        "widget_id": None,
                        "error": "Duplicate widget creation prevented (rate limit)"
                    }
                _recent_tool_calls[call_key] = (current_time, call_count + 1)
            else:
                _recent_tool_calls[call_key] = (current_time, 1)
        else:
            _recent_tool_calls[call_key] = (current_time, 1)
        
        from app.convex_toolkit.api.assignment_fingerprint import get_assignment_fingerprint
        from app.agents.project_widgets.runner import generate_single_widget_family
        
        # Validate required context
        if not user_id or not project_id:
            logger.error("[Orchestrator Tool] Missing user_id or project_id")
            return {
                "success": False,
                "widget_id": None,
                "error": "Missing required context (user_id or project_id)"
            }
        
        logger.info(
            f"[Orchestrator Tool] Creating widget | "
            f"mission: {mission[:50]}... | "
            f"capabilities: {capabilities} | "
            f"project: {project_id}"
        )
        
        # Get assignment fingerprint for context (optional - widget can work without it)
        fingerprint_response = await get_assignment_fingerprint(project_id, user_id)
        assignment_fingerprint = {}
        fingerprint_id = None
        
        if fingerprint_response and fingerprint_response.get("data"):
            fingerprint_data = fingerprint_response["data"]
            fingerprint_id = fingerprint_data.get("_id")
            assignment_fingerprint = fingerprint_data.get("fingerprint", {})
            logger.info(
                f"[Orchestrator Tool] Using assignment fingerprint (id: {fingerprint_id}) | "
                f"goals: {len(assignment_fingerprint.get('goals', []))}, "
                f"constraints: {len(assignment_fingerprint.get('constraints', []))}"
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
        
        # SAFETY: Add timeout to prevent hanging
        logger.info(f"[Orchestrator Tool] Generating {widget_type} widget...")
        try:
            result = await asyncio.wait_for(
                generate_single_widget_family(
                    widget_need=widget_need,
                    assignment_fingerprint=assignment_fingerprint,
                    project_id=project_id,
                    fingerprint_id=fingerprint_id,
                    user_id=user_id
                ),
                timeout=30.0  # 30 second timeout
            )
        except asyncio.TimeoutError:
            logger.error(f"[Orchestrator Tool] Widget creation timed out after 30s")
            return {
                "success": False,
                "widget_id": None,
                "error": "Widget creation timed out"
            }
        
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
        # SAFETY: Never raise exceptions - always return error dict
        logger.error(f"[Orchestrator Tool] Failed to create widget: {e}", exc_info=True)
        return {
            "success": False,
            "widget_id": None,
            "error": f"Exception: {str(e)[:100]}"  # Truncate error messages
        }


@tool
async def trigger_widget_update(
    widget_id: str,
    reason: Optional[str] = None,
    user_id: Optional[str] = None,
    project_id: Optional[str] = None
) -> bool:
    """
    Trigger an existing widget to check for updates.
    
    Widget decides if update is warranted using Echo's context-enriched monitoring.
    Widget will use semantic search, fingerprint, and cognitive fields to decide.
    
    SAFETY: Non-blocking, enqueues background job immediately.
    Returns true when job is queued (not when widget executes).
    Deduplication prevents spam triggers.
    
    Args:
        widget_id: ID of widget to trigger
        reason: Optional reason for trigger (for logging and context)
        user_id: User ID (injected by orchestrator)
        project_id: Project ID (injected by orchestrator)
    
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
        # SAFETY: Deduplication check to prevent spam
        import time
        call_key = f"trigger_widget:{widget_id}"
        current_time = time.time()
        
        if call_key in _recent_tool_calls:
            last_call_time, call_count = _recent_tool_calls[call_key]
            if current_time - last_call_time < 60:  # Within 60 seconds
                if call_count >= _MAX_DUPLICATE_CALLS:
                    logger.warning(
                        f"[trigger_widget_update] LOOP PREVENTION: Duplicate trigger blocked | "
                        f"widget: {widget_id} | count: {call_count}"
                    )
                    return False  # Silent fail on duplicate
                _recent_tool_calls[call_key] = (current_time, call_count + 1)
            else:
                _recent_tool_calls[call_key] = (current_time, 1)
        else:
            _recent_tool_calls[call_key] = (current_time, 1)
        
        from app.background_jobs.types.job_types import JobType, WidgetExecutionPayload
        from app.background_jobs.job_trigger import trigger_background_job
        
        # Validate required context
        if not user_id or not project_id:
            logger.error("[Orchestrator Tool] Missing user_id or project_id")
            return False
        
        # Get conversation_id from project (stored when conversation is created)
        from app.convex_toolkit.api.projects import get_project_by_id
        project = await get_project_by_id(project_id, user_id)
        if not project:
            logger.error(f"[Orchestrator Tool] Project {project_id} not found")
            return False
        
        conversation_id = project.get("conversationId")
        if not conversation_id:
            logger.error(f"[Orchestrator Tool] Project {project_id} has no conversationId")
            return False
        
        payload = WidgetExecutionPayload(
            widget_id=widget_id,
            project_id=project_id,
            user_id=user_id,
            conversation_id=conversation_id,  # From project (stored when conversation created)
            scheduled=False,
            execution_prompt=f"Orchestrator trigger: {reason or 'Check for updates'}",
            metadata={"trigger_source": "orchestrator", "trigger_reason": reason}
        )
        
        # SAFETY: Add timeout to prevent hanging
        try:
            job_id = await asyncio.wait_for(
                trigger_background_job(
                    job_type=JobType.WIDGET_EXECUTION,
                    user_id=user_id,
                    payload=payload.__dict__,
                    priority="normal"
                ),
                timeout=10.0  # 10 second timeout for job queueing
            )
        except asyncio.TimeoutError:
            logger.error(f"[trigger_widget_update] Job queueing timed out for widget {widget_id}")
            return False
        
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
        # SAFETY: Never raise exceptions - silent failure with logging
        logger.error(f"[Orchestrator Tool] Failed to trigger widget: {e}", exc_info=True)
        return False  # Silent failure - don't block orchestrator

