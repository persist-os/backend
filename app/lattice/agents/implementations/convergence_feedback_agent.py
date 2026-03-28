"""ConvergenceFeedbackAgent UnitCell wrapper for lattice coordination."""

import logging
from typing import Any, Dict

from app.lattice.agents.unit_cell_agent import UnitCellAgent
from app.lattice.models.measurement import Measurement
from app.agents.shared.post_actions import ConvergenceFeedbackAction

logger = logging.getLogger(__name__)


class ConvergenceFeedbackAgent(UnitCellAgent):
    """UnitCellAgent wrapper for ConvergenceFeedbackAction."""
    
    def __init__(self):
        feedback_action = ConvergenceFeedbackAction()
        super().__init__(
            agent_type="convergence_feedback",
            coupling_targets=["widget"],
            wrapped_agent=feedback_action,
            conversation_id=None,
            project_id=None,
            subscription_mode="pattern",
            pattern="lattice:measurement:widget:*",
        )
    
    def _extract_execution_context(self, measurement: Measurement) -> Dict[str, Any]:
        payload = measurement.payload
        return {
            "user_id": payload.get("user_id"),
            "widget_id": payload.get("widget_id"),
            "run_output": payload.get("run_output"),
            "events": payload.get("events", []),
        }
    
    async def _execute_agent(self, execution_context: Dict[str, Any]) -> Any:
        run_output_data = execution_context.get("run_output")
        run_output = self._reconstruct_runoutput(run_output_data)
        if not run_output:
            return None
        
        events = execution_context.get("events", [])
        context = {k: v for k, v in execution_context.items() if k not in ["run_output", "events"]}
        
        try:
            await self.wrapped_agent.execute(run_output, events, context)
            return {"success": True}
        except Exception as e:
            logger.debug(f"[ConvergenceFeedbackAgent] Error (non-fatal): {e}")
            return None
    
    def _build_result_payload(self, result: Any, source_measurement: Measurement) -> Dict[str, Any]:
        return {"success": result.get("success", True) if result else False}

