"""
Assignment Execution Routes

API endpoints for controlling assignment (project) execution.
Backend uses "project" naming, but these are "assignments" to users.
"""
import logging
from fastapi import APIRouter, Request, HTTPException
from pydantic import BaseModel, Field
from typing import Optional

from app.auth.auth_service import auth_service
from app.services.assignment_orchestrator import get_assignment_orchestrator

logger = logging.getLogger(__name__)

# Backend uses "projects" path, but represents "assignments" to users
router = APIRouter(prefix="/api/v1/projects", tags=["assignment-execution"])


class StartAssignmentRequest(BaseModel):
    """Request to start assignment execution."""
    assignment_goal: Optional[str] = Field(None, description="User's goal for assignment")


class AnswerWidgetQuestionRequest(BaseModel):
    """Request to answer widget question."""
    answer: str = Field(..., description="User's answer to widget question")
    project_id: str = Field(..., description="Project ID (assignment) for the widget")


@router.post("/{project_id}/start")
async def start_assignment(
    project_id: str,
    request: StartAssignmentRequest,
    http_request: Request
):
    """
    Start assignment execution.
    
    Dynamically assigns artifacts, queues all widgets in parallel.
    """
    try:
        logger.info(f"[START_ASSIGNMENT] Received request for project {project_id}")
        logger.info(f"[START_ASSIGNMENT] Request body: {request.dict()}")
        
        # Auth
        auth_result = await auth_service.authenticate_request(http_request)
        user_id = auth_result.get("user_id") if isinstance(auth_result, dict) else str(auth_result)
        
        if not user_id:
            logger.error(f"[START_ASSIGNMENT] Authentication failed for project {project_id}")
            raise HTTPException(status_code=401, detail="User not authenticated")
        
        logger.info(f"[START_ASSIGNMENT] Authenticated user: {user_id}")
        
        # Get orchestrator
        orchestrator = get_assignment_orchestrator()
        logger.info(f"[START_ASSIGNMENT] Got orchestrator, calling start_assignment()")
        
        # Start assignment (project in backend)
        result = await orchestrator.start_assignment(
            project_id=project_id,
            user_id=user_id,
            assignment_goal=request.assignment_goal
        )
        
        logger.info(f"[START_ASSIGNMENT] Orchestrator result: {result}")
        
        if not result.get("success"):
            raise HTTPException(
                status_code=500,
                detail=result.get("error", "Failed to start assignment")
            )
        
        return {
            "success": True,
            "data": result
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[PROJECT_EXECUTION] Start failed: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/{project_id}/pause")
async def pause_assignment(
    project_id: str,
    http_request: Request
):
    """
    Pause assignment execution.
    
    All widgets pause gracefully.
    """
    try:
        # Auth
        auth_result = await auth_service.authenticate_request(http_request)
        user_id = auth_result.get("user_id") if isinstance(auth_result, dict) else str(auth_result)
        
        if not user_id:
            raise HTTPException(status_code=401, detail="User not authenticated")
        
        orchestrator = get_assignment_orchestrator()
        result = await orchestrator.pause_assignment(project_id, user_id)
        
        return {"success": True, "data": result}
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[PROJECT_EXECUTION] Pause failed: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/{project_id}/resume")
async def resume_assignment(
    project_id: str,
    http_request: Request
):
    """
    Resume paused assignment.
    
    All widgets resume execution.
    """
    try:
        # Auth
        auth_result = await auth_service.authenticate_request(http_request)
        user_id = auth_result.get("user_id") if isinstance(auth_result, dict) else str(auth_result)
        
        if not user_id:
            raise HTTPException(status_code=401, detail="User not authenticated")
        
        orchestrator = get_assignment_orchestrator()
        result = await orchestrator.resume_assignment(project_id, user_id)
        
        return {"success": True, "data": result}
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[PROJECT_EXECUTION] Resume failed: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/{project_id}/status")
async def get_assignment_status(
    project_id: str,
    http_request: Request
):
    """
    Get current assignment status.
    
    Returns aggregated widget statuses, artifact statuses, and user input needs.
    """
    try:
        # Auth
        auth_result = await auth_service.authenticate_request(http_request)
        user_id = auth_result.get("user_id") if isinstance(auth_result, dict) else str(auth_result)
        
        if not user_id:
            raise HTTPException(status_code=401, detail="User not authenticated")
        
        orchestrator = get_assignment_orchestrator()
        status = await orchestrator.get_assignment_status(project_id, user_id)
        
        return {
            "success": True,
            "data": status.dict()
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[PROJECT_EXECUTION] Status check failed: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/{project_id}/wake")
async def wake_project(
    project_id: str,
    http_request: Request
):
    """
    Wake sleeping project.
    
    Resets llmCallsToday to 0 and sets status to "working".
    Resumes all widgets.
    """
    try:
        # Auth
        auth_result = await auth_service.authenticate_request(http_request)
        user_id = auth_result.get("user_id") if isinstance(auth_result, dict) else str(auth_result)
        
        if not user_id:
            raise HTTPException(status_code=401, detail="User not authenticated")
        
        from app.convex_toolkit.api.projects_convex import update_project
        from app.models.project_models import ProjectStatus, ProjectUpdate
        from datetime import datetime
        
        # Reset budget and change status to "working" (using Pydantic model for type safety)
        update_model = ProjectUpdate(
            status=ProjectStatus.WORKING,
            llm_calls_today=0,
            budget_last_reset=int(datetime.now().timestamp() * 1000)
        )
        update_response = await update_project(
            project_id=project_id,
            user_id=user_id,
            updates=update_model
        )
        
        if not update_response.success:
            raise HTTPException(
                status_code=500,
                detail=f"Failed to wake project: {update_response.error}"
            )
        
        # Trigger decision engine to resume autonomous execution
        from app.services.project_decision_engine import get_decision_engine
        engine = await get_decision_engine()
        await engine.start_decision_loop(project_id, user_id)
        
        return {
            "success": True, 
            "data": {
                "project_id": project_id,
                "status": "working",
                "decision_loop_started": True
            }
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[PROJECT_EXECUTION] Wake failed: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/widgets/{widget_id}/answer")
async def answer_widget_question(
    widget_id: str,
    request: AnswerWidgetQuestionRequest,
    http_request: Request
):
    """
    Answer widget question.
    
    Widget resumes automatically after receiving answer.
    Requires project_id in request body to identify assignment.
    
    Also decrements Redis pending questions counter for backend state tracking.
    """
    try:
        logger.info(f"[ANSWER_QUESTION] Received answer for widget {widget_id}")
        
        # Auth
        auth_result = await auth_service.authenticate_request(http_request)
        user_id = auth_result.get("user_id") if isinstance(auth_result, dict) else str(auth_result)
        
        if not user_id:
            raise HTTPException(status_code=401, detail="User not authenticated")
        
        # Get project_id from request body
        project_id = request.dict().get("project_id")
        if not project_id:
            raise HTTPException(
                status_code=400,
                detail="project_id required in request body"
            )
        
        logger.info(f"[ANSWER_QUESTION] Answering for project {project_id}, widget {widget_id}")
        
        orchestrator = get_assignment_orchestrator()
        result = await orchestrator.handle_widget_question(
            widget_id=widget_id,
            answer=request.answer,
            user_id=user_id,
            project_id=project_id
        )
        
        if not result.get("success"):
            raise HTTPException(
                status_code=404,
                detail=result.get("error", "Failed to handle answer")
            )
        
        # ✅ Decrement Redis pending questions counter
        try:
            from app.rate_limiter.redis_client import execute_with_retry
            
            pending_questions_key = f"assignment:pending_questions:{project_id}"
            current_count = await execute_with_retry(
                lambda redis_client: redis_client.get(pending_questions_key)
            )
            
            if current_count:
                count = int(current_count.decode('utf-8') if isinstance(current_count, bytes) else current_count)
                if count > 0:
                    await execute_with_retry(
                        lambda redis_client: redis_client.decr(pending_questions_key)
                    )
                    logger.info(f"[ANSWER_QUESTION] Decremented Redis counter for project {project_id}")
        except Exception as redis_error:
            logger.warning(f"[ANSWER_QUESTION] Failed to decrement Redis counter: {redis_error}")
            # Don't fail the request if Redis update fails
        
        return {"success": True, "data": result}
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[PROJECT_EXECUTION] Answer failed: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))

