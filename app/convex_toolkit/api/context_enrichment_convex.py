"""
Convex API wrappers for Context Enrichment MAB operations.
"""

import logging
from typing import List, Dict, Any, Optional
from app.convex_toolkit.api.base import call_convex_api
from app.convex_toolkit.convex_response_handler import unwrap_convex_response

logger = logging.getLogger(__name__)


async def delete_user_arms(
    user_id: str,
    agent_type: str = "chat"
) -> Dict[str, Any]:
    """
    Delete all MAB arms for a user + agent type.
    
    Args:
        user_id: User ID
        agent_type: Agent type ("chat", "widget", "discovery")
    
    Returns:
        Dict with success status and deletedCount
    """
    try:
        raw_response = await call_convex_api(
            path="api/contextEnrichmentBandit/deleteUserArms",
            method="POST",
            args={
                "userId": user_id,
                "agentType": agent_type
            },
            timeout=10
        )
        
        response = unwrap_convex_response(raw_response, context="delete_user_arms")
        return {
            "success": response.success,
            "data": response.data,
            "message": response.message or response.error
        }
    except Exception as e:
        logger.error(f"[ContextEnrichmentConvex] Failed to delete arms: {str(e)}", exc_info=True)
        raise


async def initialize_user_arms(
    user_id: str,
    agent_type: str,
    arms: List[Dict[str, Any]]
) -> Dict[str, Any]:
    """
    Initialize MAB arms for a user + agent type.
    
    Args:
        user_id: User ID
        agent_type: Agent type ("chat", "widget", "discovery")
        arms: List of arm definitions from CONTEXT_STRATEGY_ARMS
    
    Returns:
        Dict with success status
    """
    try:
        # Transform arms from backend format (name) to Convex format (arm_name)
        # Pattern 3: Pydantic <-> Convex (snake_case to camelCase + field name mapping)
        transformed_arms = [
            {
                "arm_id": arm.get("arm_id"),
                "arm_name": arm.get("name") or arm.get("arm_name", arm.get("arm_id")),  # Map 'name' → 'arm_name'
                "description": arm.get("description", ""),
                "params": arm.get("params", {}),
            }
            for arm in arms
        ]
        
        raw_response = await call_convex_api(
            path="api/contextEnrichmentBandit/initializeArms",
            method="POST",
            args={
                "userId": user_id,
                "agentType": agent_type,
                "arms": transformed_arms  # Use transformed arms
            },
            timeout=10
        )
        
        response = unwrap_convex_response(raw_response, context="initialize_arms")
        return {
            "success": response.success,
            "data": response.data,
            "message": response.message or response.error
        }
    except Exception as e:
        logger.error(f"[ContextEnrichmentConvex] Failed to initialize arms: {str(e)}", exc_info=True)
        raise


async def get_user_arms(
    user_id: str,
    agent_type: str = "chat"
) -> List[Dict[str, Any]]:
    """
    Get MAB arms for a user + agent type.
    
    Args:
        user_id: User ID
        agent_type: Agent type ("chat", "widget", "discovery")
    
    Returns:
        List of arm dictionaries
    """
    try:
        raw_response = await call_convex_api(
            path="api/contextEnrichmentBandit/getUserArms",
            method="POST",
            args={
                "userId": user_id,
                "agentType": agent_type
            },
            timeout=10
        )
        
        response = unwrap_convex_response(raw_response, context="get_user_arms")
        
        if response.success:
            data = response.data
            # The endpoint returns the array directly (not wrapped in data field)
            if isinstance(data, list):
                return data
            # If it's wrapped in another layer, unwrap it
            if isinstance(data, dict) and "data" in data:
                inner_data = data.get("data", [])
                if isinstance(inner_data, list):
                    return inner_data
            return []
        
        logger.error(f"[ContextEnrichmentConvex] Failed to get arms for user {user_id}: {response.error or response.message}")
        return []
    except Exception as e:
        logger.error(f"[ContextEnrichmentConvex] Failed to get arms: {str(e)}", exc_info=True)
        return []


async def create_decision_record(
    user_id: str,
    agent_type: str,
    arm_pulled: str,
    strategy_used: Dict[str, Any],
    arms_state: List[Dict[str, Any]],
    conversation_id: str,
    message_index: int
) -> Optional[str]:
    """
    Create a decision record in Convex.
    
    conversation_id and message_index are now required (not optional).
    
    Args:
        user_id: User ID
        agent_type: Agent type
        arm_pulled: ID of arm that was selected
        strategy_used: Strategy parameters used
        arms_state: Snapshot of all arms at decision time
        conversation_id: Conversation ID (required)
        message_index: Message index (required)
    
    Returns:
        Decision ID or None on error
    """
    try:
        # Validate required fields
        if not conversation_id:
            logger.error(
                f"[ContextEnrichmentConvex] create_decision_record called without conversation_id | "
                f"user={user_id} | agent={agent_type}"
            )
            raise ValueError("conversation_id is required")
        
        if message_index is None:
            logger.error(
                f"[ContextEnrichmentConvex] create_decision_record called without message_index | "
                f"user={user_id} | agent={agent_type} | conversation={conversation_id}"
            )
            raise ValueError("message_index is required")
        
        args = {
            "userId": user_id,
            "agentType": agent_type,
            "armPulled": arm_pulled,
            "strategyUsed": strategy_used,
            "arms_state": arms_state,
            "conversationId": conversation_id,  # Always include
            "messageIndex": message_index,  # Always include
        }
        
        raw_response = await call_convex_api(
            path="api/contextEnrichmentBandit/createDecision",
            method="POST",
            args=args,
            timeout=10
        )
        
        response = unwrap_convex_response(raw_response, context="create_decision")
        
        if response.success:
            # The endpoint returns the decisionId string directly
            data = response.data
            if isinstance(data, str):
                return data
            # If it's wrapped, extract it
            if isinstance(data, dict) and "decisionId" in data:
                return data.get("decisionId")
            return data
        
        logger.error(f"[ContextEnrichmentConvex] Failed to create decision: {response.error or response.message}")
        return None
    except Exception as e:
        logger.error(f"[ContextEnrichmentConvex] Failed to create decision: {str(e)}", exc_info=True)
        return None


async def update_decision_context(
    decision_id: str,
    conversation_id: str,
    message_index: int
) -> Dict[str, Any]:
    """
    Update decision record with conversation context after message persistence.
    
    This fixes the bug where decisions are created before conversation_id/message_index
    are available. Called after the conversation message is successfully persisted.
    
    Args:
        decision_id: Decision ID to update
        conversation_id: Convex conversation ID
        message_index: Index of assistant message in conversation
    
    Returns:
        Dict with success status
    """
    try:
        raw_response = await call_convex_api(
            path="api/contextEnrichmentBandit/updateDecisionContext",
            method="POST",
            args={
                "decisionId": decision_id,
                "conversationId": conversation_id,
                "messageIndex": message_index
            },
            timeout=10
        )
        
        response = unwrap_convex_response(raw_response, context="update_decision_context")
        
        return {
            "success": response.success,
            "data": response.data,
            "message": response.message or response.error
        }
    except Exception as e:
        logger.error(f"[ContextEnrichmentConvex] Failed to update decision context: {str(e)}", exc_info=True)
        raise


async def update_arm_performance(
    user_id: str,
    agent_type: str,
    decision_id: str,
    rating: Optional[int],
    final_reward: Optional[float],
    computed_update: Optional[Dict[str, Any]] = None,
    feedback_id: Optional[str] = None,  # NEW: Feedback ID if feedback exists
    feedback_text: Optional[str] = None,  # NEW: Feedback text
) -> Dict[str, Any]:
    """
    Update arm performance with reward (Bayesian update).
    
    Simplified: Only accepts rating (1-5) and final_reward (0.0-1.0).
    No engagement_score, grading_score, latency_score, cost_efficiency.
    
    Args:
        user_id: User ID
        agent_type: Agent type
        decision_id: Decision ID to update
        rating: Optional user rating (1-5) - only if user rated
        final_reward: Optional final reward (0.0-1.0) - computed from rating
        computed_update: Optional pre-computed Bayesian update values from SDK.
            If provided, Convex will use these values instead of computing them.
    
    Returns:
        Dict with success status
    """
    try:
        args = {
            "userId": user_id,
            "agentType": agent_type,
            "decisionId": decision_id,
        }
        
        # Only include rating and finalReward if rating was provided
        if rating is not None and final_reward is not None:
            args["rating"] = rating
            args["finalReward"] = final_reward
            # Include feedback_id and feedback_text if provided
            if feedback_id:
                args["feedbackId"] = feedback_id
            if feedback_text:
                args["feedbackText"] = feedback_text
        
        if computed_update:
            # Pass pre-computed values from SDK to Convex
            args["computedUpdate"] = computed_update
        
        raw_response = await call_convex_api(
            path="api/contextEnrichmentBandit/updateArmPerformance",
            method="POST",
            args=args,
            timeout=10
        )
        
        response = unwrap_convex_response(raw_response, context="update_arm_performance")
        
        return {
            "success": response.success,
            "data": response.data,
            "message": response.message or response.error
        }
    except Exception as e:
        logger.error(f"[ContextEnrichmentConvex] Failed to update performance: {str(e)}", exc_info=True)
        raise


async def update_decision_with_feedback(
    decision_id: str,
    feedback_id: str,
    rating: int,
    final_reward: float,
    feedback_text: Optional[str] = None,
) -> Dict[str, Any]:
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
        Dict with success status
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
        
        raw_response = await call_convex_api(
            path="api/contextEnrichmentBandit/updateDecisionWithFeedback",
            method="POST",
            args=args,
            timeout=10
        )
        
        response = unwrap_convex_response(raw_response, context="update_decision_with_feedback")
        return {
            "success": response.success,
            "data": response.data,
            "message": response.message or response.error
        }
    except Exception as e:
        logger.error(f"[ContextEnrichmentConvex] Failed to update decision with feedback: {str(e)}", exc_info=True)
        raise


async def get_decision_by_id(
    user_id: str,
    decision_id: str
) -> Dict[str, Any]:
    """
    Get decision record by ID.
    
    Args:
        user_id: User ID
        decision_id: Decision record ID
        
    Returns:
        Dict with success flag and decision data
    """
    try:
        raw_response = await call_convex_api(
            path="api/contextEnrichmentBandit/getDecisionById",
            method="POST",
            args={
                "decisionId": decision_id
            },
            timeout=10
        )
        
        response = unwrap_convex_response(raw_response, context="get_decision_by_id")
        
        if response.success:
            if response.data:
                logger.info(f"[ContextEnrichmentConvex] Retrieved decision {decision_id}")
                return {
                    "success": True,
                    "data": response.data,
                    "decision": response.data
                }
            else:
                logger.warning(f"[ContextEnrichmentConvex] Decision {decision_id} not found")
                return {
                    "success": False,
                    "error": "Decision not found"
                }
        else:
            logger.error(f"[ContextEnrichmentConvex] Failed to get decision: {response.error}")
            return {
                "success": False,
                "error": response.error or "Unknown error"
            }
            
    except Exception as e:
        logger.error(f"[ContextEnrichmentConvex] Failed to get decision: {str(e)}", exc_info=True)
        raise
