"""
Background job executor for widget execution.

Handles both scheduled and on-demand widget executions with quality checks.
Supports proactive widget questions via NeedsUserInputException.
"""
import logging
from typing import Dict, Any, Optional

from app.background_jobs.types import JobType, WidgetExecutionPayload, JobResult
from app.background_jobs.executors import register_executor, register_hook
from app.agents.widget_agents.widget_executor import execute_widget  # Updated import
from app.agents.widget_agents.widget_question import (
    NeedsUserInputException
)
from app.agents.widget_agents.conversational_entity_factory import get_conversational_factory
# Legacy widget_outputs imports removed - system migrated to artifacts
from app.convex_toolkit.api.project_widgets_convex import get_widget_by_id

logger = logging.getLogger(__name__)


async def _notify_widget_completion(
    project_id: str,
    widget_id: str,
    user_id: str
):
    """
    Notify orchestrator that widget completed.
    Triggers execution of dependent widgets.
    
    Args:
        project_id: Assignment ID (backend uses project)
        widget_id: Completed widget ID
        user_id: User ID
    """
    try:
        from app.services.assignment_orchestrator import get_assignment_orchestrator
        
        orchestrator = get_assignment_orchestrator()
        await orchestrator.on_widget_completed(
            project_id=project_id,
            widget_id=widget_id,
            user_id=user_id
        )
        
        logger.info(
            f"[WIDGET_EXEC] Notified orchestrator of completion: {widget_id}"
        )
        
    except Exception as e:
        logger.error(
            f"[WIDGET_EXEC] Failed to notify completion for {widget_id}: {e}",
            exc_info=True
        )
        # Don't fail the job if notification fails (graceful degradation)


async def _trigger_cognitive_field_formation_if_needed(
    project_id: str,
    conversation_id: str,
    user_id: str
):
    """
    Trigger cognitive field formation after first widget execution.
    
    Checks if cognitive field exists for this conversation. If not (first widget execution),
    triggers full cognitive field formation (all 5 layers).
    
    Args:
        project_id: Project ID
        conversation_id: Conversation ID
        user_id: User ID
    """
    try:
        # Check if cognitive field exists for this conversation
        from app.convex_toolkit.api.cognitive_convex import get_cognitive_field_by_conversation
        
        cognitive_response = await get_cognitive_field_by_conversation(conversation_id, user_id)
        
        # If cognitive field exists, skip (gradual updates handled by orchestrator_service)
        if cognitive_response.success and cognitive_response.data:
            logger.info(
                f"[WIDGET_EXEC] Cognitive field already exists for conversation {conversation_id} - skipping formation"
            )
            return
        
        # No cognitive field exists - this is first widget execution
        # Trigger full formation (all 5 layers)
        logger.info(
            f"[WIDGET_EXEC] No cognitive field found - triggering full formation after first widget execution"
        )
        
        # Use orchestrator_service pattern for shard/stardust fetching and formation
        from app.agents.chat_engine.orchestrator_service import get_orchestrator_service
        
        orchestrator_service = get_orchestrator_service()
        formation_result = await orchestrator_service._trigger_cognitive_field_update(
            project_id=project_id,
            user_id=user_id,
            conversation_id=conversation_id,
            cognitive_field_id=None,  # Will be fetched if needed
            force_all_layers=True  # Force all 5 layers for first formation
        )
        
        # formation_result is Optional[Dict[str, Any]] from orchestrator_service
        # It's not a ConvexResponse, so .get() is OK here
        if formation_result and formation_result.get("success"):
            layers_updated = formation_result.get("layers_updated", 0)
            logger.info(
                f"[WIDGET_EXEC] ✅ Cognitive field formation triggered: {layers_updated} layers updated"
            )
        else:
            logger.warning(
                f"[WIDGET_EXEC] ⚠️ Cognitive field formation had issues: {formation_result}"
            )
            
    except Exception as e:
        logger.error(
            f"[WIDGET_EXEC] Failed to trigger cognitive field formation: {e}",
            exc_info=True
        )
        # Don't fail the job if cognitive field formation fails (graceful degradation)


@register_executor(JobType.WIDGET_EXECUTION)
async def execute_widget_background(
    user_id: str,
    payload: Dict[str, Any]
) -> Dict[str, Any]:
    """
    Execute widget in background with quality checks and notifications.
    
    Args:
        user_id: ID of the user who triggered the job
        payload: Widget execution payload dict with keys:
            - widget_id: str
            - project_id: str
            - user_id: str
            - execution_prompt: Optional[str]
            - scheduled: bool
        
    Returns:
        Dictionary with execution results
    """
    # Parse payload dict into typed object
    try:
        typed_payload = WidgetExecutionPayload(**payload)
    except Exception as e:
        logger.error(f"[WIDGET_EXEC] Invalid payload: {e}")
        return JobResult(
            success=False,
            data={},
            error=f"Invalid payload: {str(e)}"
        ).__dict__
    
    job_id = payload.get("job_id", "unknown")
    logger.info(
        f"[WIDGET_EXEC] Starting background execution - "
        f"job_id: {job_id}, widget: {typed_payload.widget_id}, "
        f"scheduled: {typed_payload.scheduled}"
    )
    
    try:
        # 1. Get widget configuration
        widget = await get_widget_by_id(typed_payload.project_id, typed_payload.widget_id, typed_payload.user_id)
        if not widget:
            error_msg = f"Widget not found: {typed_payload.widget_id}"
            logger.error(f"[WIDGET_EXEC] {error_msg}")
            return JobResult(
                success=False,
                data={"widget_id": typed_payload.widget_id},
                error=error_msg
            ).__dict__
        
        # 1.5. Post "working" status to chat (new - conversational entities)
        factory = get_conversational_factory()
        family_identity = widget.get("familyIdentity", {})
        family_name = family_identity.get("familyName", widget.get("title", "Widget"))
        
        working_result = await factory.post_widget_status(
            project_id=typed_payload.project_id,
            user_id=typed_payload.user_id,
            widget_id=typed_payload.widget_id,
            family_name=family_name,
            status="working",
            status_message="I'm working on this...",
            conversation_id=typed_payload.conversation_id  # Use conversation_id from payload
        )
        
        if working_result.success:
            logger.info(f"[WIDGET_EXEC] Posted 'working' status for {family_name}")
        else:
            logger.warning(f"[WIDGET_EXEC] Failed to post working status: {working_result.error}")
        
        # 2. Execute the widget (with proactive question support)
        try:
            execution_result = await execute_widget(
                widget_id=typed_payload.widget_id,
                widget_config=widget,  # ✅ Pass full widget object, not just config
                user_id=typed_payload.user_id,
                project_id=typed_payload.project_id,
                execution_prompt=typed_payload.execution_prompt,
                conversation_id=typed_payload.conversation_id  # Pass conversation_id from payload
            )
            
        except NeedsUserInputException as e:
            # Widget proactively asked for user input - this is NOT an error
            # Question already posted to chat by request_user_input()
            logger.info(
                f"[WIDGET_EXEC] Widget {typed_payload.widget_id} needs user input: {e.question}"
            )
            
            # Return waiting status (NOT failure - graceful pause)
            return JobResult(
                success=True,  # Success because widget executed correctly
                data={
                    "widget_id": typed_payload.widget_id,
                    "status": "waiting_for_input",
                    "question": e.question,
                    "context": e.context,
                    "suggested_answers": e.suggested_answers
                },
                error=None  # No error - proactive question is expected behavior
            ).__dict__
        
        # ✅ Artifact-first execution - artifacts generated directly, no widget_output record
        # Legacy path removed: widget_outputs routes don't exist (replaced by artifacts system)
        artifacts = execution_result.get("artifacts", [])
        
        if artifacts:
            logger.info(
                f"[WIDGET_EXEC] Artifact-first execution completed - "
                f"Generated {len(artifacts)} artifacts"
            )
        else:
            logger.warning(
                f"[WIDGET_EXEC] Widget execution completed but no artifacts generated - "
                f"widget: {typed_payload.widget_id}"
            )
        
        result = JobResult(
            success=True,
            data={
                "widget_id": typed_payload.widget_id,
                "artifacts_count": len(artifacts),
                "artifacts": artifacts,
                "status": "completed",
                "execution_mode": "artifact_first"
            }
        )
        
        logger.info(
            f"[WIDGET_EXEC] Completed successfully - "
            f"job_id: {job_id}, widget: {typed_payload.widget_id}, "
            f"mode: {result.data.get('execution_mode', 'unknown')}"
        )
        
        # 7.5. Post "completed" status to chat (new - conversational entities)
        artifacts_count = result.data.get("artifacts_count", len(artifacts))
        completion_message = f"Done! Created {artifacts_count} artifact{'s' if artifacts_count != 1 else ''}" if artifacts_count > 0 else "Done!"
        
        completion_result = await factory.post_widget_status(
            project_id=typed_payload.project_id,
            user_id=typed_payload.user_id,
            widget_id=typed_payload.widget_id,
            family_name=family_name,
            status="completed",
            status_message=completion_message,
            conversation_id=typed_payload.conversation_id  # Use conversation_id from payload
        )
        
        if completion_result.success:
            logger.info(f"[WIDGET_EXEC] Posted 'completed' status for {family_name}")
        else:
            logger.warning(f"[WIDGET_EXEC] Failed to post completion status: {completion_result.error}")
        
        # 8. Notify orchestrator of completion (triggers dependent widgets)
        await _notify_widget_completion(
            project_id=typed_payload.project_id,
            widget_id=typed_payload.widget_id,
            user_id=typed_payload.user_id
        )
        
        # 9. Trigger cognitive field formation if this is first widget execution
        if typed_payload.conversation_id:
            logger.info(
                f"[WIDGET_EXEC] Triggering cognitive field update check - "
                f"conversation={typed_payload.conversation_id}, widget={typed_payload.widget_id}"
            )
            await _trigger_cognitive_field_formation_if_needed(
                project_id=typed_payload.project_id,
                conversation_id=typed_payload.conversation_id,
                user_id=typed_payload.user_id
            )
        
        return result.__dict__
        
    except Exception as e:
        error_msg = f"Error executing widget: {str(e)}"
        logger.error(f"[WIDGET_EXEC] {error_msg}", exc_info=True)
        
        # Widget failure briefing is handled elsewhere in the system
        
        return JobResult(
            success=False,
            data={"widget_id": typed_payload.widget_id if 'typed_payload' in locals() else "unknown"},
            error=error_msg
        ).__dict__


@register_hook(JobType.WIDGET_EXECUTION)
async def widget_execution_hook(user_id: str, result: Dict[str, Any]):
    """
    Post-execution hook for widget execution jobs.
    
    Reschedules recurring jobs AFTER successful completion (Pattern 46: Post-Execution Rescheduling).
    
    WHY: Recurring jobs were rescheduling when moved to stream (BEFORE execution), causing infinite
    loops if execution failed. Failed jobs would be rescheduled immediately and run again, creating
    retry storms. This hook runs AFTER execution completes, only rescheduling successful jobs.
    
    CRITICAL: Only reschedules if result.success === true. Failed jobs are NOT rescheduled to prevent
    infinite loops when widgets are deleted or jobs fail permanently.
    
    Args:
        user_id: User ID
        result: Execution result dict with keys:
            - success: bool
            - data: dict (contains widget_id)
            - error: Optional[str]
    """
    try:
        # CRITICAL: Only reschedule if execution was successful (Pattern 46)
        # WHY: Failed jobs should NOT be rescheduled - they will fail again and create infinite loops.
        # This prevents rescheduling deleted widgets or permanently failing jobs.
        if not result.get("success", False):
            logger.debug(f"[WIDGET_HOOK] Job failed (success: false), skipping reschedule to prevent infinite loop")
            return
        
        widget_id = result.get("data", {}).get("widget_id")
        if not widget_id:
            logger.warning(f"[WIDGET_HOOK] No widget_id in result, cannot reschedule")
            return
        
        # Query recent completed widget_execution jobs for this user
        # Find the one matching this widget_id to get recurrence info
        from app.convex_toolkit.api.background_jobs_convex import get_user_jobs
        
        jobs_response = await get_user_jobs(
            user_id=user_id,
            job_type="widget_execution",
            status="completed",
            limit=10  # Check last 10 completed jobs
        )
        
        if not jobs_response.get("success") or not jobs_response.get("data"):
            logger.warning(f"[WIDGET_HOOK] Failed to query jobs for rescheduling")
            return
        
        # Find the job matching this widget_id
        matching_job = None
        for job in jobs_response.get("data", []):
            # Handle case where job is a string (job ID) instead of dict
            if isinstance(job, str):
                logger.debug(f"[WIDGET_HOOK] Skipping string job ID: {job}")
                continue
            
            # Ensure job is a dict before accessing attributes
            if not isinstance(job, dict):
                logger.warning(f"[WIDGET_HOOK] Unexpected job type: {type(job)}, skipping")
                continue
            
            job_payload = job.get("payload", {})
            if isinstance(job_payload, dict) and job_payload.get("widget_id") == widget_id:
                matching_job = job
                break
        
        if not matching_job:
            logger.debug(f"[WIDGET_HOOK] No matching job found for widget {widget_id}")
            return
        
        # Check if job was scheduled (recurring)
        job_payload = matching_job.get("payload", {})
        metadata = job_payload.get("metadata", {})
        is_scheduled = metadata.get("scheduled", False) or job_payload.get("scheduled", False)
        
        if not is_scheduled:
            logger.debug(f"[WIDGET_HOOK] Job not scheduled, skipping reschedule")
            return
        
        # Get frequency from metadata
        frequency = metadata.get("frequency", "daily")
        
        # Build job_info dict for rescheduling
        # Need to reconstruct the job_info that was stored in Redis ZSET
        from app.background_jobs.delayed_job_scheduler import get_delayed_job_scheduler
        import time
        
        scheduler = get_delayed_job_scheduler()
        
        job_info = {
            "job_id": matching_job.get("jobId"),
            "job_type": "widget_execution",
            "user_id": user_id,
            "payload": job_payload,
            "is_recurring": True,
            "recurrence_config": {
                "frequency": frequency,
                "widget_id": widget_id
            }
        }
        
        # Reschedule the recurring job (AFTER successful completion)
        await scheduler._reschedule_recurring_job(job_info)
        logger.info(
            f"[WIDGET_HOOK] ✅ Rescheduled recurring job for widget {widget_id} "
            f"(frequency: {frequency})"
        )
        
    except Exception as e:
        logger.error(
            f"[WIDGET_HOOK] Failed to reschedule recurring job: {e}",
            exc_info=True
        )
        # Don't fail the job if rescheduling fails (graceful degradation)
