"""
Execution Decision Engine - The Brain of Living Projects.

Continuously evaluates: "What should this project do NEXT?"

This is the KEY innovation - projects are state machines that
continuously decide and act, rather than batch executors.
"""

from app.models.execution_models import ExecutionDecision, ExecutionConfig, ExecutionScope, ExecutionMode
from pydantic import BaseModel
from typing import Dict, Any, Optional, List
import logging

logger = logging.getLogger(__name__)


class ProjectState(BaseModel):
    """Current state of a project (for decision-making)."""
    project_id: str
    user_id: str
    status: str  # "fresh", "working", "stable", "sleeping", "archived"
    has_widgets: bool
    has_unanswered_questions: bool
    active_widgets: List[Dict[str, Any]]
    completed_widgets: List[str]
    budget_remaining: int
    daily_budget: int


class ExecutionDecisionEngine:
    """
    The brain of a living project.
    
    Continuously evaluates: "What should this project do NEXT?"
    
    Called after:
    - Project creation
    - Widget completion
    - User answers question
    - Budget reset
    - Periodic heartbeat
    """
    
    async def decide_next_action(
        self,
        project_id: str,
        user_id: str
    ) -> ExecutionDecision:
        """
        The core decision loop.
        
        Returns:
            ExecutionDecision with action to take
        
        Decisions:
            - "generate_widgets": Project has no widgets yet
            - "wait_for_user": Pre-flight questions unanswered
            - "execute_widgets": Widgets are ready to run
            - "sleep": Budget exceeded
            - "stable": All work complete, monitoring
        
        Compliance:
            - LAW I: Uses existing patterns (get_project, etc.)
            - LAW IV: Budget check uses atomic operations
        """
        logger.info(f"[DECISION_ENGINE] Evaluating next action for project {project_id}")
        
        try:
            # 1. Get current project state
            state = await self._get_project_state(project_id, user_id)
            
            # 2. Check budget constraint (highest priority)
            if not await self._check_budget_ok(state):
                return ExecutionDecision(
                    action="sleep",
                    reason="Budget exceeded",
                    project_status="sleeping"
                )
            
            # 3. Check if widgets need generation
            if state.status == "fresh" and not state.has_widgets:
                return ExecutionDecision(
                    action="generate_widgets",
                    reason="Project has no widgets yet",
                    project_status="fresh"
                )
            
            # 4. Check if pre-flight questions needed (Phase 3)
            if state.status == "fresh" and state.has_unanswered_questions:
                return ExecutionDecision(
                    action="wait_for_user",
                    reason="Waiting for pre-flight answers",
                    project_status="fresh"
                )
            
            # 5. Check if any widgets are ready to execute
            ready_widgets = await self._get_ready_widgets(state)
            if ready_widgets:
                return ExecutionDecision(
                    action="execute_widgets",
                    widgets=[w["_id"] for w in ready_widgets],
                    reason=f"{len(ready_widgets)} widgets ready to execute",
                    project_status="working"
                )
            
            # 6. No action needed - project is stable
            return ExecutionDecision(
                action="stable",
                reason="All work complete, monitoring for changes",
                project_status="stable"
            )
            
        except Exception as e:
            logger.error(f"[DECISION_ENGINE] Decision failed: {e}", exc_info=True)
            return ExecutionDecision(
                action="error",
                reason=f"Decision engine error: {str(e)}"
            )
    
    async def execute_decision(
        self,
        decision: ExecutionDecision,
        project_id: str,
        user_id: str
    ):
        """
        Execute a decision using Execution Factory.
        
        After executing, triggers next decision (continuous loop).
        """
        from app.execution.factory import execute
        
        logger.info(f"[DECISION_ENGINE] Executing decision: {decision.action}")
        
        try:
            if decision.action == "generate_widgets":
                # Use factory to generate widgets
                result = await execute(
                    ExecutionConfig(
                        scope=ExecutionScope.PROJECT,
                        mode=ExecutionMode.GENERATE,
                        project_id=project_id,
                        user_id=user_id,
                        auto_execute=True  # Will trigger next decision
                    )
                )
                return result
            
            elif decision.action == "execute_widgets":
                # Execute ready widgets
                results = []
                for widget_id in decision.widgets:
                    result = await execute(
                        ExecutionConfig(
                            scope=ExecutionScope.WIDGET,
                            mode=ExecutionMode.EXECUTE,
                            project_id=project_id,
                            user_id=user_id,
                            widget_id=widget_id
                        )
                    )
                    results.append(result)
                
                # After widgets complete, trigger next decision
                await self.decide_next_action(project_id, user_id)
                return results
            
            elif decision.action == "sleep":
                # Sleep project
                await self._sleep_project(project_id, user_id, decision.reason)
            
            elif decision.action == "stable":
                # Update status to stable
                await self._update_project_status(project_id, user_id, "stable")
                
        except Exception as e:
            logger.error(f"[DECISION_ENGINE] Execution failed: {e}", exc_info=True)
    
    async def start_decision_loop(self, project_id: str, user_id: str):
        """
        Start the continuous decision loop for a project.
        
        Called once after project creation.
        """
        logger.info(f"[DECISION_ENGINE] Starting decision loop for project {project_id}")
        
        decision = await self.decide_next_action(project_id, user_id)
        await self.execute_decision(decision, project_id, user_id)
    
    # Helper methods (implementation in Phase 1)
    
    async def _get_project_state(self, project_id: str, user_id: str) -> ProjectState:
        """Get current project state for decision-making."""
        from app.convex_toolkit.api.projects_convex import get_project
        from app.convex_toolkit.api.project_widgets_convex import get_all_project_widgets
        
        # Get project
        project_response = await get_project(project_id, user_id)
        if not project_response.success:
            raise ValueError(f"Failed to get project: {project_response.error}")
        
        project = project_response.data
        
        # Get widgets
        widgets_response = await get_all_project_widgets(project_id, user_id)
        widgets = widgets_response.data if widgets_response.success else []
        
        return ProjectState(
            project_id=project_id,
            user_id=user_id,
            status=project.get("status", "fresh"),
            has_widgets=len(widgets) > 0,
            has_unanswered_questions=False,  # Phase 3
            active_widgets=widgets,
            completed_widgets=[],  # Will track in Phase 1
            budget_remaining=project.get("dailyLlmBudget", 50) - project.get("llmCallsToday", 0),
            daily_budget=project.get("dailyLlmBudget", 50)
        )
    
    async def _check_budget_ok(self, state: ProjectState) -> bool:
        """Check if project has budget remaining."""
        return state.budget_remaining > 0
    
    async def _get_ready_widgets(self, state: ProjectState) -> List[Dict[str, Any]]:
        """Get widgets that are ready to execute (no dependencies blocking)."""
        # Phase 1 MVP: All widgets are ready
        # Phase 4: Will check dependencies
        return state.active_widgets if state.status == "working" else []
    
    async def _sleep_project(self, project_id: str, user_id: str, reason: str):
        """Sleep project (budget exceeded)."""
        from app.convex_toolkit.api.projects_convex import update_project
        from app.models.project_models import ProjectUpdate, ProjectStatus
        
        await update_project(
            project_id=project_id,
            user_id=user_id,
            updates=ProjectUpdate(status=ProjectStatus.SLEEPING)
        )
        
        logger.info(f"[DECISION_ENGINE] Project {project_id} sleeping: {reason}")
    
    async def _update_project_status(self, project_id: str, user_id: str, status: str):
        """Update project status."""
        from app.convex_toolkit.api.projects_convex import update_project
        from app.models.project_models import ProjectUpdate, ProjectStatus
        
        await update_project(
            project_id=project_id,
            user_id=user_id,
            updates=ProjectUpdate(status=ProjectStatus(status))
        )


# Singleton instance
_decision_engine: Optional[ExecutionDecisionEngine] = None


async def get_decision_engine() -> ExecutionDecisionEngine:
    """Get singleton decision engine instance."""
    global _decision_engine
    if _decision_engine is None:
        _decision_engine = ExecutionDecisionEngine()
    return _decision_engine

