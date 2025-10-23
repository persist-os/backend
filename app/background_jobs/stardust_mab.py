"""
Stardust MAB (Multi-Armed Bandit)

Uses Thompson Sampling to learn optimal stardust promotion thresholds per user.
This allows the system to personalize - some users like exploratory auto-projects,
others prefer only high-confidence promotions.

🌟 STARDUST SYSTEM:
- MAB Arms represent different promotion strategies (threshold levels)
- The system learns which strategy works best for each user based on project quality
- Adapts to user preferences: exploratory vs. confident promotions

Part of the AI-Native Living Intelligence architecture - self-learning emergence.
"""

import logging
from typing import Dict, Any, Optional
from datetime import datetime
import numpy as np

from app.convex_toolkit.api.intelligence_bandit_convex import (
    initialize_user_arms,
    get_user_arms,
    create_decision_record,
    update_arm_performance,
    get_recent_decisions,
)

logger = logging.getLogger(__name__)


# === MAB ARM DEFINITIONS ===

STARDUST_PROMOTION_ARMS = [
    {
        "arm_id": "confident_only",
        "description": "High confidence only (0.8+ threshold)",
        "params": {"threshold": 0.8},
        "initial_alpha": 1.0,  # Beta distribution prior
        "initial_beta": 1.0,
    },
    {
        "arm_id": "moderate_confidence",
        "description": "Moderate confidence (0.6+ threshold)",
        "params": {"threshold": 0.6},
        "initial_alpha": 1.0,
        "initial_beta": 1.0,
    },
    {
        "arm_id": "exploratory",
        "description": "Exploratory - create more projects (0.4+ threshold)",
        "params": {"threshold": 0.4},
        "initial_alpha": 1.0,
        "initial_beta": 1.0,
    },
]

DECISION_TYPE = "stardust_promotion"


# === THOMPSON SAMPLING FUNCTIONS ===

async def get_stardust_threshold_for_user(user_id: str) -> float:
    """
    Get optimal stardust promotion threshold for user via Thompson Sampling.
    
    Uses the MAB system to select the best arm (strategy) based on past
    performance. Returns the threshold parameter from the winning arm.
    
    Args:
        user_id: User ID
    
    Returns:
        Confidence threshold for promotion (0-1)
    """
    try:
        logger.info(f"🎯 [STARDUST MAB] Getting threshold for user {user_id}")
        
        # Get or initialize arms for this user
        arm_states = await _get_or_initialize_arms(user_id)
        
        # Thompson Sampling: sample from each arm's Beta distribution
        arm_samples = []
        for arm in STARDUST_PROMOTION_ARMS:
            arm_id = arm["arm_id"]
            state = arm_states.get(arm_id, {"alpha": 1.0, "beta": 1.0})
            
            # Sample from Beta(alpha, beta)
            alpha = state.get("alpha", 1.0)
            beta = state.get("beta", 1.0)
            sample = np.random.beta(alpha, beta)
            
            arm_samples.append({
                "arm_id": arm_id,
                "sample": sample,
                "threshold": arm["params"]["threshold"],
                "alpha": alpha,
                "beta": beta,
            })
        
        # Select arm with highest sample
        winner = max(arm_samples, key=lambda x: x["sample"])
        
        logger.info(f"🎲 [STARDUST MAB] Thompson Sampling selected: {winner['arm_id']} (threshold={winner['threshold']:.2f})")
        arm_samples_str = [(a['arm_id'], f"{a['sample']:.3f}") for a in arm_samples]
        logger.debug(f"   - Arm samples: {arm_samples_str}")
        
        # Record decision for tracking
        await _record_decision(user_id, winner["arm_id"], winner["threshold"])
        
        return winner["threshold"]
        
    except Exception as e:
        logger.error(f"❌ [STARDUST MAB] Error getting threshold: {str(e)}", exc_info=True)
        return 0.7  # Default fallback


async def track_stardust_promotion_event(
    user_id: str,
    stardust_id: str,
    project_id: str,
    threshold_used: float,
    stardust_confidence: str
):
    """
    Track a stardust promotion event for later reward calculation.
    
    Creates a decision record that will be updated with reward after 7 days.
    
    Args:
        user_id: User ID
        stardust_id: Promoted stardust ID
        project_id: Created project ID
        threshold_used: Threshold that triggered promotion
        stardust_confidence: Stardust confidence at promotion
    """
    try:
        logger.info(f"📊 [STARDUST MAB] Tracking promotion event: stardust={stardust_id}, project={project_id}")
        
        # Find which arm made this decision based on threshold
        arm_id = _get_arm_for_threshold(threshold_used)
        
        if not arm_id:
            logger.warning(f"⚠️ [STARDUST MAB] Could not find arm for threshold={threshold_used}")
            return
        
        # Get current arms state for snapshot
        arms = await get_user_arms(user_id)
        stardust_arms = [arm for arm in arms if arm.get("armId", "").startswith("stardust_")]
        
        # Create decision record with promotion metadata
        decision_id = await create_decision_record(
            user_id=user_id,
            arm_pulled=f"stardust_{arm_id}",
            triggered=True,  # Promotion was triggered
            state_snapshot={
                "stardust_id": stardust_id,
                "project_id": project_id,
                "threshold_used": threshold_used,
                "stardust_confidence": stardust_confidence,
                "promotion_time": datetime.now().timestamp(),
                "decision_type": DECISION_TYPE,
            },
            arms_state=stardust_arms,
            job_id=project_id  # Use project_id as job_id for tracking
        )
        
        if decision_id:
            logger.debug(f"✅ [STARDUST MAB] Promotion tracked as decision {decision_id}")
        else:
            logger.warning(f"⚠️ [STARDUST MAB] Failed to create decision record")
        
    except Exception as e:
        logger.warning(f"⚠️ [STARDUST MAB] Failed to track event: {str(e)}")


async def record_stardust_promotion_outcome(
    user_id: str,
    stardust_id: str,
    project_id: str,
    project_quality: float
):
    """
    Record the outcome of a stardust promotion after observing project quality.
    
    Finds the decision record (using project_id as job_id) and updates it with reward.
    
    Args:
        user_id: User ID
        stardust_id: Stardust that was promoted
        project_id: Project that was created
        project_quality: Quality score (0-1) based on activity
    """
    try:
        logger.info(f"🎯 [STARDUST MAB] Recording outcome: project={project_id}, quality={project_quality:.2f}")
        
        # Get recent decisions and find the one for this project
        decisions = await get_recent_decisions(user_id, limit=100)
        
        # Find decision with matching project_id (stored as job_id)
        decision_id = None
        for decision in decisions:
            if decision.get("jobId") == project_id:
                decision_id = decision.get("_id")
                break
        
        if not decision_id:
            logger.warning(f"⚠️ [STARDUST MAB] Could not find decision for project={project_id}")
            return
        
        # Update arm performance with quality as reward (0-1 scale)
        result = await update_arm_performance(
            user_id=user_id,
            decision_id=decision_id,
            value_score=project_quality
        )
        
        if result.get("success"):
            logger.info(f"✅ [STARDUST MAB] Outcome recorded, MAB learning updated (quality={project_quality:.2f})")
        else:
            logger.error(f"❌ [STARDUST MAB] Failed to update arm: {result.get('message')}", exc_info=True)
        
    except Exception as e:
        logger.error(f"❌ [STARDUST MAB] Error recording outcome: {str(e)}", exc_info=True)


# === HELPER FUNCTIONS ===

async def _get_or_initialize_arms(user_id: str) -> Dict[str, Dict[str, float]]:
    """Get or initialize MAB arms for user using existing API."""
    try:
        # Get all user arms
        arms = await get_user_arms(user_id)
        
        # Filter to stardust promotion arms
        stardust_arms = [arm for arm in arms if arm.get("armId", "").startswith("stardust_")]
        
        # If no stardust arms exist, initialize them
        if not stardust_arms:
            logger.info(f"🎲 [STARDUST MAB] Initializing stardust promotion arms for user {user_id}")
            
            # Convert to expected format for initialization
            arms_config = [
                {
                    "arm_id": f"stardust_{arm['arm_id']}",  # Prefix to avoid collision
                    "arm_name": arm["description"],
                    "description": arm["description"],
                }
                for arm in STARDUST_PROMOTION_ARMS
            ]
            
            result = await initialize_user_arms(user_id, arms_config)
            
            if not result.get("success"):
                logger.error(f"❌ [STARDUST MAB] Failed to initialize arms: {result.get('message')}", exc_info=True)
                return {}
            
            # Fetch newly created arms
            arms = await get_user_arms(user_id)
            stardust_arms = [arm for arm in arms if arm.get("armId", "").startswith("stardust_")]
        
        # Convert to dict keyed by original arm_id (without stardust_ prefix)
        arm_states = {}
        for arm in stardust_arms:
            arm_id = arm.get("armId", "").replace("stardust_", "")  # Remove prefix
            arm_states[arm_id] = {
                "alpha": arm.get("alpha", 1.0),
                "beta": arm.get("beta", 1.0),
                "pulls": arm.get("pulls", 0),
                "rewards": arm.get("totalReward", 0),
                "mean_reward": arm.get("winRate", 0),
            }
        
        return arm_states
        
    except Exception as e:
        logger.error(f"❌ [STARDUST MAB] Error initializing arms: {str(e)}", exc_info=True)
        return {}


async def _record_decision(user_id: str, arm_id: str, threshold: float) -> Optional[str]:
    """Record which arm was selected using existing API."""
    try:
        # Get current arms state for snapshot
        arms = await get_user_arms(user_id)
        stardust_arms = [arm for arm in arms if arm.get("armId", "").startswith("stardust_")]
        
        # Convert arms to format expected by banditArmValidator
        formatted_arms = []
        for arm in stardust_arms:
            formatted_arm = {
                "armId": arm.get("armId", ""),
                "armName": arm.get("armName", ""),
                "alpha": arm.get("alpha", 1.0),
                "beta": arm.get("beta", 1.0),
                "sampled_value": arm.get("mean_estimate", 0.5)  # Use mean_estimate as sampled_value
            }
            formatted_arms.append(formatted_arm)
        
        # Create minimal UserState for stardust MAB decisions
        # Since stardust MAB doesn't need full user state, use minimal values
        state_snapshot = {
            "semantic_drift": 0.0,
            "activity_velocity": 0.0,
            "hours_since_last": 0.0,
            "crystal_count": 0,
            "active_crystals": 0,
            "formations_since_last": 0
        }
        
        decision_id = await create_decision_record(
            user_id=user_id,
            arm_pulled=f"stardust_{arm_id}",  # Add prefix
            triggered=False,  # No immediate trigger, promotion happens later
            state_snapshot=state_snapshot,
            arms_state=formatted_arms,
            job_id=None
        )
        
        return decision_id
    except Exception as e:
        logger.debug(f"⚠️ [STARDUST MAB] Could not record decision: {str(e)}")
        return None


def _get_arm_for_threshold(threshold: float) -> Optional[str]:
    """Find which arm corresponds to a given threshold."""
    for arm in STARDUST_PROMOTION_ARMS:
        if abs(arm["params"]["threshold"] - threshold) < 0.01:
            return arm["arm_id"]
    return None


# === MONITORING ===

async def get_stardust_mab_stats(user_id: str) -> Dict[str, Any]:
    """Get MAB statistics for monitoring and debugging."""
    try:
        arm_states = await _get_or_initialize_arms(user_id)
        
        stats = {
            "decision_type": DECISION_TYPE,
            "arms": []
        }
        
        for arm in STARDUST_PROMOTION_ARMS:
            arm_id = arm["arm_id"]
            state = arm_states.get(arm_id, {})
            
            alpha = state.get("alpha", 1.0)
            beta = state.get("beta", 1.0)
            pulls = state.get("pulls", 0)
            rewards = state.get("rewards", 0)
            
            stats["arms"].append({
                "arm_id": arm_id,
                "description": arm["description"],
                "threshold": arm["params"]["threshold"],
                "alpha": alpha,
                "beta": beta,
                "pulls": pulls,
                "mean_reward": rewards / pulls if pulls > 0 else 0,
                "expected_value": alpha / (alpha + beta),
            })
        
        return stats
        
    except Exception as e:
        logger.error(f"❌ [STARDUST MAB] Error getting stats: {str(e)}")
        return {"error": str(e)}

