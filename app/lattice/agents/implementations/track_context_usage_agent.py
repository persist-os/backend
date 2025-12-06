"""TrackContextUsageAgent UnitCell wrapper for lattice coordination."""

import logging
from typing import Any, Dict

from app.lattice.agents.unit_cell_agent import UnitCellAgent
from app.lattice.models.measurement import Measurement
from app.agents.shared.post_actions import TrackContextUsageAction

logger = logging.getLogger(__name__)


class TrackContextUsageAgent(UnitCellAgent):
    """
    UnitCellAgent wrapper for TrackContextUsageAction.
    
    Subscribes to "chat" agent measurements via pattern subscription and tracks context usage.
    Replaces TrackContextUsage post-action with event-driven lattice coordination.
    """
    
    def __init__(self):
        """Initialize TrackContextUsageAgent wrapper."""
        track_action = TrackContextUsageAction()
        
        super().__init__(
            agent_type="track_context_usage",
            coupling_targets=["chat"],
            wrapped_agent=track_action,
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
            "enriched_context": payload.get("enriched_context"),
            "output_type": payload.get("output_type", "agent"),
            "engagement_score": payload.get("engagement_score"),
            "run_output": payload.get("run_output"),
        }
    
    async def _execute_agent(self, execution_context: Dict[str, Any]) -> Any:
        """Execute TrackContextUsageAction.execute()."""
        run_output_data = execution_context.get("run_output")
        run_output = self._reconstruct_runoutput(run_output_data)
        if not run_output:
            logger.error("[TrackContextUsageAgent] Missing run_output in measurement payload")
            return None
        
        events = []
        context = {k: v for k, v in execution_context.items() if k != "run_output"}
        
        try:
            await self.wrapped_agent.execute(run_output, events, context)
            logger.debug(f"[TrackContextUsageAgent] ✅ Context usage tracked")
            return {"success": True}
        except Exception as e:
            logger.debug(f"[TrackContextUsageAgent] Error (non-fatal): {e}")
            return None
    
    def _build_result_payload(
        self, result: Any, source_measurement: Measurement
    ) -> Dict[str, Any]:
        """Build measurement payload from post-action result."""
        if result is None:
            return {"success": False, "error": "TrackContextUsage execution failed"}
        
        return {"success": result.get("success", True)}

