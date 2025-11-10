"""
Widget Scheduler Service

Handles scheduling and execution of widget background jobs.
"""
import logging
import time
from typing import Dict, Any, Optional

from app.background_jobs.types import JobType, WidgetExecutionPayload, JobPriority
from app.background_jobs.delayed_job_scheduler import get_delayed_job_scheduler
from app.background_jobs.job_trigger import trigger_background_job
from app.convex_toolkit.api.project_widgets_convex import get_widget, update_widget
from app.convex_toolkit.api import background_jobs_convex
from app.convex_toolkit.convex_response_handler import unwrap_convex_response
from app.utility.scheduler_utils import calculate_next_run
from app.rate_limiter.redis_client import execute_with_retry

logger = logging.getLogger(__name__)

class WidgetScheduler:
    """Service for managing widget scheduling and execution."""
    
    async def schedule_widget_execution(
        self,
        widget_id: str,
        user_id: str,
        project_id: str,
        frequency: str = "daily",
        force: bool = False,
        execution_prompt: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Schedule a widget for background execution.
        
        Args:
            widget_id: ID of the widget to schedule
            user_id: ID of the user who owns the widget
            project_id: ID of the project the widget belongs to
            frequency: Execution frequency (hourly, daily, weekly, monthly)
            force: If True, schedule even if already scheduled
            execution_prompt: Optional custom prompt for this execution
            
        Returns:
            Dictionary with scheduling status and next run time
        """
        # Acquire distributed lock to prevent race conditions (LAW IV: Atomicity)
        lock_key = f"widget:schedule:lock:{widget_id}"
        
        lock_acquired = await execute_with_retry(
            lambda redis_client: redis_client.set(
                lock_key, "locked", nx=True, ex=30  # 30 second timeout
            )
        )
        
        if not lock_acquired:
            logger.warning(
                f"[WIDGET_SCHEDULER] Another scheduling operation in progress for widget {widget_id}"
            )
            return {"success": False, "error": "Another scheduling operation in progress"}
        
        try:
            # Get the widget
            widget_response = await get_widget(widget_id, user_id)
            if not widget_response.success or not widget_response.data:
                return {"success": False, "error": widget_response.error or "Widget not found"}
            
            widget = widget_response.data
                
            # Check if already scheduled and not forcing
            if not force and widget.get("scheduleEnabled", False):
                return {
                    "success": True,
                    "already_scheduled": True,
                    "next_run": widget.get("nextScheduledRun")
                }
            
            # Run immediately, then schedule next run after completion
            current_time = int(time.time())
            # Don't calculate next_run here - it will be calculated after execution completes
            
            # Update widget with scheduling info (immediate execution)
            updates = {
                "scheduleEnabled": True,
                "scheduleFrequency": frequency,
                "nextScheduledRun": None,  # Will be set after first execution completes
                "scheduledRunCount": widget.get("scheduledRunCount", 0),
                "requiresApproval": widget.get("requiresApproval", True),
                # Don't include updatedAt - Convex sets it automatically on patch
            }
            
            # Get conversation_id from project (stored when conversation is created)
            from app.convex_toolkit.api.projects import get_project_by_id
            logger.info(f"[WIDGET_SCHEDULER] Fetching project {project_id} to get conversation_id")
            project = await get_project_by_id(project_id, user_id)
            logger.info(f"[WIDGET_SCHEDULER] get_project_by_id returned: type={type(project)}, value={project}")
            if not project:
                logger.warning(f"[WIDGET_SCHEDULER] Project {project_id} not found")
                return {"success": False, "error": f"Project {project_id} not found"}
            
            if not isinstance(project, dict):
                logger.error(f"[WIDGET_SCHEDULER] Project {project_id} returned non-dict type: {type(project)}")
                return {"success": False, "error": f"Project {project_id} returned invalid data type"}
            
            logger.info(f"[WIDGET_SCHEDULER] Project {project_id} retrieved successfully, checking conversationId")
            try:
                conversation_id = project.get("conversationId")
                logger.info(f"[WIDGET_SCHEDULER] conversation_id from project: {conversation_id}")
                
                # Check if conversationId exists (singular) or use first from conversationIds array
                if not conversation_id:
                    # Try conversationIds array as fallback
                    conversation_ids = project.get("conversationIds", [])
                    logger.info(f"[WIDGET_SCHEDULER] conversationIds array: {conversation_ids}")
                    if conversation_ids and len(conversation_ids) > 0:
                        conversation_id = conversation_ids[0]
                        logger.info(f"[WIDGET_SCHEDULER] Using conversationId from conversationIds array: {conversation_id}")
                
                # If still no conversationId, create one automatically (legacy project fallback)
                if not conversation_id:
                    logger.warning(f"[WIDGET_SCHEDULER] Project {project_id} has no conversationId - creating one automatically")
                    from app.convex_toolkit.api.chat_convex import get_or_create_project_conversation
                    conv_response = await get_or_create_project_conversation(project_id, user_id)
                    if conv_response.success and conv_response.data:
                        conversation_id = conv_response.data
                        logger.info(f"[WIDGET_SCHEDULER] Created conversation {conversation_id} for project {project_id}")
                    else:
                        logger.error(f"[WIDGET_SCHEDULER] Failed to create conversation: {conv_response.error}")
                        return {"success": False, "error": f"Failed to create conversation for project: {conv_response.error}"}
                
                logger.info(f"[WIDGET_SCHEDULER] Using conversation_id: {conversation_id}")
            except Exception as e:
                logger.error(f"[WIDGET_SCHEDULER] Exception while checking conversationId: {e}", exc_info=True)
                return {"success": False, "error": f"Error checking conversationId: {str(e)}"}
            
            # Save the updates
            logger.info(f"[WIDGET_SCHEDULER] Updating widget {widget_id} with scheduling info: scheduleEnabled=True, frequency={frequency}, immediate execution")
            update_response = await update_widget(widget_id, updates, user_id)
            if not update_response.success:
                error_msg = update_response.error or "Unknown error"
                logger.error(f"[WIDGET_SCHEDULER] Widget update failed: {error_msg}")
                return {"success": False, "error": f"Failed to update widget {widget_id}: {error_msg}"}
            logger.info(f"[WIDGET_SCHEDULER] Widget {widget_id} updated successfully")
            
            # Create Convex job record first to get job_id
            try:
                logger.info(f"[WIDGET_SCHEDULER] Creating Convex job record for widget {widget_id}, project {project_id}")
                raw_response = await background_jobs_convex.create_job(
                    user_id=user_id,
                    job_type=JobType.WIDGET_EXECUTION.value,
                    payload={
                        "widget_id": widget_id,
                        "project_id": project_id,
                        "user_id": user_id,
                        "conversation_id": conversation_id,
                        "scheduled": True,
                        "execution_prompt": execution_prompt,
                        "metadata": {"scheduled": True, "frequency": frequency}
                    },
                    priority=JobPriority.NORMAL.value
                )
                
                response = unwrap_convex_response(raw_response, context="create_job")
                if not response.success:
                    return {"success": False, "error": f"Failed to create job record: {response.error}"}
                
                job_id = response.data.get("jobId") if response.data else None
                if not job_id:
                    return {"success": False, "error": "Convex job created but no jobId returned"}
                    
            except Exception as e:
                logger.error(f"[WIDGET_SCHEDULER] Failed to create Convex job record: {e}", exc_info=True)
                return {"success": False, "error": str(e)}
            
            # Schedule recurring job using unified scheduler with immediate execution
            logger.info(f"[WIDGET_SCHEDULER] Scheduling recurring job for widget {widget_id}, job_id: {job_id}, frequency: {frequency}, delay_seconds=0 (immediate)")
            scheduler = get_delayed_job_scheduler()
            scheduled_job_id = await scheduler.schedule_recurring_job(
                job_type=JobType.WIDGET_EXECUTION,
                user_id=user_id,
                payload={
                    "widget_id": widget_id,
                    "project_id": project_id,
                    "user_id": user_id,
                    "conversation_id": conversation_id,
                    "scheduled": True,
                    "execution_prompt": execution_prompt,
                    "metadata": {"scheduled": True, "frequency": frequency}
                },
                frequency=frequency,
                widget_id=widget_id,
                priority=JobPriority.NORMAL,
                job_id=job_id,
                delay_seconds=0  # NEW: Run immediately
            )
            
            if not scheduled_job_id:
                logger.error(f"[WIDGET_SCHEDULER] Failed to schedule recurring job for widget {widget_id}")
                return {"success": False, "error": "Failed to schedule recurring job"}
            
            logger.info(
                f"[WIDGET_SCHEDULER] Scheduled widget {widget_id} for {frequency} execution. "
                f"First run: immediate, job_id: {scheduled_job_id}"
            )
            
            return {
                "success": True,
                "job_id": scheduled_job_id,
                "next_run": None,  # Will be set after first execution completes
                "frequency": frequency
            }
            
        except Exception as e:
            logger.error(
                f"[WIDGET_SCHEDULER] Failed to schedule widget {widget_id}: {str(e)}",
                exc_info=True
            )
            return {"success": False, "error": str(e)}
        finally:
            # Release lock (always, even if exception occurs)
            await execute_with_retry(
                lambda redis_client: redis_client.delete(lock_key)
            )
            logger.debug(f"[WIDGET_SCHEDULER] Released lock for widget {widget_id}")
    
    async def unschedule_widget(self, widget_id: str) -> Dict[str, Any]:
        """
        Unschedule a widget's background execution.
        
        Args:
            widget_id: ID of the widget to unschedule
            
        Returns:
            Dictionary with operation status
        """
        try:
            # Get widget to find schedule_id pattern
            widget_response = await get_widget(widget_id)
            if not widget_response.success or not widget_response.data:
                return {"success": False, "error": widget_response.error or "Widget not found"}
            
            widget = widget_response.data
            
            # Try to cancel recurring job by constructing schedule_id pattern
            # Since we don't store schedule_id in widget, we'll search by widget_id in recurrence_config
            scheduler = get_delayed_job_scheduler()
            
            # Get all jobs and find ones matching this widget
            from app.rate_limiter.redis_client import get_redis_client
            import json
            
            redis_client = await get_redis_client()
            if redis_client:
                all_jobs = await redis_client.zrange(
                    scheduler.DELAYED_JOBS_ZSET,
                    0,
                    -1,
                    withscores=True
                )
                
                removed_count = 0
                for job_data, score in all_jobs:
                    try:
                        job_info = json.loads(job_data)
                        if job_info.get("is_recurring"):
                            recurrence_config = job_info.get("recurrence_config", {})
                            if recurrence_config.get("widget_id") == widget_id:
                                schedule_id = recurrence_config.get("schedule_id")
                                if schedule_id:
                                    await scheduler.cancel_recurring_job(schedule_id)
                                    removed_count += 1
                    except Exception as e:
                        logger.error(f"[WIDGET_SCHEDULER] Error parsing job during unschedule: {e}", exc_info=True)
                        continue
                
                if removed_count > 0:
                    logger.info(f"[WIDGET_SCHEDULER] Cancelled {removed_count} recurring job(s) for widget {widget_id}")
            
            # Update widget to disable scheduling
            updates = {
                "scheduleEnabled": False,
                "nextScheduledRun": None,
                # updatedAt is set automatically by Convex mutation
            }
            
            # Get user_id from widget
            user_id = widget.get("userId")
            if not user_id:
                return {"success": False, "error": "Widget missing userId"}
            
            update_response = await update_widget(widget_id, updates, user_id)
            if not update_response.success:
                return {"success": False, "error": f"Failed to update widget: {update_response.error}"}
            
            logger.info(f"[WIDGET_SCHEDULER] Unscheduled widget {widget_id}")
            return {"success": True}
            
        except Exception as e:
            logger.error(
                f"[WIDGET_SCHEDULER] Failed to unschedule widget {widget_id}: {str(e)}",
                exc_info=True
            )
            return {"success": False, "error": str(e)}
    
    async def get_suggested_schedule(self, widget_id: str) -> Optional[str]:
        """
        Get suggested schedule frequency for a widget based on execution profile.
        
        Args:
            widget_id: ID of the widget
            
        Returns:
            Suggested frequency (hourly, daily, weekly, monthly) or None
        """
        try:
            widget_response = await get_widget(widget_id)
            if not widget_response.success or not widget_response.data:
                return None
            
            widget = widget_response.data
            
            # Check execution profile for frequency suggestion
            execution_profile = widget.get("execution_profile", {})
            if execution_profile and execution_profile.get("frequency_suggestion"):
                return execution_profile["frequency_suggestion"]
            
            # Default based on widget type
            widget_type = widget.get("widget_type", "").lower()
            if "tracker" in widget_type:
                return "daily"  # Trackers need daily updates
            elif "timeline" in widget_type:
                return "weekly"  # Timelines are less frequent
            else:
                return "daily"  # Default to daily
                
        except Exception as e:
            logger.error(f"[WIDGET_SCHEDULER] Failed to get suggested schedule: {e}", exc_info=True)
            return None
