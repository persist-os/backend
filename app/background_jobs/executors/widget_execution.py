"""
Background job executor for widget execution.

Handles both scheduled and on-demand widget executions with quality checks.
"""
import logging
from typing import Dict, Any, Optional

from app.background_jobs.types import JobType, WidgetExecutionPayload, JobResult
from app.agents.widget_agents.widget_executor import execute_widget
from app.convex_toolkit.api.widget_outputs_convex import get_widget_output
from app.convex_toolkit.api.widgets_convex import get_widget
from app.utility.notification_service import NotificationService
from app.utility.quality_checker import QualityChecker

logger = logging.getLogger(__name__)

# Initialize services
notification_service = NotificationService()
quality_checker = QualityChecker()

# Quality threshold for auto-accepting widget outputs
QUALITY_THRESHOLD = 0.6  # 0-1 scale


def register_executor(registry):
    """Register the executor with the job registry."""
    registry.register_executor(JobType.WIDGET_EXECUTION, execute_widget_background)


async def execute_widget_background(
    user_id: str,
    payload: WidgetExecutionPayload,
    job_metadata: Optional[Dict[str, Any]] = None
) -> Dict[str, Any]:
    """
    Execute widget in background with quality checks and notifications.
    
    Args:
        user_id: ID of the user who triggered the job
        payload: Widget execution payload
        job_metadata: Additional metadata about the job
        
    Returns:
        Dictionary with execution results
    """
    job_id = job_metadata.get("job_id", "unknown") if job_metadata else "unknown"
    logger.info(
        f"[WIDGET_EXEC] Starting background execution - "
        f"job_id: {job_id}, widget: {payload.widget_id}, "
        f"scheduled: {payload.scheduled}"
    )
    
    try:
        # 1. Get widget configuration
        widget = await get_widget(payload.widget_id)
        if not widget:
            error_msg = f"Widget not found: {payload.widget_id}"
            logger.error(f"[WIDGET_EXEC] {error_msg}")
            return JobResult(
                success=False,
                data={"widget_id": payload.widget_id},
                error=error_msg
            ).__dict__
        
        # 2. Execute the widget
        execution_result = await execute_widget(
            widget_id=payload.widget_id,
            widget_config=widget.get("config", {}),
            user_id=payload.user_id,
            project_id=payload.project_id,
            execution_prompt=payload.execution_prompt
        )
        
        output_id = execution_result.get("output_id")
        if not output_id:
            error_msg = "Widget execution did not return an output ID"
            logger.error(f"[WIDGET_EXEC] {error_msg}")
            return JobResult(
                success=False,
                data={"widget_id": payload.widget_id},
                error=error_msg
            ).__dict__
        
        # 3. Get the full output for quality checking
        output = await get_widget_output(output_id)
        if not output:
            error_msg = f"Failed to retrieve widget output: {output_id}"
            logger.error(f"[WIDGET_EXEC] {error_msg}")
            return JobResult(
                success=False,
                data={"widget_id": payload.widget_id, "output_id": output_id},
                error=error_msg
            ).__dict__
        
        # 4. Check output quality
        quality_score = await quality_checker.assess_quality(
            content=output.get("content", ""),
            context={
                "widget_id": payload.widget_id,
                "widget_title": widget.get("title", ""),
                "widget_description": widget.get("description", ""),
                "project_id": payload.project_id,
                "user_id": payload.user_id
            }
        )
        
        # 5. Update output with quality score
        await update_widget_output(
            output_id=output_id,
            updates={
                "quality_score": quality_score,
                "needs_review": quality_score < QUALITY_THRESHOLD
            }
        )
        
        # 6. Notify user if quality is acceptable or if it's a scheduled run
        if quality_score >= QUALITY_THRESHOLD or payload.scheduled:
            await notification_service.send_widget_notification(
                user_id=payload.user_id,
                widget_id=payload.widget_id,
                output_id=output_id,
                widget_title=widget.get("title", "Widget"),
                quality_score=quality_score,
                is_scheduled=payload.scheduled
            )
        
        # 7. Prepare result
        result = JobResult(
            success=True,
            data={
                "widget_id": payload.widget_id,
                "output_id": output_id,
                "quality_score": quality_score,
                "needs_review": quality_score < QUALITY_THRESHOLD,
                "notified_user": quality_score >= QUALITY_THRESHOLD or payload.scheduled
            }
        )
        
        logger.info(
            f"[WIDGET_EXEC] Completed successfully - "
            f"job_id: {job_id}, widget: {payload.widget_id}, "
            f"quality: {quality_score:.2f}"
        )
        
        return result.__dict__
        
    except Exception as e:
        error_msg = f"Error executing widget: {str(e)}"
        logger.error(f"[WIDGET_EXEC] {error_msg}", exc_info=True)
        
        # Notify user of failure if this was a scheduled run
        if payload.scheduled:
            try:
                widget = await get_widget(payload.widget_id)
                await notification_service.send_widget_failure_notification(
                    user_id=payload.user_id,
                    widget_id=payload.widget_id,
                    widget_title=widget.get("title", "Widget") if widget else "Widget",
                    error_message=str(e)
                )
            except Exception as notify_error:
                logger.error(
                    f"[WIDGET_EXEC] Failed to send failure notification: {str(notify_error)}",
                    exc_info=True
                )
        
        return JobResult(
            success=False,
            data={"widget_id": payload.widget_id},
            error=error_msg
        ).__dict__


async def update_widget_output(output_id: str, updates: Dict[str, Any]) -> bool:
    """
    Update widget output with additional data.
    
    Args:
        output_id: ID of the widget output to update
        updates: Dictionary of fields to update
        
    Returns:
        True if update was successful, False otherwise
    """
    try:
        # Import here to avoid circular imports
        from app.convex_toolkit.api.widget_outputs_convex import update_widget_output as convex_update
        
        result = await convex_update(
            output_id=output_id,
            updates=updates
        )
        return result.get("success", False)
    except Exception as e:
        logger.error(
            f"[WIDGET_EXEC] Failed to update widget output {output_id}: {str(e)}",
            exc_info=True
        )
        return False
