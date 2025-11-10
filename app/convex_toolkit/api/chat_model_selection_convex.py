"""
Convex API wrappers for chat model selection MAB.

Follows Pattern 2: The Backend-to-Convex Bridge from patterns.md.
"""

import logging
from typing import Dict, Any, List, Optional

from app.convex_toolkit.api.base import call_convex_api
from app.convex_toolkit.convex_response_handler import unwrap_convex_response, StandardConvexResponse

logger = logging.getLogger(__name__)


async def get_user_arms(user_id: str, agent_type: str) -> List[Dict[str, Any]]:
    """
    Get arms for user/agent pair.
    
    Args:
        user_id: User ID
        agent_type: Agent type (e.g., "chat")
    
    Returns:
        List of arm dictionaries
    """
    try:
        response = await call_convex_api(
            path="api/chatModelSelection/getUserArms",
            method="POST",
            args={
                "userId": user_id,
                "agentType": agent_type,
            }
        )
        
        result = unwrap_convex_response(response, context="get_user_arms")
        
        if result.success and result.data:
            arms = result.data.get("arms", [])
            logger.debug(
                f"[CHAT_MAB_FLOW] 📥 LOADED ARMS (Convex) | user={user_id} | "
                f"agent={agent_type} | count={len(arms)}"
            )
            return arms
        return []
    except Exception as e:
        logger.error(f"Convex API call to get_user_arms failed: {e}", exc_info=True)
        return []


async def initialize_arms(
    user_id: str,
    agent_type: str,
    arms: List[Dict[str, Any]]
) -> StandardConvexResponse:
    """
    Initialize arms for cold-start users.
    
    Args:
        user_id: User ID
        agent_type: Agent type
        arms: List of arm dictionaries (with arm_id, name, params, description)
    
    Returns:
        StandardConvexResponse
    """
    try:
        # Transform snake_case from SDK to camelCase for Convex (Pattern 3: Pydantic <-> Convex)
        transformed_arms = [
            {
                "armId": arm.get("arm_id") or arm.get("armId", ""),
                "armName": arm.get("name") or arm.get("armName", ""),
                "params": arm.get("params", {}),
                "description": arm.get("description"),
            }
            for arm in arms
        ]
        
        response = await call_convex_api(
            path="api/chatModelSelection/initializeArms",
            method="POST",
            args={
                "userId": user_id,
                "agentType": agent_type,
                "arms": transformed_arms,
            }
        )
        
        result = unwrap_convex_response(response, context="initialize_arms")
        
        if result.success:
            logger.info(
                f"[CHAT_MAB_FLOW] 🎯 ARMS INITIALIZED | user={user_id} | agent={agent_type} | "
                f"arms={len(arms)} | Convex: stored"
            )
            for arm in arms:
                logger.info(
                    f"[CHAT_MAB_FLOW]   └─ Arm: {arm.get('name', arm.get('arm_id'))} | "
                    f"provider={arm.get('params', {}).get('provider')} | "
                    f"model={arm.get('params', {}).get('model_id')} | "
                    f"temp={arm.get('params', {}).get('temperature', 'N/A')}"
                )
        
        return result
    except Exception as e:
        logger.error(f"Convex API call to initialize_arms failed: {e}", exc_info=True)
        return StandardConvexResponse(success=False, error=str(e))


async def create_decision_record(
    user_id: str,
    agent_type: str,
    arm_pulled: str,
    strategy_used: Dict[str, Any],
    arms_state: List[Dict[str, Any]],
    conversation_id: str,
    message_index: int,
) -> Optional[str]:
    """
    Create decision record.
    
    conversation_id and message_index are now required (not optional).
    
    Args:
        user_id: User ID
        agent_type: Agent type
        arm_pulled: Selected arm ID
        strategy_used: Arm params
        arms_state: Arms snapshot
        conversation_id: Conversation ID (required)
        message_index: Message index (required)
    
    Returns:
        Decision ID or None
    """
    try:
        # Validate required fields
        if not conversation_id:
            logger.error(
                f"[ChatModelSelectionConvex] create_decision_record called without conversation_id | "
                f"user={user_id} | agent={agent_type}"
            )
            raise ValueError("conversation_id is required")
        
        if message_index is None:
            logger.error(
                f"[ChatModelSelectionConvex] create_decision_record called without message_index | "
                f"user={user_id} | agent={agent_type} | conversation={conversation_id}"
            )
            raise ValueError("message_index is required")
        
        args = {
            "userId": user_id,
            "agentType": agent_type,
            "armPulled": arm_pulled,
            "strategyUsed": strategy_used,
            "armsState": arms_state,
            "conversationId": conversation_id,  # Always include (required)
            "messageIndex": message_index,  # Always include (required)
        }
        
        response = await call_convex_api(
            path="api/chatModelSelection/createDecision",
            method="POST",
            args=args
        )
        
        result = unwrap_convex_response(response, context="create_decision_record")
        
        if result.success and result.data:
            decision_id = result.data.get("decisionId")
            logger.info(
                f"[CHAT_MAB_FLOW] 📝 DECISION CREATED (Convex) | user={user_id} | "
                f"agent={agent_type} | decision={decision_id} | arm={arm_pulled} | "
                f"arm_id_in_strategy={strategy_used.get('arm_id')} | "
                f"strategy_keys={list(strategy_used.keys())[:5]}"
            )
            return decision_id
        return None
    except Exception as e:
        logger.error(f"Convex API call to create_decision_record failed: {e}", exc_info=True)
        return None


async def update_arm_performance(
    user_id: str,
    agent_type: str,
    decision_id: str,
    rating: Optional[int],
    final_reward: Optional[float],
    computed_update: Dict[str, Any],
    feedback_id: Optional[str] = None,  # NEW: Feedback ID if feedback exists
    feedback_text: Optional[str] = None,  # NEW: Feedback text
) -> StandardConvexResponse:
    """
    Update arm performance with computed values from SDK.
    
    Simplified: Only accepts rating (1-5) and final_reward (0.0-1.0).
    No engagement_score, grading_score, latency_score, cost_efficiency.
    
    Args:
        user_id: User ID
        agent_type: Agent type
        decision_id: Decision ID
        rating: Optional user rating (1-5) - only if user rated
        final_reward: Optional final reward (0.0-1.0) - computed from rating
        computed_update: Pre-computed update values from SDK
    
    Returns:
        StandardConvexResponse
    """
    try:
        # Build args dict - rating and final_reward are optional (only if user rated)
        update_args = {
            "userId": user_id,
            "agentType": agent_type,
            "decisionId": decision_id,
            "computedUpdate": computed_update,
        }
        
        # Only include rating and finalReward if rating was provided
        if rating is not None and final_reward is not None:
            update_args["rating"] = rating
            update_args["finalReward"] = final_reward
            # Include feedback_id and feedback_text if provided
            if feedback_id:
                update_args["feedbackId"] = feedback_id
            if feedback_text:
                update_args["feedbackText"] = feedback_text
        
        response = await call_convex_api(
            path="api/chatModelSelection/updateArmPerformance",
            method="POST",
            args=update_args
        )
        
        result = unwrap_convex_response(response, context="update_arm_performance")
        
        if result.success:
            # Extract arm performance metrics for logging
            alpha_after = computed_update.get("alpha", 1)
            beta_after = computed_update.get("beta", 1)
            mean_after = computed_update.get("mean_estimate", 0.5)
            total_pulls = computed_update.get("total_pulls", 0)
            
            final_reward_str = f"{final_reward:.3f}" if final_reward is not None else "N/A"
            logger.info(
                f"[CHAT_MAB_FLOW] 🔄 ARM PERFORMANCE UPDATED (Convex) | "
                f"user={user_id} | agent={agent_type} | decision={decision_id} | "
                f"rating={rating} | final_reward={final_reward_str}"
            )
            logger.info(
                f"[CHAT_MAB_FLOW]   └─ BEFORE → AFTER: "
                f"alpha={alpha_after:.1f} | beta={beta_after:.1f} | "
                f"mean={mean_after:.3f} | pulls={total_pulls} | "
                f"total_reward={computed_update.get('total_reward', 0.0):.3f}"
            )
        
        return result
    except Exception as e:
        logger.error(f"Convex API call to update_arm_performance failed: {e}", exc_info=True)
        return StandardConvexResponse(success=False, error=str(e))


async def update_decision_with_feedback(
    decision_id: str,
    feedback_id: str,
    rating: int,
    final_reward: float,
    feedback_text: Optional[str] = None,
) -> StandardConvexResponse:
    """
    Directly update decision record with feedback data.
    No Bayesian updates - just linking feedback to decision.
    
    Args:
        decision_id: Decision ID
        feedback_id: Feedback ID (from feedback table)
        rating: User rating (1-5)
        final_reward: Normalized reward (0.0-1.0)
        feedback_text: Optional feedback text
    
    Returns:
        StandardConvexResponse
    """
    try:
        args = {
            "decisionId": decision_id,
            "feedbackId": feedback_id,
            "rating": rating,
            "finalReward": final_reward,
        }
        if feedback_text:
            args["feedbackText"] = feedback_text
        
        response = await call_convex_api(
            path="api/chatModelSelection/updateDecisionWithFeedback",
            method="POST",
            args=args
        )
        
        return unwrap_convex_response(response, context="update_decision_with_feedback")
    except Exception as e:
        logger.error(f"Convex API call to update_decision_with_feedback failed: {e}", exc_info=True)
        return StandardConvexResponse(success=False, error=str(e))


async def get_decision_by_id(user_id: str, decision_id: str) -> Dict[str, Any]:
    """
    Get decision record by ID.
    
    Args:
        user_id: User ID
        decision_id: Decision ID
    
    Returns:
        Dict with success flag and decision data (matches context_enrichment_convex pattern)
    """
    try:
        response = await call_convex_api(
            path="api/chatModelSelection/getDecision",
            method="POST",
            args={
                "userId": user_id,
                "decisionId": decision_id,
            }
        )
        
        unwrapped = unwrap_convex_response(response, context="get_decision_by_id")
        
        if unwrapped.success:
            if unwrapped.data:
                # Extract nested decision object from Convex response
                # Convex returns: { success: true, decision: {...} }
                # unwrapped.data = entire response, so extract decision from it
                decision_obj = unwrapped.data.get("decision") or unwrapped.data
                logger.info(f"[ChatModelSelectionConvex] Retrieved decision {decision_id}")
                logger.debug(
                    f"[CHAT_MAB_FLOW] 🔍 DECISION STRUCTURE | "
                    f"has_arm_id={bool(decision_obj.get('arm_id'))} | "
                    f"keys={list(decision_obj.keys()) if isinstance(decision_obj, dict) else 'not_dict'}"
                )
                return {
                    "success": True,
                    "data": decision_obj,  # ✅ Nested decision object
                    "decision": decision_obj  # ✅ Correct
                }
            else:
                logger.warning(f"[ChatModelSelectionConvex] Decision {decision_id} not found")
                return {
                    "success": False,
                    "error": "Decision not found"
                }
        else:
            logger.error(f"[ChatModelSelectionConvex] Failed to get decision: {unwrapped.error}")
            return {
                "success": False,
                "error": unwrapped.error or "Unknown error"
            }
            
    except Exception as e:
        logger.error(f"Convex API call to get_decision_by_id failed: {e}", exc_info=True)
        return {
            "success": False,
            "error": str(e)
        }


async def count_user_feedbacks(user_id: str, agent_type: str) -> int:
    """
    Count feedback records for user/agent pair.
    
    Counts decisions with feedback (has rating or updated reward).
    
    Args:
        user_id: User ID
        agent_type: Agent type (e.g., "chat")
    
    Returns:
        Count of feedback records
    """
    try:
        response = await call_convex_api(
            path="api/chatModelSelection/countFeedbacks",
            method="POST",
            args={
                "userId": user_id,
                "agentType": agent_type,
            }
        )
        
        result = unwrap_convex_response(response, context="count_user_feedbacks")
        
        if result.success and result.data:
            count = result.data.get("count", 0)
            logger.debug(
                f"[CHAT_MAB_FLOW] 📊 FEEDBACK COUNT (Convex) | user={user_id} | "
                f"agent={agent_type} | count={count}"
            )
            return count
        return 0
    except Exception as e:
        logger.error(f"Convex API call to count_user_feedbacks failed: {e}", exc_info=True)
        return 0

