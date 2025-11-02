"""
Assignment Orchestrator Service

Coordinates assignment (project) execution with dynamic artifact assignment,
graceful degradation, and proactive widget behavior.

Key Features:
- Dynamic artifact assignment via AI
- Parallel widget execution (no dependencies)
- Graceful degradation (one failure doesn't block others)
- Widget question handling
- Status aggregation
"""
import logging
import asyncio
import json
from typing import Dict, Any, List, Optional
from datetime import datetime

from app.background_jobs.job_trigger import trigger_background_job
from app.background_jobs.types.job_types import JobType, JobPriority, WidgetExecutionPayload
from app.convex_toolkit.api.project_widgets_convex import get_all_project_widgets
from app.agents.agent_factory import create_agent_invocation, AgentConfig
from app.rate_limiter.redis_client import get_redis_client, execute_with_retry
from app.agents.shared_services.distributed_lock_manager import DistributedLockManager
from pydantic import BaseModel

logger = logging.getLogger(__name__)


# Singleton instance management
_orchestrator_instance: Optional['AssignmentOrchestrator'] = None
_orchestrator_lock = asyncio.Lock()


async def get_orchestrator() -> 'AssignmentOrchestrator':
    """Get singleton orchestrator instance."""
    global _orchestrator_instance
    
    if _orchestrator_instance is None:
        async with _orchestrator_lock:
            if _orchestrator_instance is None:
                _orchestrator_instance = AssignmentOrchestrator()
    
    return _orchestrator_instance


class AssignmentStatus(BaseModel):
    """Status of an assignment execution."""
    assignment_id: str  # Backend uses project_id
    overall_status: str  # "active", "completed", "needs_attention", "paused"
    widgets: List[Dict[str, Any]]  # Widget statuses
    artifacts: List[Dict[str, Any]]  # Artifact statuses
    needs_user_input: Optional[Dict[str, Any]] = None  # Waiting widget question


class AssignmentOrchestrator:
    """
    Orchestrates assignment execution without complex dependency management.
    Uses existing background job system for reliability.
    """
    
    def __init__(self):
        """Initialize orchestrator with Redis client for distributed state."""
        # Redis client is async, will be retrieved per-operation via get_redis_client()
        logger.info("[ORCHESTRATOR] Orchestrator created")
    
    async def start_assignment(
        self,
        project_id: str,
        user_id: str,
        assignment_goal: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Start assignment execution with dynamic artifact assignment.
        
        All widgets execute in parallel with no dependencies.
        Uses existing JobType.WIDGET_EXECUTION background jobs.
        
        Args:
            project_id: Assignment ID (backend uses project_id)
            user_id: User ID
            assignment_goal: Optional assignment goal for artifact assignment
        
        Returns:
            Dict with status and queued widget count
        """
        logger.info(f"[ORCHESTRATOR] ========== START ASSIGNMENT ==========")
        logger.info(f"[ORCHESTRATOR] project_id: {project_id}")
        logger.info(f"[ORCHESTRATOR] user_id: {user_id}")
        logger.info(f"[ORCHESTRATOR] assignment_goal: {assignment_goal}")
        
        try:
            # 1. Get all widgets for assignment
            logger.info(f"[ORCHESTRATOR] Fetching widgets from Convex for project {project_id}...")
            widgets_response = await get_all_project_widgets(project_id, user_id)
            
            logger.info(f"[ORCHESTRATOR] Widgets response type: {type(widgets_response)}")
            logger.info(f"[ORCHESTRATOR] Widgets response success: {widgets_response.success if widgets_response else 'None'}")
            logger.info(f"[ORCHESTRATOR] Widgets response error: {widgets_response.error if widgets_response else 'None'}")
            
            if not widgets_response or not widgets_response.success:
                logger.error(f"[ORCHESTRATOR] ❌ Failed to get widgets for {project_id}: {widgets_response.error if widgets_response else 'No response'}")
                return {
                    "success": False,
                    "error": "Failed to retrieve widgets"
                }
            
            widgets = widgets_response.data or []
            logger.info(f"[ORCHESTRATOR] Retrieved {len(widgets) if widgets else 0} widgets")
            if widgets:
                logger.info(f"[ORCHESTRATOR] First widget sample: {widgets[0] if len(widgets) > 0 else 'N/A'}")
            
            if not widgets:
                logger.warning(f"[ORCHESTRATOR] ⚠️ No widgets found for assignment {project_id}")
                return {
                    "success": True,
                    "queued_count": 0,
                    "message": "No widgets to execute"
                }
            
            # 2. Dynamic artifact assignment (AI-powered)
            artifact_assignments = await self.dynamic_artifact_assignment(
                assignment_goal=assignment_goal or "Assignment execution",
                widgets=widgets,
                user_id=user_id
            )
            
            # 3. Build dependency graph and queue widgets based on dependencies
            queued_jobs = []
            widget_dependencies = self._build_dependency_graph(widgets)
            
            # Store dependency graph in Redis for completion callbacks
            dependency_key = f"assignment:dependencies:{project_id}"
            await execute_with_retry(
                lambda redis_client: redis_client.setex(
                    dependency_key,
                    86400,  # 24 hours TTL
                    json.dumps(widget_dependencies)
                )
            )
            
            # Store widgets list in Redis for completion callbacks
            widgets_key = f"assignment:widgets:{project_id}"
            await execute_with_retry(
                lambda redis_client: redis_client.setex(
                    widgets_key,
                    86400,  # 24 hours TTL
                    json.dumps([w for w in widgets])  # Serialize widgets
                )
            )
            
            # Initialize completed set (empty at start)
            completed_key = f"assignment:completed:{project_id}"
            await execute_with_retry(
                lambda redis_client: redis_client.delete(completed_key)
            )
            
            # Initialize queued set (track what's been queued)
            queued_key = f"assignment:queued:{project_id}"
            await execute_with_retry(
                lambda redis_client: redis_client.delete(queued_key)
            )
            
            # Queue widgets with no dependencies first
            widgets_to_queue = self._get_widgets_ready_to_execute(
                widgets=widgets,
                dependency_graph=widget_dependencies,
                completed_widgets=set()
            )
            
            for widget in widgets_to_queue:
                # ✅ ALWAYS use Convex database ID (_id), not slug (widget_id)
                widget_id = widget.get("_id") or widget.get("widget_id")
                widget_slug = widget.get("widget_id", "unknown")  # For logging only
                if not widget_id:
                    logger.warning(f"[ASSIGNMENT_ORCHESTRATOR] Skipping widget with no ID")
                    continue
                
                logger.info(f"[ORCHESTRATOR] Using Convex ID '{widget_id}' for widget slug '{widget_slug}'")
                
                # Get dynamic artifact assignment for this widget
                assigned_artifacts = artifact_assignments.get(widget_id, [])
                
                # Override widget's output_artifacts if dynamic assignment provided
                if assigned_artifacts:
                    widget["output_artifacts"] = assigned_artifacts
                    logger.info(
                        f"[ASSIGNMENT_ORCHESTRATOR] Dynamically assigned {len(assigned_artifacts)} "
                        f"artifacts to widget {widget_id}"
                    )
                
                # Create payload for background job
                payload = WidgetExecutionPayload(
                    widget_id=widget_id,
                    user_id=user_id,
                    project_id=project_id,
                    scheduled=False,
                    execution_prompt=None
                )
                
                # Queue widget execution (respects dependencies)
                try:
                    job_id = await trigger_background_job(
                        job_type=JobType.WIDGET_EXECUTION,
                        user_id=user_id,
                        payload=payload.__dict__,
                        priority=JobPriority.NORMAL
                    )
                    
                    if job_id:
                        # Mark as queued in Redis
                        queued_key = f"assignment:queued:{project_id}"
                        await execute_with_retry(
                            lambda redis_client: redis_client.sadd(queued_key, widget_id)
                        )
                        
                        queued_jobs.append({
                            "widget_id": widget_id,
                            "job_id": job_id,
                            "status": "queued",
                            "dependencies": widget_dependencies.get(widget_id, [])
                        })
                        logger.info(
                            f"[ASSIGNMENT_ORCHESTRATOR] Queued widget {widget_id} "
                            f"as job {job_id} (dependencies: {widget_dependencies.get(widget_id, [])})"
                        )
                    else:
                        logger.error(
                            f"[ASSIGNMENT_ORCHESTRATOR] Failed to queue widget {widget_id}"
                        )
                        queued_jobs.append({
                            "widget_id": widget_id,
                            "status": "failed",
                            "error": "Failed to queue"
                        })
                        
                except Exception as e:
                    logger.error(
                        f"[ASSIGNMENT_ORCHESTRATOR] Error queuing widget {widget_id}: {e}",
                        exc_info=True
                    )
                    queued_jobs.append({
                        "widget_id": widget_id,
                        "status": "failed",
                        "error": str(e)
                    })
                    # Continue with other widgets (graceful degradation)
            
            return {
                "success": True,
                "queued_count": len([j for j in queued_jobs if j["status"] == "queued"]),
                "failed_count": len([j for j in queued_jobs if j["status"] == "failed"]),
                "jobs": queued_jobs,
                "message": f"Started {len(queued_jobs)} widgets in parallel"
            }
            
        except Exception as e:
            logger.error(f"[ASSIGNMENT_ORCHESTRATOR] Failed to start assignment: {e}", exc_info=True)
            return {
                "success": False,
                "error": str(e)
            }
    
    async def dynamic_artifact_assignment(
        self,
        assignment_goal: str,
        widgets: List[Dict[str, Any]],
        user_id: str
    ) -> Dict[str, List[Dict[str, str]]]:
        """
        Use AI to dynamically decide which artifacts each widget should create.
        
        Args:
            assignment_goal: User's goal for this assignment
            widgets: List of widget configurations
            user_id: User ID
        
        Returns:
            Dict mapping widget_id to list of artifact specs
            Example: {"widget_123": [{"type": "task_list", "description": "..."}]}
        """
        logger.info(f"[ASSIGNMENT_ORCHESTRATOR] Running dynamic artifact assignment")
        
        try:
            # Build context for AI decision
            widget_context = []
            for widget in widgets:
                # ✅ ALWAYS use Convex database ID (_id), not slug (widget_id)
                widget_id = widget.get("_id") or widget.get("widget_id")
                widget_context.append({
                    "id": widget_id,
                    "type": widget.get("widget_type", "unknown"),
                    "title": widget.get("title", "Untitled"),
                    "capabilities": widget.get("capabilities", {}),
                    "description": widget.get("description", "")
                })
            
            # Create agent for artifact assignment planning
            agent_config = AgentConfig(
                agent_type="artifact_assignment_planner",
                provider="google"
            )
            
            agent = create_agent_invocation(
                user_id=user_id,
                agent_config=agent_config,
                additional_context={
                    "assignment_goal": assignment_goal,
                    "widgets": widget_context
                }
            )
            
            # Run agent to get artifact assignments
            prompt = f"""
            Assignment Goal: {assignment_goal}
            
            Available Widgets:
            {self._format_widgets_for_prompt(widget_context)}
            
            Decide which artifacts each widget should create.
            
            Rules:
            1. Match widget capabilities to artifact requirements
            2. Avoid duplicate artifacts (multiple widgets creating same thing)
            3. Ensure all necessary artifacts are covered
            4. Consider widget execution order (some artifacts feed into others)
            5. Prioritize artifacts that provide most user value
            
            Return JSON mapping widget_id to artifact_types:
            {{
              "widget_123": [{{"type": "task_list", "description": "Track project tasks"}}],
              "widget_456": [{{"type": "progress_report", "description": "Weekly progress summary"}}]
            }}
            """
            
            result = await agent.run_async(input_text=prompt)
            
            # Parse result (assuming structured output)
            if isinstance(result, dict) and "artifact_assignments" in result:
                assignments = result["artifact_assignments"]
                logger.info(
                    f"[ASSIGNMENT_ORCHESTRATOR] Dynamic assignment complete: "
                    f"{len(assignments)} widgets assigned"
                )
                return assignments
            else:
                logger.warning(
                    f"[ASSIGNMENT_ORCHESTRATOR] Agent returned unexpected format, "
                    f"using default assignments"
                )
                return {}
                
        except Exception as e:
            logger.error(
                f"[ASSIGNMENT_ORCHESTRATOR] Dynamic artifact assignment failed: {e}",
                exc_info=True
            )
            # Fall back to widgets' default output_artifacts
            return {}
    
    def _format_widgets_for_prompt(self, widgets: List[Dict[str, Any]]) -> str:
        """Format widgets for AI prompt."""
        lines = []
        for widget in widgets:
            lines.append(
                f"- {widget['id']}: {widget['title']} ({widget['type']}) "
                f"- {widget.get('description', 'No description')}"
            )
            if widget.get('capabilities'):
                lines.append(f"  Capabilities: {widget['capabilities']}")
        return "\n".join(lines)
    
    def _build_dependency_graph(self, widgets: List[Dict[str, Any]]) -> Dict[str, List[str]]:
        """
        Build dependency graph from widget input/output artifacts.
        
        A widget depends on another if it requires artifacts that the other produces.
        
        Args:
            widgets: List of widget configurations
        
        Returns:
            Dict mapping widget_id to list of widget_ids it depends on
        """
        dependencies = {}
        
        # Build artifact producer map
        artifact_producers = {}  # artifact_type -> widget_id
        for widget in widgets:
            # ✅ ALWAYS use Convex database ID (_id), not slug (widget_id)
            widget_id = widget.get("_id") or widget.get("widget_id")
            output_artifacts = widget.get("outputArtifacts") or widget.get("output_artifacts", [])
            
            for artifact_spec in output_artifacts:
                artifact_type = artifact_spec.get("type")
                if artifact_type:
                    if artifact_type not in artifact_producers:
                        artifact_producers[artifact_type] = []
                    artifact_producers[artifact_type].append(widget_id)
        
        # Build dependencies based on input requirements
        for widget in widgets:
            # ✅ ALWAYS use Convex database ID (_id), not slug (widget_id)
            widget_id = widget.get("_id") or widget.get("widget_id")
            input_requirements = widget.get("inputRequirements") or widget.get("input_requirements", [])
            
            widget_deps = []
            for required_artifact in input_requirements:
                # Find widgets that produce this artifact
                producers = artifact_producers.get(required_artifact, [])
                for producer in producers:
                    if producer != widget_id and producer not in widget_deps:
                        widget_deps.append(producer)
            
            dependencies[widget_id] = widget_deps
        
        return dependencies
    
    def _get_widgets_ready_to_execute(
        self,
        widgets: List[Dict[str, Any]],
        dependency_graph: Dict[str, List[str]],
        completed_widgets: set
    ) -> List[Dict[str, Any]]:
        """
        Get widgets that are ready to execute (all dependencies completed).
        
        Args:
            widgets: List of all widgets
            dependency_graph: Dependency graph
            completed_widgets: Set of widget_ids that have completed
        
        Returns:
            List of widgets ready to execute
        """
        ready = []
        
        for widget in widgets:
            # ✅ ALWAYS use Convex database ID (_id), not slug (widget_id)
            widget_id = widget.get("_id") or widget.get("widget_id")
            deps = dependency_graph.get(widget_id, [])
            
            # Widget is ready if all its dependencies are completed
            if all(dep in completed_widgets for dep in deps):
                ready.append(widget)
        
        return ready
    
    async def on_widget_completed(
        self,
        project_id: str,
        widget_id: str,
        user_id: str
    ):
        """
        Called when a widget completes execution.
        Triggers execution of dependent widgets.
        
        Args:
            project_id: Assignment ID (backend uses project)
            widget_id: Completed widget ID
            user_id: User ID
        """
        logger.info(
            f"[ORCHESTRATOR] Widget {widget_id} completed, "
            f"checking for dependent widgets in assignment {project_id}"
        )
        
        try:
            # Get assignment's widget dependency graph from Redis
            dependency_key = f"assignment:dependencies:{project_id}"
            dependencies_json = await execute_with_retry(
                lambda redis_client: redis_client.get(dependency_key)
            )
            
            if not dependencies_json:
                logger.warning(
                    f"[ORCHESTRATOR] No dependency graph found for assignment {project_id}"
                )
                return
            
            # Decode bytes to string if needed
            if isinstance(dependencies_json, bytes):
                dependencies_json = dependencies_json.decode('utf-8')
            dependencies = json.loads(dependencies_json)
            
            # Mark this widget as completed
            completed_key = f"assignment:completed:{project_id}"
            await execute_with_retry(
                lambda redis_client: redis_client.sadd(completed_key, widget_id)
            )
            
            # Get all widgets for this assignment
            widgets_key = f"assignment:widgets:{project_id}"
            widgets_json = await execute_with_retry(
                lambda redis_client: redis_client.get(widgets_key)
            )
            
            if not widgets_json:
                logger.warning(
                    f"[ORCHESTRATOR] No widgets found for assignment {project_id}"
                )
                return
            
            # Decode bytes to string if needed
            if isinstance(widgets_json, bytes):
                widgets_json = widgets_json.decode('utf-8')
            widgets = json.loads(widgets_json)
            
            # Get completed widgets set
            completed_widgets_bytes = await execute_with_retry(
                lambda redis_client: redis_client.smembers(completed_key)
            )
            
            # Convert bytes to strings
            completed_widgets = set()
            if completed_widgets_bytes:
                completed_widgets = {
                    w.decode('utf-8') if isinstance(w, bytes) else str(w) 
                    for w in completed_widgets_bytes
                }
            
            # Find widgets that are now ready to execute
            ready_widgets = self._get_widgets_ready_to_execute(
                widgets=widgets,
                dependency_graph=dependencies,
                completed_widgets=completed_widgets
            )
            
            # Queue ready widgets
            queued_key = f"assignment:queued:{project_id}"
            
            for widget in ready_widgets:
                # ✅ ALWAYS use Convex database ID (_id), not slug (widget_id)
                widget_id_to_queue = widget.get("_id") or widget.get("widget_id")
                
                # Skip if already queued or completed
                if widget_id_to_queue in completed_widgets:
                    continue
                
                # Check if already queued
                is_queued = await execute_with_retry(
                    lambda redis_client: redis_client.sismember(queued_key, widget_id_to_queue)
                )
                if is_queued:
                    continue
                
                logger.info(
                    f"[ORCHESTRATOR] Queueing dependent widget {widget_id_to_queue} "
                    f"(dependency {widget_id} completed)"
                )
                
                # Queue the widget
                payload = WidgetExecutionPayload(
                    widget_id=widget_id_to_queue,
                    user_id=user_id,
                    project_id=project_id,
                    scheduled=False,
                    execution_prompt=None
                )
                
                job_id = await trigger_background_job(
                    job_type=JobType.WIDGET_EXECUTION,
                    user_id=user_id,
                    payload=payload.__dict__,
                    priority=JobPriority.NORMAL
                )
                
                if job_id:
                    # Mark as queued in Redis
                    await execute_with_retry(
                        lambda redis_client: redis_client.sadd(queued_key, widget_id_to_queue)
                    )
                    logger.info(
                        f"[ORCHESTRATOR] Queued dependent widget {widget_id_to_queue} "
                        f"as job {job_id}"
                    )
                
        except Exception as e:
            logger.error(
                f"[ORCHESTRATOR] Error in on_widget_completed: {e}",
                exc_info=True
            )
            # Graceful degradation - don't crash
    
    async def get_assignment_status(
        self,
        project_id: str,
        user_id: str
    ) -> AssignmentStatus:
        """
        Get current status of assignment execution.
        
        Aggregates widget statuses, artifact statuses, and user input needs.
        
        Args:
            project_id: Assignment ID (backend uses project_id)
            user_id: User ID
        
        Returns:
            AssignmentStatus with aggregated status
        """
        try:
            # Get widgets list from Redis
            widgets_key = f"assignment:widgets:{project_id}"
            widgets_json = await execute_with_retry(
                lambda redis_client: redis_client.get(widgets_key)
            )
            
            if not widgets_json:
                logger.warning(f"[ORCHESTRATOR] No widgets found for assignment {project_id}")
                return AssignmentStatus(
                    assignment_id=project_id,
                    overall_status="not_started",
                    widgets=[],
                    artifacts=[]
                )
            
            # Decode and parse widgets
            if isinstance(widgets_json, bytes):
                widgets_json = widgets_json.decode('utf-8')
            widgets = json.loads(widgets_json)
            
            # Get completed widgets set
            completed_key = f"assignment:completed:{project_id}"
            completed_bytes = await execute_with_retry(
                lambda redis_client: redis_client.smembers(completed_key)
            )
            completed_widgets = {
                w.decode('utf-8') if isinstance(w, bytes) else str(w)
                for w in (completed_bytes or set())
            }
            
            # Get queued widgets set
            queued_key = f"assignment:queued:{project_id}"
            queued_bytes = await execute_with_retry(
                lambda redis_client: redis_client.smembers(queued_key)
            )
            queued_widgets = {
                w.decode('utf-8') if isinstance(w, bytes) else str(w)
                for w in (queued_bytes or set())
            }
            
            # Build widget statuses
            widget_statuses = []
            for widget in widgets:
                # ✅ ALWAYS use Convex database ID (_id), not slug (widget_id)
                widget_id = widget.get("_id") or widget.get("widget_id")
                
                if widget_id in completed_widgets:
                    status = "completed"
                elif widget_id in queued_widgets:
                    status = "in_progress"
                else:
                    status = "pending"
                
                widget_statuses.append({
                    "widget_id": widget_id,
                    "title": widget.get("title", "Unnamed Widget"),
                    "status": status
                })
            
            # ✅ Check Redis for pending questions count (NO Convex query!)
            # Frontend queries Convex directly for question details
            pending_questions_key = f"assignment:pending_questions:{project_id}"
            pending_count_bytes = await execute_with_retry(
                lambda redis_client: redis_client.get(pending_questions_key)
            )
            
            needs_user_input = None
            pending_count = 0
            
            if pending_count_bytes:
                pending_count = int(pending_count_bytes.decode('utf-8') if isinstance(pending_count_bytes, bytes) else pending_count_bytes)
            
            if pending_count > 0:
                # Assignment needs attention - user input required
                overall_status = "needs_attention"
                needs_user_input = {
                    "count": pending_count,
                    "message": "User input required - query Convex directly for question details"
                }
            elif len(completed_widgets) == len(widgets):
                # All widgets completed
                overall_status = "completed"
            elif len(queued_widgets) > 0 or len(completed_widgets) > 0:
                # Some widgets in progress
                overall_status = "active"
            else:
                # No widgets queued yet
                overall_status = "not_started"
            
            # TODO: Get artifact statuses from Convex (not critical for MVP)
            artifact_statuses = []
            
            return AssignmentStatus(
                assignment_id=project_id,
                overall_status=overall_status,
                widgets=widget_statuses,
                artifacts=artifact_statuses,
                needs_user_input=needs_user_input
            )
            
        except Exception as e:
            logger.error(
                f"[ORCHESTRATOR] Failed to get assignment status: {e}",
                exc_info=True
            )
            return AssignmentStatus(
                assignment_id=project_id,
                overall_status="error",
                widgets=[],
                artifacts=[]
            )
    
    async def pause_assignment(
        self,
        project_id: str,
        user_id: str
    ) -> Dict[str, Any]:
        """
        Pause all widgets in assignment.
        
        Args:
            project_id: Assignment ID
            user_id: User ID
        
        Returns:
            Dict with success status
        """
        # TODO: Implement pause logic using Redis job queue
        logger.info(f"[ASSIGNMENT_ORCHESTRATOR] Pausing assignment {project_id}")
        return {"success": True, "message": "Assignment paused"}
    
    async def resume_assignment(
        self,
        project_id: str,
        user_id: str
    ) -> Dict[str, Any]:
        """
        Resume paused assignment.
        
        Args:
            project_id: Assignment ID
            user_id: User ID
        
        Returns:
            Dict with success status
        """
        # TODO: Implement resume logic
        logger.info(f"[ASSIGNMENT_ORCHESTRATOR] Resuming assignment {project_id}")
        return {"success": True, "message": "Assignment resumed"}
    
    async def handle_widget_question(
        self,
        widget_id: str,
        answer: str,
        user_id: str,
        project_id: str
    ) -> Dict[str, Any]:
        """
        Store user answer to widget question and resume widget.
        
        Args:
            widget_id: Widget ID that asked question
            answer: User's answer
            user_id: User ID
            project_id: Project ID (assignment)
        
        Returns:
            Dict with success status
        """
        from app.agents.widget_agents.widget_question import answer_widget_question
        
        logger.info(f"[ASSIGNMENT_ORCHESTRATOR] Handling answer for widget {widget_id}")
        
        # Store answer
        success = answer_widget_question(
            project_id=project_id,
            widget_id=widget_id,
            answer=answer
        )
        
        if not success:
            logger.warning(f"[ASSIGNMENT_ORCHESTRATOR] No pending question for widget {widget_id}")
            return {
                "success": False,
                "error": "No pending question found for this widget"
            }
        
        # Re-queue widget execution with answer in context
        payload = WidgetExecutionPayload(
            widget_id=widget_id,
            user_id=user_id,
            project_id=project_id,
            scheduled=False,
            execution_prompt=f"User provided answer: {answer}"  # Pass answer as prompt
        )
        
        job_id = await trigger_background_job(
            job_type=JobType.WIDGET_EXECUTION,
            user_id=user_id,
            payload=payload.__dict__,
            priority=JobPriority.NORMAL
        )
        
        if job_id:
            logger.info(f"[ASSIGNMENT_ORCHESTRATOR] Widget {widget_id} resumed as job {job_id}")
            return {
                "success": True,
                "message": "Answer recorded, widget resuming",
                "job_id": job_id
            }
        else:
            return {
                "success": False,
                "error": "Failed to resume widget execution"
            }


# Singleton instance
_orchestrator = None

def get_assignment_orchestrator() -> AssignmentOrchestrator:
    """Get singleton orchestrator instance."""
    global _orchestrator
    if _orchestrator is None:
        _orchestrator = AssignmentOrchestrator()
    return _orchestrator

