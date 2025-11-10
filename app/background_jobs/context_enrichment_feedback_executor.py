"""
Context Enrichment Feedback Executor - Record user feedback for context enrichment.

Simplified: Only record user rating (1-5).
No engagement_score computation from conversation patterns.
"""
import logging
from typing import Dict, Any

from app.services.convergence_runtime_service import convergence_runtime_service

logger = logging.getLogger(__name__)


async def execute_context_enrichment_feedback(
    user_id: str,
    payload: Dict[str, Any]
) -> Dict[str, Any]:
    """
    Record user feedback for context enrichment.
    
    Simplified: Only record user rating (1-5).
    No engagement_score computation from conversation patterns.
    
    Args:
        user_id: User ID
        payload: Dict containing:
            - decision_id: Convex decision record ID
            - conversation_id: Convex conversation ID (optional, for logging)
            - message_index: Index of assistant message (optional, for logging)
            - agent_type: Agent type ("chat", "widget", "discovery")
            - rating: Optional explicit rating (1-5) - if provided, updates arm
    
    Returns:
        Dict with:
            - success: bool
            - rating: Optional[int] (1-5 if provided)
            - final_reward: Optional[float] (0.0-1.0 if rating provided)
            - error: str (optional)
    """
    try:
        decision_id = payload.get("decision_id")
        conversation_id = payload.get("conversation_id")
        message_index = payload.get("message_index")  # Optional - may be None
        agent_type = payload.get("agent_type", "chat")
        rating = payload.get("rating")  # 1-5 from user (optional)
        
        # Validate required fields
        if not decision_id:
            logger.warning(f"[ContextEnrichmentFeedback] No decision_id in payload, skipping")
            return {"success": False, "error": "No decision_id provided"}
        
        # If message_index is missing, try to fetch from decision
        if message_index is None:
            try:
                from app.convex_toolkit.api.context_enrichment_convex import get_decision_by_id
                decision_result = await get_decision_by_id(user_id, decision_id)
                decision = decision_result.get("decision") or decision_result.get("data") or decision_result
                if decision and decision.get("messageIndex") is not None:
                    message_index = decision.get("messageIndex")
                    logger.info(
                        f"[ContextEnrichmentFeedback] Fetched message_index={message_index} from decision {decision_id}"
                    )
                else:
                    logger.warning(
                        f"[ContextEnrichmentFeedback] Decision {decision_id} has no messageIndex, "
                        f"feedback may not link correctly"
                    )
            except Exception as e:
                logger.error(
                    f"[ContextEnrichmentFeedback] Failed to fetch message_index from decision: {e}",
                    exc_info=True
                )
                # Continue without message_index - may still work if decision has it
        
        logger.info(
            f"[ContextEnrichmentFeedback] Processing feedback | "
            f"user: {user_id} | decision: {decision_id} | "
            f"conversation: {conversation_id} | message: {message_index} | "
            f"rating: {rating}"
        )
        
        # IF user provided rating:
        if rating is not None:
            # Normalize rating from 1-5 to 0.0-1.0
            final_reward = (rating - 1) / 4.0  # 1 → 0.0, 5 → 1.0
            
            # Extract feedback_id and feedback_text from payload
            feedback_id = payload.get("feedback_id")
            feedback_text = payload.get("feedback_text")
            
            # Update arm performance via SDK
            # Pass rating directly (simplified - no engagement_score computation)
            # Pass feedback info in metadata
            update_success = await convergence_runtime_service.update_reward(
                decision_id=decision_id,
                engagement=final_reward,  # Backward compatibility: pass as engagement
                grading=None,  # Always None (not used)
                user_id=user_id,
                agent_type=agent_type,
                rating=rating,  # Pass rating directly
                metadata={
                    "feedback_id": feedback_id,
                    "feedback_text": feedback_text,
                },
            )
            
            if not update_success:
                logger.warning(
                    f"[ContextEnrichmentFeedback] Reward update failed | "
                    f"decision: {decision_id} | user: {user_id}"
                )
                return {
                    "success": False,
                    "error": "Reward update failed",
                    "decision_id": decision_id,
                    "rating": rating,
                    "final_reward": final_reward,
                }
            
            logger.info(
                f"[ContextEnrichmentFeedback] Updated reward | decision={decision_id} | "
                f"rating={rating} | reward={final_reward:.3f} | success=True"
            )
            
            return {
                "success": True,
                "decision_id": decision_id,
                "agent_type": agent_type,
                "rating": rating,
                "final_reward": final_reward,
            }
        else:
            # No rating - decision exists, no reward update
            logger.info(
                f"[ContextEnrichmentFeedback] Decision recorded (no feedback) | "
                f"decision={decision_id} | user={user_id}"
            )
            return {
                "success": True,
                "message": "Decision recorded (no feedback)",
                "decision_id": decision_id,
                "rating": None,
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


# TODO: Future Optimization Phase
# When we have 100+ feedback points per user:
# 1. Generate test cases from user feedback
# 2. Run Convergence optimization with test cases
# 3. Save validated configs

