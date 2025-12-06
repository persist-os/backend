"""AddToCrystalDamAgent UnitCell wrapper for lattice coordination."""

import logging
from typing import Any, Dict

from app.lattice.agents.unit_cell_agent import UnitCellAgent
from app.lattice.models.measurement import Measurement
from app.agents.shared.post_actions import AddToCrystalDamAction

logger = logging.getLogger(__name__)


class AddToCrystalDamAgent(UnitCellAgent):
    """
    UnitCellAgent wrapper for AddToCrystalDamAction.
    
    Subscribes to "chat" agent measurements via pattern subscription and adds content to crystal dam.
    Replaces AddToCrystalDam post-action with event-driven lattice coordination.
    """
    
    def __init__(self):
        """Initialize AddToCrystalDamAgent wrapper."""
        crystal_action = AddToCrystalDamAction()
        
        super().__init__(
            agent_type="add_to_crystal_dam",
            coupling_targets=["chat"],
            wrapped_agent=crystal_action,
            conversation_id=None,
            project_id=None,
            subscription_mode="pattern",
            pattern="lattice:measurement:chat:*",
        )
    
    def _extract_execution_context(self, measurement: Measurement) -> Dict[str, Any]:
        """Extract execution context from chat measurement payload."""
        payload = measurement.payload
        
        return {
            "user_id": payload.get("user_id"),
            "session_id": payload.get("conversation_id") or measurement.conversation_id,
            "user_message": payload.get("user_message", ""),
            "project_id": payload.get("project_id") or measurement.project_id,
            "widget_id": payload.get("widget_id"),
            "user_info": payload.get("user_info"),
            "is_first_message": payload.get("is_first_message", False),
            "run_output": payload.get("run_output"),
        }
    
    async def _execute_agent(self, execution_context: Dict[str, Any]) -> Any:
        """Execute AddToCrystalDamAction.execute()."""
        run_output_data = execution_context.get("run_output")
        run_output = self._reconstruct_runoutput(run_output_data)
        if not run_output:
            logger.error("[AddToCrystalDamAgent] Missing run_output in measurement payload")
            return None
        
        events = []
        context = {k: v for k, v in execution_context.items() if k != "run_output"}
        
        try:
            await self.wrapped_agent.execute(run_output, events, context)
            logger.info(f"[AddToCrystalDamAgent] ✅ Content added to crystal dam - user: {context.get('user_id')}")
            return {"success": True}
        except Exception as e:
            logger.error(f"[AddToCrystalDamAgent] Error: {e}", exc_info=True)
            return None
    
    def _build_result_payload(
        self, result: Any, source_measurement: Measurement
    ) -> Dict[str, Any]:
        """Build measurement payload from post-action result."""
        if result is None:
            return {"success": False, "error": "AddToCrystalDam execution failed"}
        
        return {"success": result.get("success", True)}

