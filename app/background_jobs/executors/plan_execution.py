"""
Plan Execution Background Job Executor.

Executes AI-generated widget execution plans step by step.
Reuses existing execute_widget() infrastructure for minimal code.
"""
import logging
import asyncio
from typing import Dict, Any, Optional
from datetime import datetime

from app.background_jobs.executors import register_executor
from app.background_jobs.types import JobType, JobResult
from app.agents.widget_agents.widget_executor import execute_widget
from app.convex_toolkit.api.project_widgets_convex import get_all_project_widgets
from app.convex_toolkit.api.execution_plan_convex import update_plan_status
from app.agents.project_orchestration.plan_validator import validate_plan
from app.models.project_execution_models import ExecutionPlan, PlanStep

logger = logging.getLogger(__name__)


@register_executor(JobType.PLAN_EXECUTION)
async def execute_plan_background(
    user_id: str,
    payload: Dict[str, Any]
) -> Dict[str, Any]:
    """
    Execute project execution plan step by step.
    
    Args:
        user_id: User ID
        payload: {
            plan_id: str,
            project_id: str,
            steps: List[Dict],
            execute_immediately: bool
        }
        
    Returns:
        Job result with execution summary
    """
    plan_id = payload.get("plan_id")
    project_id = payload.get("project_id")
    steps = payload.get("steps", [])
    
    logger.info(
        f"[PLAN_EXEC] Starting plan execution - "
        f"plan: {plan_id}, steps: {len(steps)}"
    )
    
    start_time = datetime.now()
    completed_steps = []
    failed_steps = []
    output_ids = []
    
    # Mark plan as executing
    await update_plan_status(plan_id, "executing")
    
    # Validate plan before execution and build widget lookup
    widget_lookup = {}
    try:
        widgets_result = await get_all_project_widgets(project_id, user_id)
        if not widgets_result.success or not widgets_result.data:
            raise ValueError(f"Failed to get widgets: {widgets_result.error}")
        
        available_widgets = widgets_result.data
        
        # Build widget lookup by widget_id (template name)
        widget_lookup = {w.get("widget_id"): w for w in available_widgets if w.get("widget_id")}
        logger.info(f"[PLAN_EXEC] Built widget lookup with {len(widget_lookup)} widgets")
        
        # Build ExecutionPlan model for validation
        plan_steps = [
            PlanStep(
                widget_id=s.get("widgetId", ""),
                widget_title=s.get("widgetTitle", "Unknown Widget"),
                execution_order=s.get("executionOrder", 0),
                timing=s.get("timing", "now"),
                rationale=s.get("rationale", ""),
                expected_output=s.get("expectedOutput", ""),
                dependencies=s.get("dependencies", []),
                skip_recommended=s.get("skipRecommended", False)
            )
            for s in steps
        ]
        
        plan_model = ExecutionPlan(
            plan_id=plan_id,
            user_id=user_id,
            project_id=project_id,
            steps=plan_steps,
            total_estimated_duration_minutes=0
        )
        
        is_valid, validation_error = await validate_plan(plan_model, available_widgets)
        
        if not is_valid:
            logger.error(f"[PLAN_EXEC] Plan validation failed: {validation_error}")
            await update_plan_status(plan_id, "failed", {
                "error": f"Validation failed: {validation_error}",
                "validation_failed": True
            })
            return JobResult(
                success=False,
                data={"plan_id": plan_id},
                error=f"Plan validation failed: {validation_error}",
                duration_seconds=0.0
            ).__dict__
        
        logger.info(f"[PLAN_EXEC] Plan validation passed")
        
    except Exception as validation_exc:
        logger.error(f"[PLAN_EXEC] Validation exception: {validation_exc}", exc_info=True)
        # Continue execution even if validation fails (degraded mode)
    
    try:
        # Execute each step in order
        for i, step in enumerate(steps, 1):
            widget_id = step.get("widgetId")
            timing = step.get("timing", "now")
            rationale = step.get("rationale", "")
            skip_recommended = step.get("skipRecommended", False)
            
            logger.info(
                f"[PLAN_EXEC] Step {i}/{len(steps)} - "
                f"widget: {widget_id}, timing: {timing}, skip: {skip_recommended}"
            )
            
            # Skip if recommended
            if skip_recommended:
                logger.info(f"[PLAN_EXEC] Skipping step {i} - AI recommended skip")
                continue
            
            # Handle timing delays
            if timing != "now":
                delay_seconds = _parse_timing(timing)
                if delay_seconds > 0:
                    logger.info(f"[PLAN_EXEC] Waiting {delay_seconds}s before step {i}")
                    await asyncio.sleep(delay_seconds)
            
            # Get widget config from lookup (widget_id is template name, not Convex ID)
            widget = widget_lookup.get(widget_id)
            if not widget:
                logger.error(f"[PLAN_EXEC] Widget not found in lookup: {widget_id}")
                failed_steps.append({
                    "step": i,
                    "widget_id": widget_id,
                    "error": f"Widget template '{widget_id}' not found in project"
                })
                continue
            
            # Execute widget using existing infrastructure
            try:
                # Use the actual Convex widget ID (not template name)
                actual_widget_id = widget.get("_id") or widget.get("id") or widget_id
                
                result = await execute_widget(
                    widget_id=actual_widget_id,
                    widget_config=widget,
                    user_id=user_id,
                    project_id=project_id,
                    execution_prompt=None  # Use widget's default prompt
                )
                
                output_id = result.get("output_id")
                if output_id:
                    output_ids.append(output_id)
                
                completed_steps.append({
                    "step": i,
                    "widget_id": widget_id,
                    "output_id": output_id,
                    "rationale": rationale
                })
                
                logger.info(f"[PLAN_EXEC] Step {i} completed - output: {output_id}")
                
            except Exception as e:
                logger.error(f"[PLAN_EXEC] Step {i} failed: {e}", exc_info=True)
                failed_steps.append({
                    "step": i,
                    "widget_id": widget_id,
                    "error": str(e)
                })
                # Continue with next step even if this one failed
        
        # Calculate duration
        duration = (datetime.now() - start_time).total_seconds()
        
        # Prepare result summary
        success = len(failed_steps) == 0
        result_data = {
            "plan_id": plan_id,
            "total_steps": len(steps),
            "completed": len(completed_steps),
            "failed": len(failed_steps),
            "output_ids": output_ids,
            "completed_steps": completed_steps,
            "failed_steps": failed_steps,
            "duration_seconds": duration
        }
        
        logger.info(
            f"[PLAN_EXEC] Plan execution complete - "
            f"plan: {plan_id}, completed: {len(completed_steps)}/{len(steps)}, "
            f"failed: {len(failed_steps)}, duration: {duration:.1f}s"
        )
        
        # Update plan status to completed or failed
        final_status = "completed" if success else "failed"
        await update_plan_status(plan_id, final_status, result_data)
        
        return JobResult(
            success=success,
            data=result_data,
            error=f"{len(failed_steps)} steps failed" if failed_steps else None,
            duration_seconds=duration
        ).__dict__
        
    except Exception as e:
        error_msg = f"Plan execution error: {str(e)}"
        logger.error(f"[PLAN_EXEC] {error_msg}", exc_info=True)
        
        duration = (datetime.now() - start_time).total_seconds()
        
        # Mark plan as failed
        await update_plan_status(plan_id, "failed", {
            "error": error_msg,
            "completed": len(completed_steps),
            "failed": len(failed_steps)
        })
        
        return JobResult(
            success=False,
            data={
                "plan_id": plan_id,
                "completed": len(completed_steps),
                "failed": len(failed_steps),
                "output_ids": output_ids
            },
            error=error_msg,
            duration_seconds=duration
        ).__dict__


def _parse_timing(timing: str) -> int:
    """
    Parse timing string to seconds delay.
    
    Examples:
        "now" -> 0
        "in_5_minutes" -> 300
        "in_2_hours" -> 7200
        
    Returns:
        Delay in seconds
    """
    if timing == "now":
        return 0
    
    # Parse "in_X_minutes" or "in_X_hours"
    timing = timing.lower().replace("in_", "")
    
    if "_minutes" in timing:
        minutes = int(timing.split("_")[0])
        return minutes * 60
    
    if "_hours" in timing:
        hours = int(timing.split("_")[0])
        return hours * 3600
    
    # Default: no delay
    return 0

