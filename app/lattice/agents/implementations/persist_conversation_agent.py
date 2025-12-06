"""PersistConversationAgent UnitCell wrapper for lattice coordination."""

import logging
from typing import Any, Dict

from app.lattice.agents.unit_cell_agent import UnitCellAgent
from app.lattice.models.measurement import Measurement
from app.agents.shared.post_actions import PersistConversationAction

logger = logging.getLogger(__name__)


class PersistConversationAgent(UnitCellAgent):
    """
    UnitCellAgent wrapper for PersistConversationAction.
    
    Subscribes to "chat" agent measurements via pattern subscription and persists conversation messages.
    Replaces PersistConversation post-action with event-driven lattice coordination.
    
    Pattern: Minimal implementation (only 3 abstract methods), subscription logic handled by base class.
    """
    
    def __init__(self):
        """Initialize PersistConversationAgent wrapper."""
        # Create PersistConversationAction instance to wrap
        persist_action = PersistConversationAction()
        
        # Initialize UnitCellAgent with pattern subscription mode
        super().__init__(
            agent_type="persist_conversation",
            coupling_targets=["chat"],  # Listen to chat agent measurements
            wrapped_agent=persist_action,
            conversation_id=None,  # Global listener (pattern subscription)
            project_id=None,
            subscription_mode="pattern",  # Use pattern subscription
            pattern="lattice:measurement:chat:*",  # Listen to all chat channels
        )
    
    def _extract_execution_context(self, measurement: Measurement) -> Dict[str, Any]:
        """
        Extract execution context from chat measurement payload.
        
        Args:
            measurement: Chat agent measurement
            
        Returns:
            Dictionary with post-action execution parameters
        """
        payload = measurement.payload
        
        # Build context dict matching post-action expectations
        return {
            "user_id": payload.get("user_id"),
            "session_id": payload.get("conversation_id") or measurement.conversation_id,
            "conversation_id": payload.get("conversation_id") or measurement.conversation_id,
            "user_message": payload.get("user_message", ""),
            "is_first_message": payload.get("is_first_message", False),
            "conversation_title": payload.get("conversation_title", "New Conversation"),
            "file_attachments": payload.get("file_attachments"),
            "enrichment_metadata": payload.get("enrichment_metadata"),
            "user_info": payload.get("user_info"),
            "project_id": payload.get("project_id") or measurement.project_id,
            "widget_id": payload.get("widget_id"),
            "widget_output_id": payload.get("widget_output_id"),
            "conversation_type": payload.get("conversation_type", "general"),
            "run_output": payload.get("run_output"),  # Pass run_output for structured output extraction
        }
    
    async def _execute_agent(self, execution_context: Dict[str, Any]) -> Any:
        """
        Execute PersistConversationAction.execute().
        
        Args:
            execution_context: Execution parameters from measurement
            
        Returns:
            Post-action execution result
        """
        # Reconstruct RunOutput from serialized data using base class helper
        run_output_data = execution_context.get("run_output")
        run_output = self._reconstruct_runoutput(run_output_data)
        
        if not run_output:
            logger.error("[PersistConversationAgent] Missing run_output in measurement payload")
            return None
        
        # Build events list (empty for post-actions)
        events = []
        
        # Remove run_output from context (post-action expects it as separate param)
        context = {k: v for k, v in execution_context.items() if k != "run_output"}
        
        # Execute wrapped post-action
        try:
            await self.wrapped_agent.execute(run_output, events, context)
            logger.info(
                f"[PersistConversationAgent] ✅ Conversation persisted - "
                f"conversation: {context.get('conversation_id')}"
            )
            return {"success": True, "conversation_id": context.get("conversation_id")}
        except Exception as e:
            logger.error(
                f"[PersistConversationAgent] Error executing post-action: {e}",
                exc_info=True
            )
            return None
    
    def _build_result_payload(
        self, result: Any, source_measurement: Measurement
    ) -> Dict[str, Any]:
        """
        Build measurement payload from post-action result.
        
        Args:
            result: Post-action execution result
            source_measurement: Original chat measurement
            
        Returns:
            Dictionary payload for result measurement
        """
        if result is None:
            return {
                "success": False,
                "error": "PersistConversation execution failed",
            }
        
        return {
            "success": result.get("success", True),
            "conversation_id": result.get("conversation_id"),
        }

