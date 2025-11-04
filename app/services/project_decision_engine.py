"""
Project Decision Engine Service

Autonomous decision-making engine for Living Projects.
Makes projects self-managing by deciding and executing next actions.

Key Features:
- Autonomous "what's next?" decision-making
- Budget-aware execution
- Graceful transitions between states (working → stable → sleeping)
- Integration with existing orchestrator for widget execution

Decision Flow:
1. Check project status and context
2. Decide next action (execute widgets, coordinate, sleep, stable)
3. Execute decision
4. Loop until stable or sleeping
"""
import logging
import asyncio
from typing import Dict, Any, List, Optional
from dataclasses import dataclass
from datetime import datetime

from app.convex_toolkit.api.projects_convex import get_project, update_project
from app.convex_toolkit.api.project_widgets_convex import get_all_project_widgets
from app.convex_toolkit.api.chat_convex import (
    add_message_to_conversation,
    get_or_create_project_conversation
)
from app.models.project_models import ProjectStatus, ProjectUpdate
from app.services.assignment_orchestrator import get_orchestrator

logger = logging.getLogger(__name__)


# Singleton instance management (LAW IV - Atomicity)
_decision_engine_instance: Optional['ProjectDecisionEngine'] = None
_decision_engine_lock = asyncio.Lock()


async def get_decision_engine() -> 'ProjectDecisionEngine':
    """
    Get singleton decision engine instance.
    Thread-safe initialization using asyncio.Lock.
    """
    global _decision_engine_instance
    
    if _decision_engine_instance is None:
        async with _decision_engine_lock:
            if _decision_engine_instance is None:
                _decision_engine_instance = ProjectDecisionEngine()
    
    return _decision_engine_instance


@dataclass
class ProjectDecision:
    """Decision about what action to take next for a project."""
    action: str  # "execute_widgets", "coordinate_widgets", "go_stable", "go_sleeping", "stay_sleeping"
    reason: str  # Human-readable reason for decision
    context: Dict[str, Any]  # Additional context for action execution
    priority: str = "normal"  # "high", "normal", "low"


class ProjectDecisionEngine:
    """
    Autonomous decision engine for Living Projects.
    
    Follows singleton pattern like assignment_orchestrator.py.
    Uses toolkit functions for all Convex operations (LAW II).
    """
    
    def __init__(self):
        """Initialize decision engine."""
        logger.info("[DECISION_ENGINE] Decision engine initialized")
    
    async def start_decision_loop(
        self,
        project_id: str,
        user_id: str
    ) -> None:
        """
        Start autonomous decision loop for a project.
        
        This is the main entry point called by:
        - runner.py after widget generation
        - assignment_orchestrator.py after widget completion
        - wake endpoint when user wakes project
        
        Args:
            project_id: Project ID (Convex ID)
            user_id: User ID
        
        Interface Contract for Antigua:
            from app.services.project_decision_engine import get_decision_engine
            engine = get_decision_engine()
            await engine.start_decision_loop(project_id, user_id)
        """
        logger.info(f"[DECISION_ENGINE] ========== START DECISION LOOP ==========")
        logger.info(f"[DECISION_ENGINE] project_id: {project_id}")
        logger.info(f"[DECISION_ENGINE] user_id: {user_id}")
        
        try:
            # Loop until we reach a stable or sleeping state
            max_iterations = 10  # Prevent infinite loops
            iteration = 0
            
            while iteration < max_iterations:
                iteration += 1
                logger.info(f"[DECISION_ENGINE] Decision iteration {iteration}/{max_iterations}")
                
                # 1. Decide what to do next
                decision = await self.decide_next_action(project_id, user_id)
                
                logger.info(
                    f"[DECISION_ENGINE] Decision: {decision.action} - {decision.reason}"
                )
                
                # 2. Execute the decision
                await self.execute_decision(decision, project_id, user_id)
                
                # 3. Check if we should stop looping
                if decision.action in ["go_stable", "go_sleeping", "stay_sleeping"]:
                    logger.info(f"[DECISION_ENGINE] Reached terminal state: {decision.action}")
                    break
                
                # Small delay between iterations
                await asyncio.sleep(1)
            
            if iteration >= max_iterations:
                logger.warning(
                    f"[DECISION_ENGINE] Max iterations reached for project {project_id}"
                )
            
            logger.info(f"[DECISION_ENGINE] ========== END DECISION LOOP ==========")
            
        except Exception as e:
            logger.error(
                f"[DECISION_ENGINE] Error in decision loop for project {project_id}: {e}",
                exc_info=True
            )
    
    async def decide_next_action(
        self,
        project_id: str,
        user_id: str
    ) -> ProjectDecision:
        """
        Decide what action to take next for a project.
        
        Decision Logic:
        1. Check budget → if exceeded, sleep
        2. Check if project is already sleeping → stay sleeping
        3. Check for pending widgets → execute them
        4. Check if all work complete → go stable
        
        Args:
            project_id: Project ID (Convex ID)
            user_id: User ID
        
        Returns:
            ProjectDecision with action and context
        """
        try:
            # Get project data
            project_response = await get_project(project_id, user_id)
            
            if not project_response.success:
                logger.error(
                    f"[DECISION_ENGINE] Failed to get project: {project_response.error}"
                )
                return ProjectDecision(
                    action="go_stable",
                    reason="Failed to fetch project data (fail-safe)",
                    context={}
                )
            
            project = project_response.data
            current_status = project.get("status", "working")
            
            # 1. Check if already sleeping
            if current_status == ProjectStatus.SLEEPING.value:
                return ProjectDecision(
                    action="stay_sleeping",
                    reason="Project is sleeping (budget exceeded or user paused)",
                    context={"current_status": current_status}
                )
            
            # 2. Check budget
            budget_ok = await self._check_budget(project)
            if not budget_ok:
                return ProjectDecision(
                    action="go_sleeping",
                    reason="Daily LLM budget exceeded",
                    context={
                        "daily_budget": project.get("dailyLlmBudget", 50),
                        "calls_today": project.get("llmCallsToday", 0)
                    }
                )
            
            # 3. Check for pending widgets
            has_pending = await self._check_pending_widgets(project_id, user_id)
            
            if has_pending:
                return ProjectDecision(
                    action="execute_widgets",
                    reason="Found widgets pending execution",
                    context={"project_id": project_id}
                )
            
            # 4. No work to do - go stable
            return ProjectDecision(
                action="go_stable",
                reason="All widgets completed, no pending work",
                context={"current_status": current_status}
            )
            
        except Exception as e:
            logger.error(
                f"[DECISION_ENGINE] Error in decide_next_action: {e}",
                exc_info=True
            )
            # Fail-safe: go stable on errors
            return ProjectDecision(
                action="go_stable",
                reason=f"Error during decision-making (fail-safe): {str(e)}",
                context={}
            )
    
    async def execute_decision(
        self,
        decision: ProjectDecision,
        project_id: str,
        user_id: str
    ) -> None:
        """
        Execute a decision for a project.
        
        Actions:
        - execute_widgets: Trigger orchestrator to start widgets (with A2A coordination)
        - go_stable: Update project status to STABLE
        - go_sleeping: Update project status to SLEEPING + post alert
        - stay_sleeping: No action (already sleeping)
        
        Args:
            decision: The decision to execute
            project_id: Project ID (Convex ID)
            user_id: User ID
        """
        try:
            action = decision.action
            
            if action == "execute_widgets":
                # Check if widgets need to coordinate before execution
                coordination_pairs = await self._check_coordination_needed(
                    project_id,
                    user_id
                )
                
                if coordination_pairs:
                    logger.info(
                        f"[DECISION_ENGINE] Found {len(coordination_pairs)} coordination pairs"
                    )
                    await self._post_coordination_messages(
                        project_id,
                        user_id,
                        coordination_pairs
                    )
                
                # Then execute widgets
                await self._execute_widgets_action(project_id, user_id)
            
            elif action == "go_stable":
                await self._go_stable_action(project_id, user_id, decision.reason)
            
            elif action == "go_sleeping":
                await self._go_sleeping_action(
                    project_id, 
                    user_id, 
                    decision.context
                )
            
            elif action == "stay_sleeping":
                # No action needed - project already sleeping
                logger.info(f"[DECISION_ENGINE] Project {project_id} staying asleep")
            
            else:
                logger.warning(
                    f"[DECISION_ENGINE] Unknown action: {action}"
                )
            
        except Exception as e:
            logger.error(
                f"[DECISION_ENGINE] Error executing decision {decision.action}: {e}",
                exc_info=True
            )
    
    # ============================================================================
    # Helper Methods
    # ============================================================================
    
    async def _check_budget(self, project: Dict[str, Any]) -> bool:
        """
        Check if project has budget remaining.
        
        Args:
            project: Project data dict
        
        Returns:
            True if budget OK, False if exceeded
        """
        daily_budget = project.get("dailyLlmBudget", 50)
        calls_today = project.get("llmCallsToday", 0)
        
        budget_ok = calls_today < daily_budget
        
        logger.info(
            f"[DECISION_ENGINE] Budget check: {calls_today}/{daily_budget} "
            f"({'OK' if budget_ok else 'EXCEEDED'})"
        )
        
        return budget_ok
    
    async def _check_pending_widgets(
        self,
        project_id: str,
        user_id: str
    ) -> bool:
        """
        Check if project has any widgets pending execution.
        
        A widget is "pending" if:
        - status is "ready" or "pending"
        - Not yet completed
        
        Args:
            project_id: Project ID (Convex ID)
            user_id: User ID
        
        Returns:
            True if any widgets are pending, False otherwise
        """
        try:
            widgets_response = await get_all_project_widgets(project_id, user_id)
            
            if not widgets_response.success:
                logger.error(
                    f"[DECISION_ENGINE] Failed to get widgets: {widgets_response.error}"
                )
                return False
            
            widgets = widgets_response.data or []
            
            # Check for pending widgets
            pending_count = 0
            for widget in widgets:
                status = widget.get("status", "pending")
                if status in ["ready", "pending", "needs_input"]:
                    pending_count += 1
            
            logger.info(
                f"[DECISION_ENGINE] Found {pending_count} pending widgets "
                f"out of {len(widgets)} total"
            )
            
            return pending_count > 0
            
        except Exception as e:
            logger.error(
                f"[DECISION_ENGINE] Error checking pending widgets: {e}",
                exc_info=True
            )
            return False
    
    async def _execute_widgets_action(
        self,
        project_id: str,
        user_id: str
    ) -> None:
        """
        Execute widgets using the orchestrator.
        
        Updates project status to "working" then triggers orchestrator.
        
        Args:
            project_id: Project ID (Convex ID)
            user_id: User ID
        """
        logger.info(f"[DECISION_ENGINE] Executing widgets for project {project_id}")
        
        try:
            # 1. Update project status to "working"
            update_model = ProjectUpdate(status=ProjectStatus.WORKING)
            await update_project(project_id, user_id, update_model)
            
            # 2. Trigger orchestrator
            orchestrator = await get_orchestrator()
            result = await orchestrator.start_assignment(
                project_id=project_id,
                user_id=user_id
            )
            
            if result.get("success"):
                queued = result.get("queued_count", 0)
                logger.info(
                    f"[DECISION_ENGINE] Orchestrator queued {queued} widgets"
                )
            else:
                logger.error(
                    f"[DECISION_ENGINE] Orchestrator failed: {result.get('error')}"
                )
            
        except Exception as e:
            logger.error(
                f"[DECISION_ENGINE] Error executing widgets: {e}",
                exc_info=True
            )
    
    async def _go_stable_action(
        self,
        project_id: str,
        user_id: str,
        reason: str
    ) -> None:
        """
        Transition project to STABLE state.
        
        Stable means: All work complete, ready to resume anytime.
        
        Args:
            project_id: Project ID (Convex ID)
            user_id: User ID
            reason: Reason for going stable
        """
        logger.info(
            f"[DECISION_ENGINE] Transitioning project {project_id} to STABLE: {reason}"
        )
        
        try:
            # Update project status to STABLE
            update_model = ProjectUpdate(status=ProjectStatus.STABLE)
            response = await update_project(project_id, user_id, update_model)
            
            if response.success:
                logger.info(f"[DECISION_ENGINE] Project {project_id} is now STABLE")
            else:
                logger.error(
                    f"[DECISION_ENGINE] Failed to update status: {response.error}"
                )
            
        except Exception as e:
            logger.error(
                f"[DECISION_ENGINE] Error going stable: {e}",
                exc_info=True
            )
    
    async def _go_sleeping_action(
        self,
        project_id: str,
        user_id: str,
        context: Dict[str, Any]
    ) -> None:
        """
        Transition project to SLEEPING state and post alert.
        
        Sleeping means: Budget exceeded or user paused, needs intervention.
        
        Args:
            project_id: Project ID (Convex ID)
            user_id: User ID
            context: Context with budget info
        """
        daily_budget = context.get("daily_budget", 50)
        calls_today = context.get("calls_today", 0)
        
        logger.warning(
            f"[DECISION_ENGINE] Project {project_id} going to SLEEP: "
            f"Budget {calls_today}/{daily_budget}"
        )
        
        try:
            # 1. Update project status to SLEEPING
            update_model = ProjectUpdate(status=ProjectStatus.SLEEPING)
            response = await update_project(project_id, user_id, update_model)
            
            if not response.success:
                logger.error(
                    f"[DECISION_ENGINE] Failed to update status: {response.error}"
                )
                return
            
            # 2. Get or create project conversation
            conversation_response = await get_or_create_project_conversation(
                project_id=project_id,
                user_id=user_id
            )
            
            if not conversation_response.get("success"):
                logger.warning(
                    f"[DECISION_ENGINE] Could not get conversation, "
                    f"skipping budget alert message"
                )
                return
            
            conversation_id = conversation_response.get("conversationId")
            
            # 3. Post budget alert message
            alert_message = (
                f"⚠️ Daily LLM budget exceeded ({calls_today}/{daily_budget} calls). "
                f"Project is now sleeping. Add more budget in project settings to continue."
            )
            
            await add_message_to_conversation(
                conversation_id=conversation_id,
                user_id=user_id,
                message={
                    "text": alert_message,
                    "role": "assistant",
                    "type": "text",
                    "contentType": "budget_alert"
                }
            )
            
            logger.info(
                f"[DECISION_ENGINE] Posted budget alert to conversation {conversation_id}"
            )
            
        except Exception as e:
            logger.error(
                f"[DECISION_ENGINE] Error going to sleep: {e}",
                exc_info=True
            )
    
    async def _check_coordination_needed(
        self,
        project_id: str,
        user_id: str
    ) -> Optional[List[Dict[str, str]]]:
        """
        Check if widgets need to coordinate before execution.
        
        A2A coordination is needed when:
        - Widget B depends on output from Widget A
        - Both widgets are about to execute
        - This is their first time coordinating
        
        Args:
            project_id: Project ID (Convex ID)
            user_id: User ID
        
        Returns:
            List of coordination pairs [{from_widget, to_widget, message}]
            or None if no coordination needed
        """
        try:
            # Get all widgets for the project
            widgets_response = await get_all_project_widgets(project_id, user_id)
            
            if not widgets_response.success:
                logger.error(
                    f"[DECISION_ENGINE] Failed to get widgets for coordination check: "
                    f"{widgets_response.error}"
                )
                return None
            
            widgets = widgets_response.data or []
            
            if len(widgets) < 2:
                # Need at least 2 widgets to coordinate
                return None
            
            coordination_pairs = []
            
            # Build a map of widget artifacts
            # widget_id -> {inputs: [...], outputs: [...]}
            widget_artifacts = {}
            for widget in widgets:
                widget_id = widget.get("_id")
                if not widget_id:
                    continue
                
                input_reqs = widget.get("inputRequirements") or widget.get("input_requirements", [])
                output_artifacts = widget.get("outputArtifacts") or widget.get("output_artifacts", [])
                
                # Extract artifact types
                inputs = []
                for req in input_reqs:
                    if isinstance(req, str):
                        inputs.append(req)
                    elif isinstance(req, dict):
                        inputs.append(req.get("type") or req.get("artifactType", ""))
                
                outputs = []
                for art in output_artifacts:
                    if isinstance(art, str):
                        outputs.append(art)
                    elif isinstance(art, dict):
                        outputs.append(art.get("type") or art.get("artifactType", ""))
                
                widget_artifacts[widget_id] = {
                    "title": widget.get("title", "Unnamed Widget"),
                    "inputs": inputs,
                    "outputs": outputs,
                    "status": widget.get("status", "pending")
                }
            
            # Find coordination pairs: Widget A outputs what Widget B needs
            for widget_a_id, data_a in widget_artifacts.items():
                for widget_b_id, data_b in widget_artifacts.items():
                    if widget_a_id == widget_b_id:
                        continue
                    
                    # Check if A outputs something that B needs
                    shared_artifacts = set(data_a["outputs"]) & set(data_b["inputs"])
                    
                    if shared_artifacts and data_a["status"] in ["ready", "pending"]:
                        # Coordination needed!
                        for artifact in shared_artifacts:
                            coordination_pairs.append({
                                "from_widget": data_a["title"],
                                "from_widget_id": widget_a_id,
                                "to_widget": data_b["title"],
                                "to_widget_id": widget_b_id,
                                "artifact": artifact,
                                "message": f"Will provide {artifact} for your execution"
                            })
            
            if coordination_pairs:
                logger.info(
                    f"[DECISION_ENGINE] Coordination needed: {len(coordination_pairs)} pairs"
                )
                return coordination_pairs
            
            logger.info("[DECISION_ENGINE] No coordination needed")
            return None
            
        except Exception as e:
            logger.error(
                f"[DECISION_ENGINE] Error checking coordination: {e}",
                exc_info=True
            )
            return None
    
    async def _post_coordination_messages(
        self,
        project_id: str,
        user_id: str,
        pairs: List[Dict[str, str]]
    ) -> None:
        """
        Post A2A coordination messages to project conversation.
        
        These messages appear in the thread with special styling
        (handled by frontend via contentType="widget_coordination").
        
        Args:
            project_id: Project ID (Convex ID)
            user_id: User ID
            pairs: List of coordination pairs from _check_coordination_needed
        """
        try:
            # Get or create project conversation
            conversation_response = await get_or_create_project_conversation(
                project_id=project_id,
                user_id=user_id
            )
            
            if not conversation_response.get("success"):
                logger.warning(
                    f"[DECISION_ENGINE] Could not get conversation for coordination messages"
                )
                return
            
            conversation_id = conversation_response.get("conversationId")
            
            # Post coordination messages
            for pair in pairs:
                from_widget = pair.get("from_widget", "Unknown Widget")
                to_widget = pair.get("to_widget", "Unknown Widget")
                artifact = pair.get("artifact", "artifact")
                message_text = pair.get("message", "Coordination required")
                
                # Format as clear A2A message
                full_message = (
                    f"🤝 Widget Coordination\n\n"
                    f"**{from_widget}** → **{to_widget}**\n\n"
                    f"Artifact: `{artifact}`\n"
                    f"Message: {message_text}"
                )
                
                # Post message with special contentType for frontend styling
                await add_message_to_conversation(
                    conversation_id=conversation_id,
                    user_id=user_id,
                    message={
                        "text": full_message,
                        "role": "assistant",
                        "type": "text",
                        "contentType": "widget_coordination"
                    }
                )
                
                logger.info(
                    f"[DECISION_ENGINE] Posted coordination: {from_widget} → {to_widget}"
                )
            
            logger.info(
                f"[DECISION_ENGINE] Posted {len(pairs)} coordination messages to "
                f"conversation {conversation_id}"
            )
            
        except Exception as e:
            logger.error(
                f"[DECISION_ENGINE] Error posting coordination messages: {e}",
                exc_info=True
            )

