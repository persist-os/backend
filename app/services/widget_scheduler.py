"""
Widget Scheduler Service

Handles scheduling and execution of widget background jobs.
"""
import logging
import time
from datetime import datetime, timedelta
from typing import Dict, Any, Optional, List, Tuple

from app.background_jobs.types import JobType, WidgetExecutionPayload
from app.background_jobs.job_dispatcher import dispatch_background_job
from app.convex_toolkit.api.widgets_convex import get_widget, update_widget
from app.utility.scheduler_utils import calculate_next_run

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
        try:
            # Get the widget
            widget = await get_widget(widget_id)
            if not widget:
                return {"success": False, "error": "Widget not found"}
                
            # Check if already scheduled and not forcing
            if not force and widget.get("scheduleEnabled", False):
                return {
                    "success": True,
                    "already_scheduled": True,
                    "next_run": widget.get("nextScheduledRun")
                }
            
            # Calculate next run time
            now = int(time.time())
            next_run = calculate_next_run(frequency, now)
            
            # Update widget with scheduling info
            updates = {
                "scheduleEnabled": True,
                "scheduleFrequency": frequency,
                "nextScheduledRun": next_run,
                "scheduledRunCount": widget.get("scheduledRunCount", 0),
                "requiresApproval": widget.get("requiresApproval", True),
                "updatedAt": now
            }
            
            # Get conversation_id from project (stored when conversation is created)
            from app.convex_toolkit.api.projects import get_project_by_id
            project = await get_project_by_id(project_id, user_id)
            if not project:
                return {"success": False, "error": f"Project {project_id} not found"}
            
            conversation_id = project.get("conversationId")
            if not conversation_id:
                return {"success": False, "error": f"Project {project_id} has no conversationId - conversation must be created first"}
            
            # Save the updates
            await update_widget(widget_id, updates)
            
            # Dispatch the background job
            job_payload = WidgetExecutionPayload(
                widget_id=widget_id,
                project_id=project_id,
                user_id=user_id,
                conversation_id=conversation_id,  # From project (stored when conversation created)
                scheduled=True,
                execution_prompt=execution_prompt,
                metadata={"scheduled": True, "frequency": frequency}
            )
            
            job_id = await dispatch_background_job(
                job_type=JobType.WIDGET_EXECUTION,
                user_id=user_id,
                payload=job_payload,
                priority="normal",
                run_at=next_run,
                unique_key=f"widget_exec_{widget_id}"
            )
            
            logger.info(
                f"[WIDGET_SCHEDULER] Scheduled widget {widget_id} for {frequency} execution. "
                f"Next run: {datetime.fromtimestamp(next_run).isoformat()}"
            )
            
            return {
                "success": True,
                "job_id": job_id,
                "next_run": next_run,
                "frequency": frequency
            }
            
        except Exception as e:
            logger.error(
                f"[WIDGET_SCHEDULER] Failed to schedule widget {widget_id}: {str(e)}",
                exc_info=True
            )
            return {"success": False, "error": str(e)}
    
    async def unschedule_widget(self, widget_id: str) -> Dict[str, Any]:
        """
        Unschedule a widget's background execution.
        
        Args:
            widget_id: ID of the widget to unschedule
            
        Returns:
            Dictionary with operation status
        """
        try:
            # Update widget to disable scheduling
            updates = {
                "scheduleEnabled": False,
                "nextScheduledRun": None,
                "updatedAt": int(time.time())
            }
            
            await update_widget(widget_id, updates)
            
            # Cancel any pending jobs
            # Note: This would depend on your job queue implementation
            # await self._cancel_pending_jobs(widget_id)
            
            logger.info(f"[WIDGET_SCHEDULER] Unscheduled widget {widget_id}")
            return {"success": True}
            
        except Exception as e:
            logger.error(
                f"[WIDGET_SCHEDULER] Failed to unschedule widget {widget_id}: {str(e)}",
                exc_info=True
            )
            return {"success": False, "error": str(e)}
    
    async def process_due_widgets(self, batch_size: int = 50) -> Dict[str, Any]:
        """
        Find and process all widgets that are due for execution.
        
        Args:
            batch_size: Maximum number of widgets to process in one batch
            
        Returns:
            Dictionary with processing results
        """
        try:
            # This would query your database for widgets where:
            # - scheduleEnabled is True
            # - nextScheduledRun <= current_time
            # - status is 'active'
            # Sorted by nextScheduledRun, limited to batch_size
            
            # For now, this is a placeholder that would be implemented with your database
            # In a real implementation, you'd use your database's query capabilities
            now = int(time.time())
            # due_widgets = await self._get_due_widgets(now, batch_size)
            due_widgets = []  # Placeholder
            
            processed = 0
            for widget in due_widgets:
                try:
                    # Skip if widget is already running
                    if widget.get("lastRunStatus") == "running":
                        continue
                    
                    # Get conversation_id from project (stored when conversation is created)
                    project_id = widget["projectId"]
                    user_id = widget["userId"]
                    from app.convex_toolkit.api.projects import get_project_by_id
                    project = await get_project_by_id(project_id, user_id)
                    
                    if not project:
                        logger.warning(f"[WIDGET_SCHEDULER] Project {project_id} not found, skipping widget {widget['id']}")
                        continue
                    
                    conversation_id = project.get("conversationId")
                    if not conversation_id:
                        logger.warning(f"[WIDGET_SCHEDULER] Project {project_id} has no conversationId, skipping widget {widget['id']}")
                        continue
                        
                    # Dispatch the job
                    job_payload = WidgetExecutionPayload(
                        widget_id=widget["id"],
                        project_id=project_id,
                        user_id=user_id,
                        conversation_id=conversation_id,  # From project (stored when conversation created)
                        scheduled=True,
                        metadata={
                            "scheduled": True,
                            "frequency": widget.get("scheduleFrequency", "daily")
                        }
                    )
                    
                    await dispatch_background_job(
                        job_type=JobType.WIDGET_EXECUTION,
                        user_id=widget["userId"],
                        payload=job_payload,
                        priority="normal"
                    )
                    
                    # Update widget with new schedule
                    frequency = widget.get("scheduleFrequency", "daily")
                    next_run = calculate_next_run(frequency, now)
                    
                    await update_widget(widget["id"], {
                        "lastScheduledRun": now,
                        "nextScheduledRun": next_run,
                        "scheduledRunCount": widget.get("scheduledRunCount", 0) + 1,
                        "lastRunStatus": "queued",
                        "updatedAt": now
                    })
                    
                    processed += 1
                    
                except Exception as e:
                    logger.error(
                        f"[WIDGET_SCHEDULER] Error processing widget {widget.get('id')}: {str(e)}",
                        exc_info=True
                    )
            
            return {
                "success": True,
                "processed": processed,
                "total_due": len(due_widgets)
            }
            
        except Exception as e:
            logger.error(
                f"[WIDGET_SCHEDULER] Error processing due widgets: {str(e)}",
                exc_info=True
            )
            return {"success": False, "error": str(e)}
