"""
Execution Plan Routes

Minimal API routes for plan generation.
"""

import logging
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import Optional

from app.agents.project_orchestration.plan_generator import generate_execution_plan
from app.convex_toolkit.api.execution_plan_convex import save_execution_plan

logger = logging.getLogger(__name__)

router = APIRouter()


class GeneratePlanRequest(BaseModel):
    """Request to generate execution plan."""
    user_id: str
    project_id: str
    project_name: str
    project_domain: str
    save_to_db: Optional[bool] = True


@router.post("/execution-plans/generate")
async def generate_plan_endpoint(request: GeneratePlanRequest):
    """
    Generate AI execution plan for project.
    
    Returns generated plan (optionally saves to DB).
    """
    try:
        logger.info(f"[ExecutionPlan] Generating plan for project {request.project_id}")
        
        # Generate plan using AI
        result = await generate_execution_plan(
            user_id=request.user_id,
            project_id=request.project_id,
            project_name=request.project_name,
            project_domain=request.project_domain
        )
        
        if not result.success or not result.plan:
            return {
                "success": False,
                "error": result.error or "Failed to generate plan"
            }
        
        # Optionally save to database
        if request.save_to_db:
            save_result = await save_execution_plan(result.plan)
            if not save_result.success:
                logger.warning(f"Plan generated but save failed: {save_result.error}")
        
        # Return plan data
        plan_dict = result.plan.model_dump(by_alias=True)
        
        return {
            "success": True,
            "plan": plan_dict
        }
        
    except Exception as e:
        logger.error(f"[ExecutionPlan] Generation failed: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))

