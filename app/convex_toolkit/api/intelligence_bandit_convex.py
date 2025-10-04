"""
Intelligence Bandit Convex API - Python wrapper for MAB operations.

This module ONLY handles Convex API calls, no business logic.
Follows the same patterns as other convex_toolkit API modules.
"""

import logging
from typing import Dict, Any, List, Optional
from app.convex_toolkit.api.base import call_convex_api
from app.convex_toolkit.convex_response_handler import unwrap_convex_response

logger = logging.getLogger(__name__)


async def initialize_user_arms(
    user_id: str,
    arms: List[Dict[str, Any]]
) -> Dict[str, Any]:
    """
    Initialize MAB arms for a user.
    
    Args:
        user_id: User ID
        arms: List of arm configurations [{arm_id, arm_name, description}, ...]
    
    Returns:
        Formatted response: {"success": bool, "data": Any, "message": str}
    """
    raw_response = await call_convex_api(
        path="api/intelligenceBandit/initializeArms",
        method="POST",
        args={"userId": user_id, "arms": arms},
        timeout=10
    )
    
    # Unwrap and return as-is (already has success/data/message structure)
    response = unwrap_convex_response(raw_response, context="initialize_arms")
    
    return {
        "success": response.success,
        "data": response.data,
        "message": response.message or response.error
    }


async def get_user_arms(user_id: str) -> List[Dict[str, Any]]:
    """
    Get user's MAB arms with current state.
    
    Args:
        user_id: User ID
    
    Returns:
        List of arm documents (empty list if none exist or on error)
    """
    raw_response = await call_convex_api(
        path="api/intelligenceBandit/getUserArms",
        method="POST",
        args={"userId": user_id},
        timeout=10
    )
    
    # Unwrap the response - Convex returns the array directly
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
    
    # 404 or other error - log as error since this breaks the MAB system
    logger.error(f"[MAB_API] Failed to get arms for user {user_id}: {response.error or response.message}")
    return []


async def create_decision_record(
    user_id: str,
    arm_pulled: str,
    triggered: bool,
    state_snapshot: Dict[str, Any],
    arms_state: List[Dict[str, Any]],
    job_id: Optional[str] = None
) -> Optional[str]:
    """
    Create MAB decision record.
    
    Args:
        user_id: User ID
        arm_pulled: ID of arm that was selected
        triggered: Whether analysis was triggered
        state_snapshot: User state at decision time
        arms_state: State of all arms at decision time
        job_id: Optional job ID if analysis was triggered
    
    Returns:
        Decision ID (Convex document ID) or None on error
    """
    args = {
        "userId": user_id,
        "armPulled": arm_pulled,
        "triggered": triggered,
        "state_snapshot": state_snapshot,
        "arms_state": arms_state,
    }
    
    if job_id:
        args["jobId"] = job_id
    
    raw_response = await call_convex_api(
        path="api/intelligenceBandit/createDecision",
        method="POST",
        args=args,
        timeout=10
    )
    
    # Unwrap response - decisionId returned directly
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
    
    logger.error(f"[MAB_API] Failed to create decision: {response.error or response.message}")
    return None


async def update_arm_performance(
    user_id: str,
    decision_id: str,
    value_score: float,
    version: Optional[int] = None,
    max_retries: int = 3
) -> Dict[str, Any]:
    """
    Update arm with reward after analysis completes using optimistic locking.

    Args:
        user_id: User ID
        decision_id: Decision record ID (Convex document ID)
        value_score: Reward value 0-1 (1=high value, 0=no value)
        version: Optional current version for optimistic locking
        max_retries: Maximum retry attempts for version conflicts

    Returns:
        Formatted response: {"success": bool, "data": Any, "message": str}
    """
    for attempt in range(max_retries):
        try:
            args = {
                "userId": user_id,
                "decisionId": decision_id,
                "valueScore": value_score
            }

            if version is not None:
                args["version"] = version

            raw_response = await call_convex_api(
                path="api/intelligenceBandit/updateArmPerformance",
                method="POST",
                args=args,
                timeout=10
            )

            # Unwrap and return formatted response
            response = unwrap_convex_response(raw_response, context="update_arm_performance")

            # If version mismatch, retry with new version
            if not response.success and "version mismatch" in str(response.error or response.message):
                if attempt < max_retries - 1:
                    # Extract new version from response data if available
                    new_version = response.data.get("version") if isinstance(response.data, dict) else None
                    if new_version:
                        version = new_version
                        continue
                break

            return {
                "success": response.success,
                "data": response.data,
                "message": response.message or response.error
            }

        except Exception as e:
            if attempt < max_retries - 1:
                continue
            else:
                logger.error(f"[MAB_API] Failed to update arm after {max_retries} attempts: {e}", exc_info=True)
                return {
                    "success": False,
                    "data": None,
                    "message": f"Failed after {max_retries} attempts: {str(e)}"
                }

    # Return the last response if all retries failed
    return {
        "success": False,
        "data": None,
        "message": "Max retries exceeded"
    }


async def get_bandit_performance(user_id: str) -> Dict[str, Any]:
    """
    Get MAB performance summary for monitoring.
    
    Args:
        user_id: User ID
    
    Returns:
        Performance summary dict or empty dict on error
    """
    raw_response = await call_convex_api(
        path="api/intelligenceBandit/getBanditPerformance",
        method="POST",
        args={"userId": user_id},
        timeout=10
    )
    
    # Unwrap response
    response = unwrap_convex_response(raw_response, context="get_bandit_performance")
    
    if response.success:
        data = response.data
        if isinstance(data, dict):
            return data
        return {}
    
    logger.warning(f"[MAB_API] Failed to get performance for user {user_id}: {response.error or response.message}")
    return {}


async def get_recent_decisions(
    user_id: str,
    limit: int = 20
) -> List[Dict[str, Any]]:
    """
    Get recent MAB decisions for debugging.
    
    Args:
        user_id: User ID
        limit: Max number of decisions to return
    
    Returns:
        List of decision records (empty list on error)
    """
    raw_response = await call_convex_api(
        path="api/intelligenceBandit/getRecentDecisions",
        method="POST",
        args={"userId": user_id, "limit": limit},
        timeout=10
    )
    
    # Unwrap response
    response = unwrap_convex_response(raw_response, context="get_recent_decisions")
    
    if response.success:
        data = response.data
        if isinstance(data, list):
            return data
        return []
    
    return []


async def get_arm_decision_history(
    user_id: str,
    arm_id: str,
    limit: int = 50
) -> List[Dict[str, Any]]:
    """
    Get decision history for a specific arm.
    
    Args:
        user_id: User ID
        arm_id: Arm ID to get history for
        limit: Max number of decisions to return
    
    Returns:
        List of decision records (empty list on error)
    """
    raw_response = await call_convex_api(
        path="api/intelligenceBandit/getArmDecisionHistory",
        method="POST",
        args={"userId": user_id, "armId": arm_id, "limit": limit},
        timeout=10
    )
    
    # Unwrap response
    response = unwrap_convex_response(raw_response, context="get_arm_decision_history")
    
    if response.success:
        data = response.data
        if isinstance(data, list):
            return data
        return []
    
    return []

