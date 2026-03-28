"""EmbedMessagesAgent UnitCell wrapper for lattice coordination."""

import logging
from typing import Any, Dict

from app.lattice.agents.unit_cell_agent import UnitCellAgent
from app.lattice.models.measurement import Measurement
from app.agents.shared.post_actions import EmbedMessagesAction

logger = logging.getLogger(__name__)


class EmbedMessagesAgent(UnitCellAgent):
    """
    UnitCellAgent wrapper for EmbedMessagesAction.
    
    Subscribes to "chat" agent measurements via pattern subscription and generates message embeddings.
    Replaces EmbedMessages post-action with event-driven lattice coordination.
    """
    
    def __init__(self):
        """Initialize EmbedMessagesAgent wrapper."""
        embed_action = EmbedMessagesAction()
        
        super().__init__(
            agent_type="embed_messages",
            coupling_targets=["chat"],
            wrapped_agent=embed_action,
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
            "conversation_id": payload.get("conversation_id") or measurement.conversation_id,
            "run_output": payload.get("run_output"),
        }
    
    async def _execute_agent(self, execution_context: Dict[str, Any]) -> Any:
        """Execute EmbedMessagesAction.execute()."""
        run_output_data = execution_context.get("run_output")
        run_output = self._reconstruct_runoutput(run_output_data)
        if not run_output:
            logger.error("[EmbedMessagesAgent] Missing run_output in measurement payload")
            return None
        
        events = []
        context = {k: v for k, v in execution_context.items() if k != "run_output"}
        
        try:
            await self.wrapped_agent.execute(run_output, events, context)
            logger.info(f"[EmbedMessagesAgent] ✅ Messages embedded - conversation: {context.get('conversation_id')}")
            return {"success": True}
        except Exception as e:
            logger.error(f"[EmbedMessagesAgent] Error: {e}", exc_info=True)
            return None
    
    def _build_result_payload(
        self, result: Any, source_measurement: Measurement
    ) -> Dict[str, Any]:
        """Build measurement payload from post-action result."""
        if result is None:
            return {"success": False, "error": "EmbedMessages execution failed"}
        
        return {"success": result.get("success", True)}

