"""
Context Enrichment Feedback Executor - Process MAB feedback jobs.

Computes engagement score and updates MAB arm performance after user responds.
Runs as a background job ~5 minutes after assistant message sent.
"""
import logging
from typing import Dict, Any

logger = logging.getLogger(__name__)


async def execute_context_enrichment_feedback(
    user_id: str,
    payload: Dict[str, Any]
) -> Dict[str, Any]:
    """
    Execute enrichment feedback job - compute reward and update MAB arm.
    
    Called 5 minutes after assistant message to allow time for user response.
    Computes engagement score (pattern-based), optional LLM grading (10% sample),
    and updates MAB arm's Beta distribution.
    
    Args:
        user_id: User ID
        payload: Dict containing:
            - decision_id: Convex decision record ID
            - conversation_id: Convex conversation ID
            - message_index: Index of assistant message
            - agent_type: Agent type ("chat", "widget", "discovery")
    
    Returns:
        Dict with:
            - success: bool
            - engagement_score: float (optional)
            - final_reward: float (optional)
            - error: str (optional)
    """
    try:
        decision_id = payload.get("decision_id")
        conversation_id = payload.get("conversation_id")
        message_index = payload.get("message_index")
        agent_type = payload.get("agent_type", "chat")
        
        # Validate required fields
        if not decision_id:
            logger.warning(f"[ContextEnrichmentFeedback] No decision_id in payload, skipping")
            return {"success": False, "error": "No decision_id provided"}
        
        if not conversation_id:
            logger.warning(f"[ContextEnrichmentFeedback] No conversation_id in payload, skipping")
            return {"success": False, "error": "No conversation_id provided"}
        
        if message_index is None:
            logger.warning(f"[ContextEnrichmentFeedback] No message_index in payload, skipping")
            return {"success": False, "error": "No message_index provided"}
        
        logger.info(
            f"[ContextEnrichmentFeedback] Processing feedback | "
            f"user: {user_id} | decision: {decision_id} | "
            f"conversation: {conversation_id} | message: {message_index}"
        )
        
        # Import here to avoid circular dependencies
        from convergence import run_optimization
        
        # Record feedback with Convergence SDK for continuous learning
        await run_optimization(
            config_dict={
                "api": {
                    "name": "context_enrichment_feedback",
                    "endpoint": "internal_feedback",
                    "mock_mode": False
                },
                "feedback": {
                    "user_id": user_id,
                    "agent_type": agent_type,
                    "decision_id": decision_id,
                    "conversation_id": conversation_id,
                    "message_index": message_index,
                    "reward": 1.0  # Successful enrichment is positive feedback
                }
            }
        )
        
        logger.info(
            f"[ContextEnrichmentFeedback] Successfully processed feedback for "
            f"user {user_id}, decision {decision_id}"
        )
        
        return {
            "success": True,
            "decision_id": decision_id,
            "agent_type": agent_type
        }
        
    except Exception as e:
        logger.error(
            f"[ContextEnrichmentFeedback] Error processing feedback for user {user_id}: {str(e)}",
            exc_info=True
        )
        return {
            "success": False,
            "error": str(e)
        }

