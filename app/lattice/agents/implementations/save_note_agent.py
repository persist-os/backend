"""SaveNoteAgent UnitCell wrapper for lattice coordination."""

import logging
from typing import Any, Dict

from app.lattice.agents.unit_cell_agent import UnitCellAgent
from app.lattice.models.measurement import Measurement
from app.agents.shared.post_actions import SaveNoteAction

logger = logging.getLogger(__name__)


class SaveNoteAgent(UnitCellAgent):
    """UnitCellAgent wrapper for SaveNoteAction."""
    
    def __init__(self):
        note_action = SaveNoteAction()
        super().__init__(
            agent_type="save_note",
            coupling_targets=["chat", "widget"],
            wrapped_agent=note_action,
            conversation_id=None,
            project_id=None,
            subscription_mode="pattern",
            pattern="lattice:measurement:*:*",
        )
    
    def _extract_execution_context(self, measurement: Measurement) -> Dict[str, Any]:
        payload = measurement.payload
        return {
            "user_id": payload.get("user_id"),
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
            return {"success": True, "note_id": context.get("note_id")}
        except Exception as e:
            logger.error(f"[SaveNoteAgent] Error: {e}", exc_info=True)
            return None
    
    def _build_result_payload(self, result: Any, source_measurement: Measurement) -> Dict[str, Any]:
        if result is None:
            return {"success": False}
        return {"success": result.get("success", True), "note_id": result.get("note_id")}

