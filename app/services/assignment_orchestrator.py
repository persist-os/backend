"""
Assignment Orchestrator Service

SIMPLIFIED: Just a job queue wrapper for widget execution.
The decision engine is the brain, orchestrator is the dumb executor.

Key Features:
- Queue widget executions (trigger background jobs)
- Callback to decision engine when widgets complete
"""
import logging
import asyncio
from typing import Dict, Any, Optional

from app.background_jobs.job_trigger import trigger_background_job
from app.background_jobs.types.job_types import JobType, JobPriority, WidgetExecutionPayload
from app.convex_toolkit.api.project_widgets_convex import get_all_project_widgets
from app.utils.widget_helpers import extract_widget_id

logger = logging.getLogger(__name__)


# Singleton instance management
_orchestrator_instance: Optional['AssignmentOrchestrator'] = None
_orchestrator_lock = asyncio.Lock()


async def get_orchestrator() -> 'AssignmentOrchestrator':
    """Get singleton orchestrator instance (LAW IV - Atomicity)."""
    global _orchestrator_instance
    
    if _orchestrator_instance is None:
        async with _orchestrator_lock:
            if _orchestrator_instance is None:
                _orchestrator_instance = AssignmentOrchestrator()
    
    return _orchestrator_instance


class AssignmentOrchestrator:
    """
    SIMPLIFIED: Dumb job queue wrapper.
    Decision engine handles all logic (budget, decisions, transitions).
    Orchestrator just queues jobs.
    """
    
    def __init__(self):
        """Initialize orchestrator."""
        logger.info("[ORCHESTRATOR] Simplified orchestrator created")
    
    async def start_assignment(
        self,
        project_id: str,
        user_id: str
    ) -> Dict[str, Any]:
        """
        Queue all ready widgets for execution.
        
        SIMPLE: Just queue jobs. Decision engine handles everything else.
        
        Args:
            project_id: Project ID
            user_id: User ID
        
        Returns:
            Dict with queued count
        """
        logger.info(f"[ORCHESTRATOR] Queueing widgets for project {project_id}")
        
        try:
            # 1. Get all widgets
            widgets_response = await get_all_project_widgets(project_id, user_id)
            
            if not widgets_response or not widgets_response.success:
                logger.error(f"[ORCHESTRATOR] Failed to get widgets: {widgets_response.error if widgets_response else 'No response'}")
                return {
                    "success": False,
                    "error": "Failed to retrieve widgets"
                }
            
            widgets = widgets_response.data or []
            
            if not widgets:
                logger.info(f"[ORCHESTRATOR] No widgets found for project {project_id}")
                return {
                    "success": True,
                    "queued_count": 0
                }
            
            # 2. Queue all widgets with status "ready" or "pending"
            queued_count = 0
            failed_count = 0
            
            for widget in widgets:
                status = widget.get("status", "pending")
            
                # Only queue if ready or pending
                if status not in ["ready", "pending"]:
                    continue
                
                # Extract widget ID
                try:
                    widget_id = extract_widget_id(widget)
                except ValueError as e:
                    logger.warning(f"[ORCHESTRATOR] Skipping widget: {e}")
                    failed_count += 1
                    continue
                
                # Get conversation_id from project (stored when conversation is created)
                from app.convex_toolkit.api.projects import get_project_by_id
                project = await get_project_by_id(project_id, user_id)
                if not project:
                    logger.warning(f"[ORCHESTRATOR] Project {project_id} not found, skipping widget")
                    failed_count += 1
                    continue
                
                conversation_id = project.get("conversationId")
                if not conversation_id:
                    logger.warning(f"[ORCHESTRATOR] Project {project_id} has no conversationId, skipping widget")
                    failed_count += 1
                    continue
                
                # Create payload
                payload = WidgetExecutionPayload(
                    widget_id=widget_id,
                    user_id=user_id,
                    project_id=project_id,
                    conversation_id=conversation_id,  # From project (stored when conversation created)
                    scheduled=False,
                    execution_prompt=None
                )
                
                # Queue widget
                try:
                    job_id = await trigger_background_job(
                        job_type=JobType.WIDGET_EXECUTION,
                        user_id=user_id,
                        payload=payload.__dict__,
                        priority=JobPriority.NORMAL
                    )
                    
                    if job_id:
                        queued_count += 1
                        logger.info(f"[ORCHESTRATOR] Queued widget {widget_id} as job {job_id}")
                    else:
                        failed_count += 1
                        logger.error(f"[ORCHESTRATOR] Failed to queue widget {widget_id}")
                        
                except Exception as e:
                    failed_count += 1
                    logger.error(f"[ORCHESTRATOR] Error queuing widget {widget_id}: {e}", exc_info=True)
            
            logger.info(f"[ORCHESTRATOR] Queued {queued_count} widgets, {failed_count} failed")
            
            return {
                "success": True,
                "queued_count": queued_count,
                "failed_count": failed_count
            }
            
        except Exception as e:
            logger.error(f"[ORCHESTRATOR] Failed to start assignment: {e}", exc_info=True)
            return {
                "success": False,
                "error": str(e)
            }
    
    async def on_widget_completed(
        self,
        project_id: str,
        widget_id: str,
        user_id: str
    ):
        """
        Called when a widget completes. Trigger decision engine to decide next action.
        
        This is the callback that keeps the "living project" alive.
        
        Args:
            project_id: Project ID
            widget_id: Completed widget ID
            user_id: User ID
        """
        logger.info(f"[ORCHESTRATOR] Widget {widget_id} completed in project {project_id}")
        
        # NOTE: Decision engine removed - orchestrator now handles widget decisions via PostAction
        logger.info(f"[ORCHESTRATOR] Widget processing complete - orchestrator will handle next actions")


# Legacy function for backward compatibility
def get_assignment_orchestrator() -> AssignmentOrchestrator:
    """
    Get singleton orchestrator instance (synchronous).
    
    DEPRECATED: Use get_orchestrator() instead for async access.
    Kept for backward compatibility with existing routes.
    """
    global _orchestrator_instance
    if _orchestrator_instance is None:
        _orchestrator_instance = AssignmentOrchestrator()
    return _orchestrator_instance
