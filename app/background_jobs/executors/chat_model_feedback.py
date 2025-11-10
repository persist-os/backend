"""
Chat Model Feedback Executor - Record user feedback for model selection.

Simplified: Only records user rating (1-5).
No engagement_score, latency_score, cost_efficiency computation.
"""

import logging
from typing import Dict, Any, Optional

from app.background_jobs.executors import register_executor
from app.background_jobs.types.job_types import JobType

from app.services.adaptive_model_selector import adaptive_model_selector
from app.services.model_reward_calculator import normalize_rating

logger = logging.getLogger(__name__)


@register_executor(JobType.CHAT_MODEL_FEEDBACK)
async def execute_chat_model_feedback(
    user_id: str,
    payload: Dict[str, Any]
) -> Dict[str, Any]:
    """
    Record user feedback for model selection.
    
    Simplified: Only record user rating (1-5).
    No engagement_score, latency_score, cost_efficiency computation.
    
    Args:
        user_id: User ID
        payload: Dict containing:
            - rating: Optional star rating (1-5)
            - decision_id: Model selection decision ID
    
    Returns:
        Dict with:
            - success: bool
            - rating: Optional[int] (1-5 if provided)
            - final_reward: Optional[float] (0.0-1.0 if rating provided)
    """
    try:
        decision_id = payload.get("decision_id")
        rating = payload.get("rating")  # 1-5 from user
        
        # Validate required fields
        if not decision_id:
            logger.warning("[ChatModelFeedback] No decision_id in payload, skipping")
            return {"success": False, "error": "No decision_id provided"}
        
        logger.info(
            f"[CHAT_MAB_FLOW] ⭐ FEEDBACK RECEIVED | user={user_id} | decision={decision_id} | "
            f"rating={rating}"
        )
        
        # IF user provided rating:
        if rating is not None:
            # Normalize rating to 0-1
            final_reward = normalize_rating(rating)  # 1→0.0, 5→1.0
            
            # Extract feedback_id and feedback_text from payload
            feedback_id = payload.get("feedback_id")
            feedback_text = payload.get("feedback_text")
            
            # Update arm performance via SDK (Bayesian update)
            # Pass feedback info in metadata for Convex update
            update_success = await adaptive_model_selector.update_reward(
                decision_id=decision_id,
                signals={"explicit_rating": final_reward},  # Only signal: user rating
                user_id=user_id,
                agent_type="chat",
                metadata={
                    "rating": rating,
                    "feedback_id": feedback_id,
                    "feedback_text": feedback_text,
                },
            )
            
            if not update_success:
                logger.error(f"[ChatModelFeedback] Failed to update reward for decision {decision_id}")
                return {"success": False, "error": "Failed to update reward"}
            
            logger.info(
                f"[CHAT_MAB_FLOW] ✅ FEEDBACK PROCESSED | user={user_id} | decision={decision_id} | "
                f"rating={rating} | final_reward={final_reward:.3f}"
            )
            
            return {
                "success": True,
                "rating": rating,
                "final_reward": final_reward,
            }
        else:
            # No rating - just record decision (no reward update)
            # Decision already exists in Convex, just return success
            logger.info(
                f"[CHAT_MAB_FLOW] 📝 DECISION RECORDED (no feedback) | user={user_id} | decision={decision_id}"
            )
            return {
                "success": True,
                "message": "Decision recorded (no feedback)",
                "rating": None,
            }
        
    except Exception as e:
        logger.error(
            f"[ChatModelFeedback] Error processing feedback: {str(e)}",
            exc_info=True
        )
        return {"success": False, "error": str(e)}


# TODO: Future Optimization Phase
# When we have 100+ feedback points per user:
# 1. Generate test cases from user feedback (agent-based extraction)
# 2. Build Convergence config from existing arms
# 3. Run run_optimization() with test cases + evaluator
# 4. Save validated configs
# See: .cursor/documentation/ARM_EVOLUTION_WITH_VALIDATION_PROPOSAL.md
#
# TODO: Evolution Trigger
# if feedback_count >= 100:  # Threshold for optimization
#     await trigger_chat_model_optimization(...)

