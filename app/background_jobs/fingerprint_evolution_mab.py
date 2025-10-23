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


# ===== REWARD COMPUTATION =====

async def compute_fingerprint_engagement(
    user_id: str,
    fingerprint_id: str,
    project_id: str,
    wait_minutes: int = 2
) -> float:
    """
    Compute engagement score (0-1) for fingerprint evolution.
    
    Waits for user interaction period, then measures engagement signals.
    Uses pattern-based scoring - NO LLM calls.
    
    Engagement signals tracked:
    - Direct interaction: View/edit fingerprint (weight: 0.4)
    - Project activity: Notes, widgets, crystals added (weight: 0.3)
    - Continued use: No rollback, sustained activity (weight: 0.3)
    
    Args:
        user_id: User ID
        fingerprint_id: Fingerprint ID
        project_id: Project ID
        wait_minutes: Minutes to wait for user interaction (default: 2)
    
    Returns:
        float: 0-1 engagement score (higher = better)
    """
    from app.convex_toolkit.api.fingerprint_signals_convex import get_signals_by_project
    
    try:
        # Wait for user interaction period
        await asyncio.sleep(wait_minutes * 60)
        
        # Get current signals (tracked since evolution)
        signals = await get_signals_by_project(project_id)
        
        if not signals:
            logger.warning(
                f"[FingerprintMAB:Engagement] No signals found for project {project_id}, "
                f"using neutral score"
            )
            return 0.5
        
        # Extract signal counters (reset after evolution, so these are post-evolution)
        manual_edits = signals.get("signals", {}).get("manual_edit", 0)
        notes_added = signals.get("signals", {}).get("note_added", 0)
        notes_modified = signals.get("signals", {}).get("note_modified", 0)
        widgets_executed = signals.get("signals", {}).get("widget_executed", 0)
        crystals_added = signals.get("signals", {}).get("crystal_added", 0)
        
        # Direct interaction score (weight: 0.4)
        # Manual edits are highest value signal (user refined the fingerprint)
        direct_score = min(1.0, manual_edits * 0.5)  # 2+ edits = max score
        
        # Project activity score (weight: 0.3)
        # User continued working on the project
        activity_count = notes_added + notes_modified + widgets_executed + crystals_added
        activity_score = min(1.0, activity_count * 0.2)  # 5+ activities = max score
        
        # Validation score (weight: 0.3)
        # Evolution didn't break anything (no rollback signal)
        # If user is still active, evolution was good
        validation_score = 0.7 if activity_count > 0 or manual_edits > 0 else 0.3
        
        # Compute weighted final score
        engagement_score = (
            0.4 * direct_score +
            0.3 * activity_score +
            0.3 * validation_score
        )
        
        logger.info(
            f"[FingerprintMAB:Engagement] fingerprint: {fingerprint_id} | "
            f"manual_edits: {manual_edits} | "
            f"notes: {notes_added + notes_modified} | "
            f"widgets: {widgets_executed} | "
            f"crystals: {crystals_added} | "
            f"direct_score: {direct_score:.3f} | "
            f"activity_score: {activity_score:.3f} | "
            f"validation_score: {validation_score:.3f} | "
            f"final: {engagement_score:.3f}"
        )
        
        return max(0.0, min(1.0, engagement_score))
        
    except Exception as e:
        logger.error(
            f"[FingerprintMAB:Engagement] Error computing engagement: {str(e)}",
            exc_info=True
        )
        return 0.5  # Neutral on error


async def record_evolution_outcome(
    user_id: str,
    fingerprint_id: str,
    decision_id: str,
    project_id: Optional[str] = None
):
    """
    Compute reward and update MAB arm after fingerprint evolution.
    
    Process:
    1. Wait 2 minutes for user to interact with evolved fingerprint
    2. Compute engagement score based on user behavior
    3. Update MAB arm's Beta distribution with reward
    
    Engagement signals:
    - Direct interaction: Manual edits to fingerprint fields
    - Project activity: Notes, widgets, crystals added to project
    - Validation: Continued use without rollback
    
    Args:
        user_id: User ID
        fingerprint_id: Fingerprint ID
        decision_id: Convex decision record ID
        project_id: Project ID (optional, fetched if not provided)
    """
    from app.convex_toolkit.api.intelligence_bandit_convex import update_arm_performance
    from app.convex_toolkit.api.fingerprint_signals_convex import get_signals_by_fingerprint
    
    try:
        # Get project ID if not provided
        if not project_id:
            signals = await get_signals_by_fingerprint(fingerprint_id)
            if signals:
                project_id = signals.get("project_id")
            
            if not project_id:
                logger.warning(
                    f"[FingerprintMAB:Reward] No project_id for fingerprint {fingerprint_id}, "
                    f"using neutral reward"
                )
                engagement_score = 0.5
            else:
                # Compute engagement score
                engagement_score = await compute_fingerprint_engagement(
                    user_id=user_id,
                    fingerprint_id=fingerprint_id,
                    project_id=project_id,
                    wait_minutes=2
                )
        else:
            # Compute engagement score
            engagement_score = await compute_fingerprint_engagement(
                user_id=user_id,
                fingerprint_id=fingerprint_id,
                project_id=project_id,
                wait_minutes=2
            )
        
        logger.info(
            f"[FingerprintMAB:Reward] Final engagement score: {engagement_score:.3f} | "
            f"fingerprint: {fingerprint_id} | decision: {decision_id}"
        )
        
        # Update MAB arm with engagement score
        result = await update_arm_performance(
            user_id=user_id,
            decision_id=decision_id,
            value_score=engagement_score
        )
        
        if result.get("success"):
            logger.info(
                f"[FingerprintMAB:Reward] Successfully updated arm | "
                f"decision: {decision_id} | score: {engagement_score:.3f}"
            )
        else:
            logger.error(
                f"[FingerprintMAB:Reward] Failed to update arm: {result.get('message')}",
                exc_info=True
            )
        
    except Exception as e:
        logger.error(
            f"[FingerprintMAB:Reward] Error recording outcome: {str(e)}",
            exc_info=True
        )

