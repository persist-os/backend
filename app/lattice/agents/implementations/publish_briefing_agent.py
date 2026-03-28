"""PublishBriefingAgent UnitCell wrapper for lattice coordination."""

import logging
from typing import Any, Dict

from app.lattice.agents.unit_cell_agent import UnitCellAgent
from app.lattice.models.measurement import Measurement
from app.agents.shared.post_actions import PublishBriefingAction

logger = logging.getLogger(__name__)


class PublishBriefingAgent(UnitCellAgent):
    """UnitCellAgent wrapper for PublishBriefingAction."""
    
    def __init__(self):
        briefing_action = PublishBriefingAction()
        super().__init__(
            agent_type="publish_briefing",
            coupling_targets=["widget"],
            wrapped_agent=briefing_action,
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
            "widget_title": payload.get("widget_title", "Widget"),
            "widget_type": payload.get("widget_type", "unknown"),
            "project_id": payload.get("project_id") or measurement.project_id,
            "note_id": payload.get("note_id"),
            "timestamp": payload.get("timestamp"),
            "run_output": payload.get("run_output"),
        }
    
    async def _execute_agent(self, execution_context: Dict[str, Any]) -> Any:
        run_output_data = execution_context.get("run_output")
        run_output = self._reconstruct_runoutput(run_output_data)
        if not run_output:
            return None
        
        events = []
        context = {k: v for k, v in execution_context.items() if k != "run_output"}
        
        try:
            await self.wrapped_agent.execute(run_output, events, context)
            return {"success": True}
        except Exception as e:
            logger.error(f"[PublishBriefingAgent] Error: {e}", exc_info=True)
            return None
    
    def _build_result_payload(self, result: Any, source_measurement: Measurement) -> Dict[str, Any]:
        return {"success": result.get("success", True) if result else False}

