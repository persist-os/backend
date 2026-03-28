"""OrchestratorAgent UnitCell wrapper for lattice coordination."""

import logging
from typing import Any, Dict

from app.lattice.agents.unit_cell_agent import UnitCellAgent
from app.lattice.models.measurement import Measurement
from app.agents.chat_engine.orchestrator_service import OrchestratorService

logger = logging.getLogger(__name__)


class OrchestratorAgent(UnitCellAgent):
    """
    UnitCellAgent wrapper for OrchestratorService.
    
    Subscribes to "chat" agent measurements via pattern subscription and triggers orchestrator analysis.
    Replaces OrchestratorAnalysis post-action with event-driven lattice coordination.
    
    Pattern: Minimal implementation (only 3 abstract methods), subscription logic handled by base class.
    """
    
    def __init__(self):
        """
        Initialize OrchestratorAgent wrapper.
        
        Global instance that listens to all chat agent measurements via pattern subscription.
        """
        # Create OrchestratorService instance to wrap
        orchestrator_service = OrchestratorService()
        
        # Initialize UnitCellAgent with pattern subscription mode
        super().__init__(
            agent_type="orchestrator",
            coupling_targets=["chat"],  # Listen to chat agent measurements
            wrapped_agent=orchestrator_service,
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
            Dictionary with orchestrator service parameters
        """
        payload = measurement.payload
        
        return {
            "user_id": payload.get("user_id"),  # Will be extracted from measurement
            "project_id": payload.get("project_id") or measurement.project_id,
            "chat_output": payload.get("chat_output", ""),
            "conversation_id": payload.get("conversation_id") or measurement.conversation_id,
            "user_input": payload.get("user_input", ""),
            "selected_tool": payload.get("selected_tool"),
            "selected_tools": payload.get("selected_tools"),
        }
    
    async def _execute_agent(self, execution_context: Dict[str, Any]) -> Any:
        """
        Execute OrchestratorService.analyze_and_orchestrate().
        
        Fetches fingerprint_id and cognitive_field_id before calling orchestrator service.
        
        Args:
            execution_context: Execution parameters from measurement
            
        Returns:
            Orchestrator service result (A2ANote)
        """
        user_id = execution_context.get("user_id")
        project_id = execution_context.get("project_id")
        conversation_id = execution_context.get("conversation_id")
        
        if not user_id or not project_id or not conversation_id:
            logger.error(
                f"[OrchestratorAgent] Missing required IDs - "
                f"user_id: {bool(user_id)}, project_id: {bool(project_id)}, "
                f"conversation_id: {bool(conversation_id)}"
            )
            return None
        
        # Fetch fingerprint_id and cognitive_field_id (similar to OrchestratorService._get_all_ids())
        fingerprint_id = None
        cognitive_field_id = None
        
        try:
            # Get fingerprint ID
            from app.convex_toolkit.api.assignment_fingerprint import get_assignment_fingerprint
            fingerprint_response = await get_assignment_fingerprint(project_id, user_id)
            if fingerprint_response.success and fingerprint_response.data:
                fingerprint_data = fingerprint_response.data
                fingerprint_id = fingerprint_data.get("_id") if isinstance(fingerprint_data, dict) else None
            
            # Get cognitive field ID
            from app.convex_toolkit.api.cognitive_convex import get_cognitive_field_by_conversation
            cognitive_response = await get_cognitive_field_by_conversation(conversation_id, user_id)
            if cognitive_response.success and cognitive_response.data:
                cognitive_data = cognitive_response.data
                cognitive_field_id = cognitive_data.get("fieldId") if isinstance(cognitive_data, dict) else None
            
            if not fingerprint_id:
                logger.warning(
                    f"[OrchestratorAgent] No fingerprint_id found for project {project_id}"
                )
            if not cognitive_field_id:
                logger.warning(
                    f"[OrchestratorAgent] No cognitive_field_id found for conversation {conversation_id}"
                )
                
        except Exception as e:
            logger.error(
                f"[OrchestratorAgent] Error fetching IDs: {e}",
                exc_info=True
            )
            # Continue without IDs - orchestrator service will handle gracefully
        
        # Call orchestrator service
        try:
            result = await self.wrapped_agent.analyze_and_orchestrate(
                user_id=user_id,
                project_id=project_id,
                chat_output=execution_context.get("chat_output", ""),
                conversation_id=conversation_id,
                fingerprint_id=fingerprint_id or "",  # Empty string if not found
                cognitive_field_id=cognitive_field_id or "",  # Empty string if not found
                user_input=execution_context.get("user_input"),
                selected_tool=execution_context.get("selected_tool"),
                selected_tools=execution_context.get("selected_tools"),
            )
            
            logger.info(
                f"[OrchestratorAgent] ✅ Orchestrator analysis complete - "
                f"project: {project_id}, conversation: {conversation_id}"
            )
            
            return result
            
        except Exception as e:
            logger.error(
                f"[OrchestratorAgent] Error executing orchestrator: {e}",
                exc_info=True
            )
            return None
    
    def _build_result_payload(
        self, result: Any, source_measurement: Measurement
    ) -> Dict[str, Any]:
        """
        Build measurement payload from orchestrator result.
        
        Args:
            result: OrchestratorService result (A2ANote)
            source_measurement: Original chat measurement
            
        Returns:
            Dictionary payload for result measurement
        """
        if result is None:
            return {
                "success": False,
                "error": "Orchestrator execution failed",
            }
        
        # Extract A2ANote fields if available
        if hasattr(result, "announcement"):
            return {
                "success": True,
                "announcement": result.announcement,
                "promised_actions": getattr(result, "promised_actions", []),
                "chat_promised": getattr(result, "chat_promised", False),
                "metadata": getattr(result, "metadata", {}),
            }
        elif isinstance(result, dict):
            return {
                "success": True,
                **result,
            }
        else:
            return {
                "success": True,
                "result": str(result),
            }

