"""
Background job executor for widget execution.

Handles both scheduled and on-demand widget executions with quality checks.
"""
import logging
from typing import Dict, Any, Optional

from app.background_jobs.types import JobType, WidgetExecutionPayload, JobResult
from app.agents.widget_agents.widget_executor import execute_widget
from app.convex_toolkit.api.widget_outputs_convex import get_widget_output_by_id, mutate_widget_output_data
from app.convex_toolkit.api.project_widgets_convex import get_widget_by_id
from app.utility.quality_checker import QualityChecker

logger = logging.getLogger(__name__)

# Initialize services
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
        widget = await get_widget_by_id(payload.project_id, payload.widget_id, payload.user_id)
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
            widget_config=widget,  # ✅ Pass full widget object, not just config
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
        output_response = await get_widget_output_by_id(payload.user_id, output_id)
        if not output_response.success or not output_response.data:
            error_msg = f"Failed to retrieve widget output: {output_id}"
            logger.error(f"[WIDGET_EXEC] {error_msg}")
            return JobResult(
                success=False,
                data={"widget_id": payload.widget_id, "output_id": output_id},
                error=error_msg
            ).__dict__
        
        # 4. Check output quality
        output = output_response.data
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
        # Get the database ID first
        output_db_id = output.get("_id")
        if output_db_id:
            await mutate_widget_output_data([
                {
                    "type": "update",
                    "id": output_db_id,
                    "data": {
                        "quality_score": quality_score,
                        "needs_review": quality_score < QUALITY_THRESHOLD
                    }
                }
            ])
        
        # 6. Widget briefing is handled elsewhere in the system
        
        # 7. Prepare result
        result = JobResult(
            success=True,
            data={
                "widget_id": payload.widget_id,
                "output_id": output_id,
                "quality_score": quality_score,
                "needs_review": quality_score < QUALITY_THRESHOLD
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
        
        # Widget failure briefing is handled elsewhere in the system
        
        return JobResult(
            success=False,
            data={"widget_id": payload.widget_id},
            error=error_msg
        ).__dict__
