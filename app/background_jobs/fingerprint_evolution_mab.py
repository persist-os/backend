"""
Fingerprint Evolution MAB Controller - Multi-Armed Bandit for optimal fingerprint evolution timing.

SIMPLIFIED VERSION - Reuses existing MAB infrastructure completely.
Uses Thompson Sampling via intelligence_bandit_convex.py.
"""

import logging
import asyncio
from typing import Dict, Any, List, Optional, Tuple
import numpy as np

logger = logging.getLogger(__name__)


# ===== ARM DEFINITIONS =====

# Fingerprint Evolution Timing Arms (Simplified - 5 strategies)
FINGERPRINT_EVOLUTION_ARMS = [
    {
        "arm_id": "fp_evo_aggressive",
        "arm_name": "Aggressive Evolution",
        "description": "Evolve frequently - low threshold (signal > 0.3)",
        "params": {"threshold": 0.3, "cooldown_hours": 6}
    },
    {
        "arm_id": "fp_evo_moderate_high",
        "arm_name": "Moderate-High Evolution",
        "description": "Evolve regularly - moderate-low threshold (signal > 0.45)",
        "params": {"threshold": 0.45, "cooldown_hours": 12}
    },
    {
        "arm_id": "fp_evo_balanced",
        "arm_name": "Balanced Evolution",
        "description": "Evolve when needed - balanced threshold (signal > 0.60)",
        "params": {"threshold": 0.60, "cooldown_hours": 24}
    },
    {
        "arm_id": "fp_evo_moderate_low",
        "arm_name": "Moderate-Low Evolution",
        "description": "Evolve conservatively - moderate-high threshold (signal > 0.75)",
        "params": {"threshold": 0.75, "cooldown_hours": 48}
    },
    {
        "arm_id": "fp_evo_conservative",
        "arm_name": "Conservative Evolution",
        "description": "Evolve rarely - high threshold (signal > 0.85)",
        "params": {"threshold": 0.85, "cooldown_hours": 72}
    },
]


# ===== SELECTION FUNCTION =====

async def should_evolve_fingerprint(
    user_id: str,
    fingerprint_id: str,
    project_id: str
) -> Tuple[bool, Optional[str], Optional[Dict]]:
    """
    Use MAB to decide if fingerprint should evolve now.
    
    Reuses existing intelligence_bandit_convex.py infrastructure.
    
    Args:
        user_id: User ID
        fingerprint_id: Fingerprint ID
        project_id: Project ID
    
    Returns:
        (should_evolve, decision_id, arm_params)
        - should_evolve: Boolean decision
        - decision_id: Convex decision record ID (for reward tracking)
        - arm_params: Selected arm parameters
    """
    from app.convex_toolkit.api.intelligence_bandit_convex import (
        get_user_arms,
        initialize_user_arms,
        create_decision_record
    )
    from app.convex_toolkit.api.fingerprint_signals_convex import get_signals_by_fingerprint
    import time
    
    try:
        # 1. Get current evolution signal score
        signals = await get_signals_by_fingerprint(fingerprint_id)
        
        if not signals:
            logger.warning(f"[FingerprintMAB] No signals found for fingerprint {fingerprint_id}")
            return False, None, None
        
        signal_score = signals.get("evolution_signal_score", 0)
        last_evolution_at = signals.get("last_evolution_at", 0)
        
        # 2. Get user's MAB arms
        arms = await get_user_arms(user_id)
        
        # Filter to fingerprint evolution arms
        fp_arms = [a for a in arms if a.get("armId", "").startswith("fp_evo_")]
        
        if not fp_arms:
            # Initialize arms with uniform priors
            logger.info(f"[FingerprintMAB] Initializing arms for user {user_id}")
            await initialize_user_arms(user_id, FINGERPRINT_EVOLUTION_ARMS)
            arms = await get_user_arms(user_id)
            fp_arms = [a for a in arms if a.get("armId", "").startswith("fp_evo_")]
        
        if not fp_arms:
            logger.warning(f"[FingerprintMAB] Failed to initialize arms, using default threshold")
            return False, None, None
        
        # 3. Thompson Sampling selection
        sampled_arms = []
        for arm in fp_arms:
            alpha = arm.get("alpha", 1)
            beta = arm.get("beta", 1)
            sampled_value = np.random.beta(alpha, beta)
            sampled_arms.append({
                "arm_id": arm.get("armId"),
                "arm_name": arm.get("armName"),
                "alpha": alpha,
                "beta": beta,
                "sampled_value": sampled_value,
                "params": arm.get("params", {})
            })
        
        # Select best arm
        selected_arm = max(sampled_arms, key=lambda a: a["sampled_value"])
        arm_id = selected_arm["arm_id"]
        arm_params = selected_arm["params"]
        
        # 4. Check if signal exceeds threshold
        threshold = arm_params.get("threshold", 0.6)
        cooldown_hours = arm_params.get("cooldown_hours", 24)
        
        # Check cooldown
        time_since_evolution = (time.time() * 1000 - last_evolution_at) / (1000 * 3600)  # hours
        if time_since_evolution < cooldown_hours:
            logger.debug(
                f"[FingerprintMAB] Cooldown active | "
                f"fingerprint: {fingerprint_id} | "
                f"hours_since_evolution: {time_since_evolution:.1f} | "
                f"cooldown: {cooldown_hours}"
            )
            return False, None, None
        
        should_evolve = signal_score >= threshold
        
        logger.info(
            f"[FingerprintMAB] Decision | "
            f"fingerprint: {fingerprint_id} | "
            f"arm: {arm_id} | "
            f"signal_score: {signal_score:.3f} | "
            f"threshold: {threshold} | "
            f"should_evolve: {should_evolve}"
        )
        
        # 5. Create decision record (only if evolving)
        decision_id = None
        if should_evolve:
            decision_id = await create_decision_record(
                user_id=user_id,
                arm_pulled=arm_id,
                triggered=True,
                state_snapshot={
                    "decision_type": "fingerprint_evolution",
                    "fingerprint_id": fingerprint_id,
                    "project_id": project_id,
                    "signal_score": signal_score,
                    "threshold": threshold,
                    "time_since_evolution_hours": time_since_evolution
                },
                arms_state=[{
                    "armId": a["arm_id"],
                    "armName": a["arm_name"],
                    "alpha": a["alpha"],
                    "beta": a["beta"],
                    "sampled_value": a["sampled_value"],
                    "params": a["params"]
                } for a in sampled_arms]
            )
            
            if decision_id:
                logger.info(
                    f"[FingerprintMAB] Decision recorded | "
                    f"decision_id: {decision_id} | "
                    f"fingerprint: {fingerprint_id}"
                )
        
        return should_evolve, decision_id, arm_params
        
    except Exception as e:
        logger.error(f"[FingerprintMAB] Error deciding evolution: {str(e)}", exc_info=True)
        return False, None, None


# ===== REWARD FUNCTION (STUB - TO BE IMPLEMENTED) =====

async def record_evolution_outcome(
    user_id: str,
    fingerprint_id: str,
    decision_id: str
):
    """
    Compute reward and update MAB arm after fingerprint evolution.
    
    STUB - To be implemented in Phase 2.
    For now, just logs that evolution happened.
    
    Args:
        user_id: User ID
        fingerprint_id: Fingerprint ID
        decision_id: Convex decision record ID
    """
    logger.info(
        f"[FingerprintMAB:Reward] Evolution completed | "
        f"fingerprint: {fingerprint_id} | "
        f"decision: {decision_id} | "
        f"(Reward computation not yet implemented)"
    )
    
    # TODO: Implement in Phase 2:
    # 1. Wait 5 minutes for user to interact
    # 2. Compute engagement score (did user view/edit?)
    # 3. Compute accuracy score (do fields match reality?)
    # 4. Compute value score (did evolution improve system?)
    # 5. Update MAB arm with combined reward
    
    # For now, use neutral reward
    from app.convex_toolkit.api.intelligence_bandit_convex import update_arm_performance
    
    try:
        await asyncio.sleep(60)  # Wait 1 minute (instead of 5)
        
        # Use neutral reward for now (0.5 = neither good nor bad)
        result = await update_arm_performance(
            user_id=user_id,
            decision_id=decision_id,
            value_score=0.5
        )
        
        if result.get("success"):
            logger.info(
                f"[FingerprintMAB:Reward] Updated arm with neutral reward | "
                f"decision: {decision_id}"
            )
        
    except Exception as e:
        logger.error(
            f"[FingerprintMAB:Reward] Error recording outcome: {str(e)}",
            exc_info=True
        )

