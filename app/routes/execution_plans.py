"""
Execution Plan Routes

Thin wrapper routes following established patterns.
Delegates to runner for orchestration.
"""

import logging
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel
from typing import Optional

from app.auth.auth_service import auth_service
from app.agents.project_orchestration.runner import PlanGeneratorRunner
from app.convex_toolkit.api.execution_plan_convex import save_execution_plan
from app.background_jobs.job_trigger import trigger_background_job
from app.background_jobs.types.job_types import JobType, JobPriority

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/execution-plans", tags=["execution-plans"])


class GeneratePlanRequest(BaseModel):
    """Request to generate execution plan."""
    project_id: str
    project_name: str
    project_domain: str
    save_to_db: Optional[bool] = True


@router.post("/generate")
async def generate_plan_endpoint(
    request: GeneratePlanRequest,
    http_request: Request
):
    """
    Generate AI execution plan for project.
    
    This is a THIN WRAPPER that:
    1. Authenticates the user
    2. Delegates to the runner for orchestration
    3. Optionally saves to database
    """
    try:
        # Authenticate
        auth_result = await auth_service.authenticate_request(http_request)
        user_id = auth_result.get("user_id") if isinstance(auth_result, dict) else str(auth_result)
        
        logger.info(f"[ExecutionPlan] Generating plan - user: {user_id}, project: {request.project_id}")
        
        # Delegate to runner
        runner = PlanGeneratorRunner()
        result = await runner.generate_plan(
            user_id=user_id,
            project_id=request.project_id,
            project_name=request.project_name,
            project_domain=request.project_domain
        )
        
        if not result.success:
            return {"success": False, "error": result.error or "Failed to generate plan"}
        
        # Save to DB if requested (returns Convex _id)
        plan_id = None
        if request.save_to_db and result.plan:
            save_result = await save_execution_plan(result.plan)
            if not save_result.success:
                logger.warning(f"[ExecutionPlan] Save failed: {save_result.error}")
            else:
                # Extract planId from response data
                plan_id = save_result.data.get("planId") if isinstance(save_result.data, dict) else save_result.data
                logger.info(f"[ExecutionPlan] Saved with ID: {plan_id}")
        
        # Build response with plan_id embedded in plan object
        plan_dict = result.plan.model_dump(by_alias=True) if result.plan else None
        if plan_dict and plan_id:
            plan_dict["planId"] = plan_id  # Add planId to plan object for frontend
        
        return {
            "success": True,
            "plan": plan_dict,
            "plan_id": plan_id  # Also at root for backward compatibility
        }
        
    except Exception as e:
        logger.error(f"[ExecutionPlan] Generation failed: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


class ExecutePlanRequest(BaseModel):
    """Request to execute a plan."""
    project_id: str
    plan_id: str
    steps: list  # Raw list - frontend structure differs from PlanStep
    execute_immediately: Optional[bool] = True


@router.post("/execute")
async def execute_plan_endpoint(
    http_request: Request
):
    """Trigger background execution of a plan."""
    try:
        # Authenticate
        auth_result = await auth_service.authenticate_request(http_request)
        user_id = auth_result.get("user_id") if isinstance(auth_result, dict) else str(auth_result)
        
        # Parse body and log what we receive
        body = await http_request.json()
        logger.info(f"[ExecutionPlan] Received body: {body}")
        
        # Validate with Pydantic manually to see exact error
        try:
            request = ExecutePlanRequest(**body)
        except Exception as validation_error:
            logger.error(f"[ExecutionPlan] Validation error: {validation_error}")
            raise HTTPException(status_code=422, detail=str(validation_error))
        
        logger.info(f"[ExecutionPlan] Triggering execution - user: {user_id}, plan: {request.plan_id}")
        
        # Trigger background job
        job_id = await trigger_background_job(
            job_type=JobType.PLAN_EXECUTION,
            user_id=user_id,
            payload={
                "plan_id": request.plan_id,
                "project_id": request.project_id,
                "user_id": user_id,
                "steps": request.steps,
                "execute_immediately": request.execute_immediately
            },
            priority=JobPriority.NORMAL
        )
        
        logger.info(f"[ExecutionPlan] Execution job queued: {job_id}")
        return {"success": True, "job_id": job_id}
        
    except Exception as e:
        logger.error(f"[ExecutionPlan] Execution failed: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))
