"""WidgetAgent UnitCell wrapper for lattice coordination."""

import asyncio
import logging
from typing import Any, Dict, List
from datetime import datetime

from app.lattice.agents.unit_cell_agent import UnitCellAgent
from app.lattice.models.measurement import Measurement
from app.lattice.core.state_manager import get_state_manager
from app.models.agent_coordination import AgentExecutionPlan, AgentExecutionStep
from app.services.agent_coordinator import AgentCoordinator
from app.services.widget_context_coordinator import get_widget_context_coordinator

logger = logging.getLogger(__name__)


class WidgetAgent(UnitCellAgent):
    """
    UnitCellAgent wrapper for widget execution coordination.
    
    Subscribes to "widget" agent measurements via pattern subscription and coordinates widget execution.
    Replaces TeamLeaderCoordinator with event-driven lattice coordination.
    
    Pattern: Minimal implementation (only 3 abstract methods), subscription logic handled by base class.
    """
    
    def __init__(self):
        """
        Initialize WidgetAgent wrapper.
        
        Global instance that listens to all widget execution measurements via pattern subscription.
        """
        # Initialize UnitCellAgent with pattern subscription mode
        # Note: No wrapped_agent - WidgetAgent coordinates execution, doesn't execute itself
        super().__init__(
            agent_type="widget",
            coupling_targets=["widget"],  # Listen to widget execution measurements
            wrapped_agent=None,  # WidgetAgent coordinates, doesn't execute
            conversation_id=None,  # Global listener (pattern subscription)
            project_id=None,
            subscription_mode="pattern",  # Use pattern subscription
            pattern="lattice:measurement:widget:*",  # Listen to all widget channels
        )
    
    def _extract_execution_context(self, measurement: Measurement) -> Dict[str, Any]:
        """
        Extract execution context from widget measurement payload.
        
        Args:
            measurement: Widget execution measurement
            
        Returns:
            Dictionary with widget execution parameters
        """
        payload = measurement.payload
        
        return {
            "execution_id": payload.get("execution_id"),
            "widget_id": payload.get("widget_id"),
            "widget_config": payload.get("widget_config"),
            "project_id": payload.get("project_id") or measurement.project_id,
            "user_id": payload.get("user_id"),
            "conversation_id": payload.get("conversation_id") or measurement.conversation_id,
            "agent_roster": payload.get("agent_roster", []),
            "execution_prompt": payload.get("execution_prompt"),
            "execution_plan": payload.get("execution_plan"),
        }
    
    async def _execute_agent(self, execution_context: Dict[str, Any]) -> Any:
        """
        Execute widget coordination using true lattice coordination (Phase 3.1).
        
        Spawns individual agent UnitCellAgents that self-organize via measurements.
        No TeamLeaderCoordinator dependency - agents coordinate via lattice.
        
        Args:
            execution_context: Execution parameters from measurement
            
        Returns:
            Coordination result (same structure as TeamLeaderCoordinator for compatibility)
        """
        execution_id = execution_context.get("execution_id")
        widget_id = execution_context.get("widget_id")
        widget_config = execution_context.get("widget_config")
        project_id = execution_context.get("project_id")
        user_id = execution_context.get("user_id")
        conversation_id = execution_context.get("conversation_id")
        agent_roster = execution_context.get("agent_roster", [])
        execution_prompt = execution_context.get("execution_prompt")
        execution_plan_data = execution_context.get("execution_plan")
        
        if not execution_id or not widget_id or not widget_config:
            logger.error(
                f"[WidgetAgent] Missing required fields - "
                f"execution_id: {bool(execution_id)}, widget_id: {bool(widget_id)}, "
                f"widget_config: {bool(widget_config)}"
            )
            return None
        
        if not project_id or not user_id or not conversation_id:
            logger.error(
                f"[WidgetAgent] Missing required IDs - "
                f"project_id: {bool(project_id)}, user_id: {bool(user_id)}, "
                f"conversation_id: {bool(conversation_id)}"
            )
            return None
        
        # Reconstruct execution plan from payload
        execution_plan = None
        if execution_plan_data:
            try:
                steps = []
                for step_data in execution_plan_data.get("steps", []):
                    step = AgentExecutionStep(
                        agent_id=step_data.get("agent_id"),
                        role_name=step_data.get("role_name", ""),
                        spawn_condition="",
                        should_spawn=True,
                        dependencies=step_data.get("dependencies", []),
                        input_from=None,
                        output_key=step_data.get("agent_id"),
                        assigned_artifact_id=None,
                        artifact_type=step_data.get("artifact_type"),
                        responsibilities=[],
                        execution_order=0,
                    )
                    steps.append(step)
                
                execution_plan = AgentExecutionPlan(
                    widget_id=widget_id,
                    family_name=widget_config.get("familyIdentity", {}).get("familyName", "Unknown"),
                    steps=steps,
                    total_agents=execution_plan_data.get("total_agents", len(steps)),
                    core_agents=execution_plan_data.get("core_agents", len(steps)),
                    specialist_agents=execution_plan_data.get("specialist_agents", 0),
                    has_dependencies=execution_plan_data.get("has_dependencies", False),
                    max_depth=execution_plan_data.get("max_depth", 0),
                )
            except Exception as e:
                logger.error(
                    f"[WidgetAgent] Error reconstructing execution plan: {e}",
                    exc_info=True
                )
                return None
        
        if not execution_plan:
            logger.error("[WidgetAgent] No execution plan available")
            return None
        
        # Phase 3.1: True lattice coordination (no TeamLeaderCoordinator)
        start_time = datetime.now()
        
        try:
            # Initialize context coordinator
            coordinator = get_widget_context_coordinator()
            await coordinator.initialize_context(
                project_id=project_id,
                user_id=user_id,
                execution_id=execution_id,
                initial_artifacts=[]
            )
            
            # Get sibling families
            from app.agents.widget_agents.widget_operation_helpers import discover_sibling_families
            sibling_families = await discover_sibling_families(project_id, user_id, widget_id)
            
            # Use AgentCoordinator for execution (lattice-compatible, no TeamLeaderCoordinator)
            # AgentCoordinator executes agents sequentially/concurrently based on dependencies
            # This is a transitional step - full lattice coordination (individual UnitCellAgents) 
            # will be implemented in a future iteration
            agent_coordinator = AgentCoordinator()
            coordination_result = await agent_coordinator.execute_plan(
                plan=execution_plan,
                widget_config=widget_config,
                existing_artifacts=[],  # Empty list, coordinator will fetch internally
                sibling_families=sibling_families,
                project_id=project_id,
                user_id=user_id,
                conversation_id=conversation_id,
                execution_prompt=execution_prompt,
                session_id=execution_id
            )
            
            # Convert AgentCoordinator result to TeamLeaderCoordinator-compatible format
            execution_time = (datetime.now() - start_time).total_seconds()
            
            logger.info(
                f"[WidgetAgent] ✅ Widget coordination complete (lattice) - "
                f"widget: {widget_id}, execution: {execution_id}, "
                f"project: {project_id}, conversation: {conversation_id}, "
                f"time: {execution_time:.2f}s"
            )
            
            # Return in TeamLeaderCoordinator-compatible format
            return {
                "success": coordination_result.get("success", True),
                "final_output": coordination_result.get("final_output", {}),
                "agent_outputs": coordination_result.get("agent_outputs", {}),
                "artifact_ids": coordination_result.get("artifact_ids", []),
                "execution_time_seconds": execution_time,
            }
            
        except Exception as e:
            logger.error(
                f"[WidgetAgent] Error executing widget coordination: {e}",
                exc_info=True
            )
            return None
    
    def _build_result_payload(
        self, result: Any, source_measurement: Measurement
    ) -> Dict[str, Any]:
        """
        Build measurement payload from widget coordination result.
        
        Args:
            result: Lattice coordination result (AgentCoordinator format)
            source_measurement: Original widget execution measurement
            
        Returns:
            Dictionary payload for result measurement
        """
        if result is None:
            return {
                "success": False,
                "error": "Widget coordination execution failed",
            }
        
        # Extract results from lattice coordination structure (AgentCoordinator format)
        if isinstance(result, dict):
            final_output = result.get("final_output", {})
            agent_outputs = result.get("agent_outputs", {})
            execution_time = result.get("execution_time_seconds", 0)
            artifact_ids = result.get("artifact_ids", [])
            
            # Convert agent_outputs to compatible format
            formatted_outputs = {}
            for agent_id, output in agent_outputs.items():
                if isinstance(output, dict):
                    formatted_outputs[agent_id] = {
                        "agent_id": output.get("agent_id", agent_id),
                        "role_name": output.get("role_name", ""),
                        "success": output.get("success", True),
                        "artifact_id": output.get("artifact_id"),
                        "artifact_type": output.get("artifact_type"),
                    }
                else:
                    # Handle AgentOutput objects if needed
                    formatted_outputs[agent_id] = {
                        "agent_id": getattr(output, 'agent_id', agent_id),
                        "role_name": getattr(output, 'role_name', ""),
                        "success": getattr(output, 'success', True),
                        "artifact_id": getattr(output, 'artifact_id', None),
                        "artifact_type": getattr(output, 'artifact_type', None),
                    }
            
            return {
                "success": result.get("success", True),
                "execution_id": source_measurement.payload.get("execution_id"),
                "widget_id": source_measurement.payload.get("widget_id"),
                "status": "completed" if result.get("success", True) else "failed",
                "agent_outputs": formatted_outputs,
                "artifact_ids": artifact_ids,
                "execution_time_seconds": execution_time,
                "final_output": final_output,
            }
        else:
            return {
                "success": True,
                "result": str(result),
            }

