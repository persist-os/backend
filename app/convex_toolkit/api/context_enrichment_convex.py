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
        raw_response = await call_convex_api(
            path="api/contextEnrichmentBandit/initializeArms",
            method="POST",
            args={
                "userId": user_id,
                "agentType": agent_type,
                "arms": arms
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
    conversation_id: Optional[str] = None,
    message_index: Optional[int] = None
) -> Optional[str]:
    """
    Create a decision record in Convex.
    
    Args:
        user_id: User ID
        agent_type: Agent type
        arm_pulled: ID of arm that was selected
        strategy_used: Strategy parameters used
        arms_state: Snapshot of all arms at decision time
        conversation_id: Optional conversation ID
        message_index: Optional message index
    
    Returns:
        Decision ID or None on error
    """
    try:
        args = {
            "userId": user_id,
            "agentType": agent_type,
            "armPulled": arm_pulled,
            "strategyUsed": strategy_used,
            "arms_state": arms_state,
        }
        
        if conversation_id:
            args["conversationId"] = conversation_id
        if message_index is not None:
            args["messageIndex"] = message_index
        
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
    engagement_score: float,
    grading_score: Optional[float],
    final_reward: float
) -> Dict[str, Any]:
    """
    Update arm performance with reward (Bayesian update).
    
    Args:
        user_id: User ID
        agent_type: Agent type
        decision_id: Decision ID to update
        engagement_score: Engagement metric (0-1)
        grading_score: Optional quality metric (0-1)
        final_reward: Final combined reward (0-1)
    
    Returns:
        Dict with success status
    """
    try:
        args = {
            "userId": user_id,
            "agentType": agent_type,
            "decisionId": decision_id,
            "engagementScore": engagement_score,
            "finalReward": final_reward
        }
        
        if grading_score is not None:
            args["gradingScore"] = grading_score
        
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
