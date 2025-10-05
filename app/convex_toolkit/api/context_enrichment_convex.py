"""
Context Enrichment MAB Convex API - CRUD operations for context enrichment MAB.

Reuses existing MAB patterns from intelligence_bandit_convex.py.
"""

import logging
from typing import Dict, Any, List, Optional
from app.convex_toolkit.api.base import call_convex_api

logger = logging.getLogger(__name__)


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
        arms: List of arm definitions with arm_id, arm_name, params, description
    
    Returns:
        Response dict with success status
    """
    try:
        response = await call_convex_api(
            path="api/contextEnrichmentBandit/initializeArms",
            method="POST",
            args={
                "userId": user_id,
                "agentType": agent_type,
                "arms": arms
            },
            timeout=10
        )
        return response
    except Exception as e:
        logger.error(f"[ContextEnrichmentConvex] Failed to initialize arms: {str(e)}", exc_info=True)
        return {"success": False, "error": str(e)}


async def get_user_arms(user_id: str, agent_type: str) -> List[Dict[str, Any]]:
    """
    Get user's MAB arms for a specific agent type.
    
    Args:
        user_id: User ID
        agent_type: Agent type
    
    Returns:
        List of arm records or empty list if not found
    """
    try:
        response = await call_convex_api(
            path="api/contextEnrichmentBandit/getUserArms",
            method="POST",
            args={
                "userId": user_id,
                "agentType": agent_type
            },
            timeout=10
        )
        
        if response.get("success"):
            return response.get("data", [])
        return []
    except Exception as e:
        logger.error(f"[ContextEnrichmentConvex] Failed to get user arms: {str(e)}", exc_info=True)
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
    Create MAB decision record in Convex.
    
    Args:
        user_id: User ID
        agent_type: Agent type
        arm_pulled: ID of selected arm
        strategy_used: Strategy parameters used
        arms_state: State of all arms at decision time
        conversation_id: Optional conversation ID (if available)
        message_index: Optional message index (if available)
    
    Returns:
        Decision ID or None if failed
    """
    try:
        args = {
            "userId": user_id,
            "agentType": agent_type,
            "armPulled": arm_pulled,
            "strategyUsed": strategy_used,
            "arms_state": arms_state
        }
        
        if conversation_id:
            args["conversationId"] = conversation_id
        if message_index is not None:
            args["messageIndex"] = message_index
        
        response = await call_convex_api(
            path="api/contextEnrichmentBandit/createDecision",
            method="POST",
            args=args,
            timeout=10
        )
        
        if response.get("success"):
            return response.get("data")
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
    
    This fixes the issue where decisions are created before conversation_id
    and message_index are available.
    
    Args:
        decision_id: Decision record ID
        conversation_id: Convex conversation ID
        message_index: Index of assistant message in conversation
    
    Returns:
        Response dict with success status
    """
    try:
        response = await call_convex_api(
            path="api/contextEnrichmentBandit/updateDecisionContext",
            method="POST",
            args={
                "decisionId": decision_id,
                "conversationId": conversation_id,
                "messageIndex": message_index
            },
            timeout=10
        )
        return response
    except Exception as e:
        logger.error(f"[ContextEnrichmentConvex] Failed to update decision context: {str(e)}", exc_info=True)
        return {"success": False, "error": str(e)}


async def update_arm_performance(
    user_id: str,
    agent_type: str,
    decision_id: str,
    engagement_score: float,
    grading_score: Optional[float],
    final_reward: float
) -> Dict[str, Any]:
    """
    Update arm with reward after observing outcome.
    
    Uses Bayesian update to adjust Beta distribution parameters.
    
    Args:
        user_id: User ID
        agent_type: Agent type
        decision_id: Decision record ID
        engagement_score: Engagement score (0-1)
        grading_score: Optional LLM grading score (0-1)
        final_reward: Final composite reward (0-1)
    
    Returns:
        Response dict with success status
    """
    try:
        args = {
            "userId": user_id,
            "agentType": agent_type,
            "decisionId": decision_id,
            "engagementScore": engagement_score,
            "finalReward": final_reward
        }
        
        # Only include gradingScore if it's not None
        if grading_score is not None:
            args["gradingScore"] = grading_score
        
        response = await call_convex_api(
            path="api/contextEnrichmentBandit/updateArmPerformance",
            method="POST",
            args=args,
            timeout=10
        )
        return response
    except Exception as e:
        logger.error(f"[ContextEnrichmentConvex] Failed to update arm performance: {str(e)}", exc_info=True)
        return {"success": False, "error": str(e)}


async def get_bandit_performance(user_id: str, agent_type: str) -> Dict[str, Any]:
    """
    Get MAB performance summary for a user + agent type.
    
    Args:
        user_id: User ID
        agent_type: Agent type
    
    Returns:
        Dict with performance metrics or empty dict if failed
    """
    try:
        response = await call_convex_api(
            path="api/contextEnrichmentBandit/getBanditPerformance",
            method="POST",
            args={
                "userId": user_id,
                "agentType": agent_type
            },
            timeout=10
        )
        
        if response.get("success"):
            return response.get("data", {})
        return {}
    except Exception as e:
        logger.error(f"[ContextEnrichmentConvex] Failed to get bandit performance: {str(e)}", exc_info=True)
        return {}

