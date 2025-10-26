"""
Intelligence Bandit Controller - Multi-Armed Bandit for adaptive intelligence triggers.

Uses Thompson Sampling (Bayesian approach) to learn optimal trigger timing per user.
Each arm represents a different strategy for when to run intelligence analysis.

Thompson Sampling Process:
1. Sample from each arm's Beta distribution
2. Select arm with highest sample
3. Check if that arm's strategy says to trigger
4. Record decision
5. Update arm with reward after analysis completes

Best Practices:
- Beta distribution for binary outcomes (good/bad analysis)
- Optimistic initialization encourages exploration
- Per-user learning (arms stored per user)
- Graceful fallback if Convex unavailable
"""

import logging
import asyncio
from typing import Dict, Any, List, Optional
import numpy as np
import time

from app.background_jobs.types.bandit_types import (
    TriggerArmConfig,
    UserState,
    BanditArmState,
    BanditDecision
)
from app.background_jobs.semantic_drift_calculator import compute_semantic_drift
from app.convex_toolkit.api import intelligence_bandit_convex
from app.convex_toolkit.api.intelligence_convex import get_user_intelligence_config

logger = logging.getLogger(__name__)


# ===== TRIGGER ARM DEFINITIONS =====
# These are the strategies the MAB learns from

# Default MAB thresholds - can be overridden via environment variables
DEFAULT_MAB_THRESHOLDS = {
    "drift_aggressive": 0.3,
    "drift_moderate": 0.5,
    "drift_conservative": 0.7,
    "formation_immediate": 3,
    "time_fallback_hours": 48,
    "hybrid_drift_threshold": 0.4,
    "hybrid_formation_threshold": 2,
}

# Cached thresholds (singleton pattern)
_cached_thresholds: Optional[Dict[str, float]] = None

def _load_thresholds_from_env() -> Dict[str, float]:
    """
    Load MAB thresholds from environment variables with fallback to defaults.
    
    Environment variable pattern: MAB_INTELLIGENCE_{THRESHOLD_NAME}
    Example: MAB_INTELLIGENCE_DRIFT_AGGRESSIVE=0.35
    
    Returns:
        Dict mapping threshold names to values
    """
    import os
    
    def get_float(key: str, default: float) -> float:
        """Get float from environment or return default."""
        env_var = f"MAB_INTELLIGENCE_{key.upper()}"
        value = os.getenv(env_var)
        if value is None:
            return default
        try:
            return float(value)
        except ValueError:
            logger.warning(f"[MAB] Invalid float for {env_var}: {value}, using default: {default}")
            return default
    
    def get_int(key: str, default: int) -> int:
        """Get int from environment or return default."""
        env_var = f"MAB_INTELLIGENCE_{key.upper()}"
        value = os.getenv(env_var)
        if value is None:
            return default
        try:
            return int(value)
        except ValueError:
            logger.warning(f"[MAB] Invalid int for {env_var}: {value}, using default: {default}")
            return default
    
    loaded = {
        "drift_aggressive": get_float("drift_aggressive", DEFAULT_MAB_THRESHOLDS["drift_aggressive"]),
        "drift_moderate": get_float("drift_moderate", DEFAULT_MAB_THRESHOLDS["drift_moderate"]),
        "drift_conservative": get_float("drift_conservative", DEFAULT_MAB_THRESHOLDS["drift_conservative"]),
        "formation_immediate": get_int("formation_immediate", DEFAULT_MAB_THRESHOLDS["formation_immediate"]),
        "time_fallback_hours": get_float("time_fallback_hours", DEFAULT_MAB_THRESHOLDS["time_fallback_hours"]),
        "hybrid_drift_threshold": get_float("hybrid_drift_threshold", DEFAULT_MAB_THRESHOLDS["hybrid_drift_threshold"]),
        "hybrid_formation_threshold": get_int("hybrid_formation_threshold", DEFAULT_MAB_THRESHOLDS["hybrid_formation_threshold"]),
    }
    
    logger.info(f"[MAB] Loaded thresholds from environment: {loaded}")
    return loaded

def get_mab_thresholds() -> Dict[str, float]:
    """
    Get MAB thresholds from environment variables (cached singleton).
    
    Loads from environment on first call, then caches for performance.
    Environment variable pattern: MAB_INTELLIGENCE_{THRESHOLD_NAME}
    
    Returns:
        Dict mapping threshold names to values
    """
    global _cached_thresholds
    if _cached_thresholds is None:
        _cached_thresholds = _load_thresholds_from_env()
    return _cached_thresholds.copy()

def create_trigger_arms(thresholds: Dict[str, float]) -> List[TriggerArmConfig]:
    """
    Create trigger arm configurations with given thresholds.

    Args:
        thresholds: Dict of threshold values

    Returns:
        List of TriggerArmConfig objects
    """
    return [
        TriggerArmConfig(
            arm_id="drift_aggressive",
            arm_name=f"High Semantic Drift (>{thresholds['drift_aggressive']})",
            check_function=lambda state, thresh=thresholds["drift_aggressive"]: state["semantic_drift"] > thresh,
            description="Triggers on significant semantic changes"
        ),
        TriggerArmConfig(
            arm_id="drift_moderate",
            arm_name=f"Moderate Semantic Drift (>{thresholds['drift_moderate']})",
            check_function=lambda state, thresh=thresholds["drift_moderate"]: state["semantic_drift"] > thresh,
            description="Triggers on substantial semantic changes"
        ),
        TriggerArmConfig(
            arm_id="drift_conservative",
            arm_name=f"High Semantic Drift (>{thresholds['drift_conservative']})",
            check_function=lambda state, thresh=thresholds["drift_conservative"]: state["semantic_drift"] > thresh,
            description="Triggers only on major semantic shifts"
        ),
        TriggerArmConfig(
            arm_id="formation_immediate",
            arm_name=f"Immediate on Formation (>={thresholds['formation_immediate']})",
            check_function=lambda state, thresh=thresholds["formation_immediate"]: state["formations_since_last"] >= thresh,
            description="Triggers after multiple crystal formations"
        ),
        TriggerArmConfig(
            arm_id="time_fallback",
            arm_name=f"Time-Based Fallback ({thresholds['time_fallback_hours']}h)",
            check_function=lambda state, thresh=thresholds["time_fallback_hours"]: state["hours_since_last"] > thresh,
            description="Ensures periodic analysis"
        ),
        TriggerArmConfig(
            arm_id="hybrid_drift_formation",
            arm_name=f"Hybrid: Drift + Formation (>{thresholds['hybrid_drift_threshold']}, >={thresholds['hybrid_formation_threshold']})",
            check_function=lambda state, d_thresh=thresholds["hybrid_drift_threshold"], f_thresh=thresholds["hybrid_formation_threshold"]: (
                state["semantic_drift"] > d_thresh and
                state["formations_since_last"] >= f_thresh
            ),
            description="Combines drift and formation signals"
        ),
    ]

# Global trigger arms - initialized on first use with environment thresholds
TRIGGER_ARMS = create_trigger_arms(get_mab_thresholds())


async def decide_intelligence_trigger(
    user_id: str,
    event_type: str,
    lock_timeout_seconds: int = 30
) -> BanditDecision:
    """
    MAB decision: Should we trigger intelligence analysis?
    
    Uses Thompson Sampling to select best trigger strategy for this user.
    
    Process:
    1. Compute current user state
    2. Get user's arms (or initialize)
    3. Sample from each arm's Beta distribution (Thompson Sampling)
    4. Select arm with highest sampled value
    5. Check if that arm's strategy says to trigger
    6. Record decision in Convex
    7. Enqueue analysis job if triggered
    
    Args:
        user_id: User ID
        event_type: Event that prompted this check (e.g., "crystal_formation")
    
    Returns:
        BanditDecision with trigger decision and metadata
    """
    logger.info(f"[MAB] Deciding intelligence trigger for user {user_id}, event: {event_type}")
    
    # Acquire distributed lock for MAB decision to prevent concurrent decisions
    # This ensures only one MAB decision happens at a time per user
    from app.agents.shared_services.distributed_lock_manager import get_distributed_lock_manager
    lock_manager = get_distributed_lock_manager()
    mab_lock_key = f"mab_decision:{user_id}"
    
    try:
        async with lock_manager.lock(mab_lock_key, timeout_seconds=60):
            # MAB decision logic wrapped in lock
            return await _execute_mab_decision(user_id, event_type)
            
    except asyncio.TimeoutError:
        # Lock acquisition timed out - another decision is in progress
        logger.warning(
            f"[MAB] Decision already in progress for user {user_id}, skipping "
            f"(prevents duplicate intelligence triggers)"
        )
        return BanditDecision(
            should_trigger=False,
            selected_arm="skipped_concurrent",
            confidence=0.0,
            all_arms_state=[],
            state_snapshot=UserState(
                semantic_drift=0, activity_velocity=0, hours_since_last=0,
                crystal_count=0, active_crystals=0, formations_since_last=0
            )
        )
    except Exception as e:
        logger.error(f"[MAB] Error in decision process (outer): {e}", exc_info=True)
        return await _fallback_decision(user_id)


async def _execute_mab_decision(user_id: str, event_type: str) -> BanditDecision:
    """
    Execute MAB decision logic (runs inside distributed lock).
    
    Extracted to keep lock scope clear and allow testing.
    """
    try:
        # 1. Compute user state
        state = await compute_user_state(user_id)
        state_dict = state.__dict__ if hasattr(state, '__dict__') else state
        
        # 2. Get user's arms (or initialize)
        # Use loaded thresholds for arm initialization
        arms = await intelligence_bandit_convex.get_user_arms(user_id)

        if not arms:
            logger.info(f"[MAB] Initializing arms for user {user_id}")
            await intelligence_bandit_convex.initialize_user_arms(
                user_id,
                [{"arm_id": a.arm_id, "arm_name": a.arm_name, "description": a.description}
                 for a in TRIGGER_ARMS]
            )
            arms = await intelligence_bandit_convex.get_user_arms(user_id)
        
        if not arms:
            logger.error(f"[MAB] Failed to initialize arms for user {user_id}", exc_info=True)
            # Fallback: use simple heuristic
            should_trigger = state_dict["semantic_drift"] > 0.5
            return BanditDecision(
                should_trigger=should_trigger,
                selected_arm="fallback_heuristic",
                confidence=0.5,
                all_arms_state=[],
                state_snapshot=state
            )
        
        # 3. Thompson Sampling: Sample from each arm's Beta distribution
        sampled_arms = []
        for arm in arms:
            sampled_value = sample_beta(arm["alpha"], arm["beta"])
            sampled_arms.append(
                BanditArmState(
                    arm_id=arm["armId"],
                    arm_name=arm["armName"],
                    alpha=arm["alpha"],
                    beta=arm["beta"],
                    total_pulls=arm["total_pulls"],
                    avg_reward=arm["avg_reward"],
                    mean_estimate=arm["mean_estimate"],
                    sampled_value=sampled_value
                )
            )
        
        # 4. Select arm with highest sampled value
        selected_arm = max(sampled_arms, key=lambda a: a.sampled_value)

        # 5. Check if this arm's strategy says to trigger
        arm_config = next(
            (a for a in TRIGGER_ARMS if a.arm_id == selected_arm.arm_id),
            None
        )

        if not arm_config:
            logger.error(f"[MAB] Arm config not found: {selected_arm.arm_id}", exc_info=True)
            should_trigger = False
        else:
            should_trigger = arm_config.check_function(state_dict)
        
        logger.info(
            f"[MAB] Selected arm: {selected_arm.arm_name}, "
            f"Sampled: {selected_arm.sampled_value:.3f}, "
            f"Mean: {selected_arm.mean_estimate:.3f}, "
            f"Trigger: {should_trigger}"
        )
        
        # 6. Record decision in Convex
        decision_id = await intelligence_bandit_convex.create_decision_record(
            user_id=user_id,
            arm_pulled=selected_arm.arm_id,
            triggered=should_trigger,
            state_snapshot=state_dict,
            arms_state=[{
                "armId": a.arm_id,
                "armName": a.arm_name,
                "alpha": a.alpha,
                "beta": a.beta,
                "sampled_value": a.sampled_value
            } for a in sampled_arms]
        )
        
        # 7. If triggered, check cooldown and enqueue intelligence analysis job
        job_id = None
        if should_trigger and decision_id:
            # COOLDOWN CHECK: Don't trigger if analysis ran recently
            # This prevents rapid-fire intelligence analyses from race conditions
            from app.convex_toolkit.api.intelligence_convex import update_intelligence_config
            
            config_response = await get_user_intelligence_config(user_id)
            config = config_response.get("data") or {} if config_response.get("success") else {}
            
            last_triggered = config.get("last_analysis_triggered_at", 0)
            cooldown_minutes = 10
            time_since_last_ms = time.time() * 1000 - last_triggered
            time_since_last_min = time_since_last_ms / (1000 * 60)
            
            if time_since_last_min < cooldown_minutes:
                # Cooldown active - skip trigger
                logger.info(
                    f"[MAB] Cooldown active for user {user_id} - "
                    f"last analysis triggered {time_since_last_min:.1f}m ago "
                    f"(threshold: {cooldown_minutes}m), skipping trigger"
                )
                should_trigger = False  # Update decision to reflect cooldown skip
            else:
                # Cooldown passed - update timestamp BEFORE enqueueing
                # This prevents race conditions where multiple MAB decisions
                # check cooldown simultaneously and all pass
                current_time_ms = int(time.time() * 1000)
                await update_intelligence_config(
                    user_id,
                    {"last_analysis_triggered_at": current_time_ms}
                )
                
                # Now enqueue the job
                from app.background_jobs.job_triggers import trigger_intelligence_analysis
                
                job_id = await trigger_intelligence_analysis(
                    user_id=user_id,
                    analysis_depth="standard",
                    decision_id=decision_id
                )
                
                if job_id:
                    logger.info(
                        f"[MAB] Triggered intelligence analysis job {job_id} "
                        f"(last trigger was {time_since_last_min:.1f}m ago)"
                    )
                else:
                    logger.warning(f"[MAB] Failed to enqueue intelligence job")
                    # Rollback timestamp if enqueue failed
                    await update_intelligence_config(
                        user_id,
                        {"last_analysis_triggered_at": last_triggered}
                    )
        
        decision = BanditDecision(
            should_trigger=should_trigger,
            selected_arm=selected_arm.arm_name,
            confidence=selected_arm.mean_estimate,
            all_arms_state=sampled_arms,
            state_snapshot=state
        )
        
        return decision
        
    except Exception as e:
        logger.error(f"[MAB] Error in decision process: {e}", exc_info=True)
        
        # Fallback: simple heuristic
        try:
            drift = await compute_semantic_drift(user_id)
            should_trigger = drift > 0.5
            
            return BanditDecision(
                should_trigger=should_trigger,
                selected_arm="error_fallback",
                confidence=0.5,
                all_arms_state=[],
                state_snapshot=UserState(
                    semantic_drift=drift,
                    activity_velocity=0,
                    hours_since_last=0,
                    crystal_count=0,
                    active_crystals=0,
                    formations_since_last=0
                )
            )
        except Exception as fallback_error:
            logger.error(f"[MAB] Fallback also failed: {fallback_error}", exc_info=True)
            return BanditDecision(
                should_trigger=False,
                selected_arm="error",
                confidence=0,
                all_arms_state=[],
                state_snapshot=UserState(
                    semantic_drift=0,
                    activity_velocity=0,
                    hours_since_last=0,
                    crystal_count=0,
                    active_crystals=0,
                    formations_since_last=0
                )
            )


async def _fallback_decision(user_id: str) -> BanditDecision:
    """
    Fallback decision when MAB system fails.
    
    Uses simple heuristic: trigger if semantic drift > 0.5
    """
    try:
        drift = await compute_semantic_drift(user_id)
        should_trigger = drift > 0.5
        
        return BanditDecision(
            should_trigger=should_trigger,
            selected_arm="error_fallback",
            confidence=0.5,
            all_arms_state=[],
            state_snapshot=UserState(
                semantic_drift=drift,
                activity_velocity=0,
                hours_since_last=0,
                crystal_count=0,
                active_crystals=0,
                formations_since_last=0
            )
        )
    except Exception as fallback_error:
        logger.error(f"[MAB] Fallback also failed: {fallback_error}", exc_info=True)
        return BanditDecision(
            should_trigger=False,
            selected_arm="error",
            confidence=0,
            all_arms_state=[],
            state_snapshot=UserState(
                semantic_drift=0,
                activity_velocity=0,
                hours_since_last=0,
                crystal_count=0,
                active_crystals=0,
                formations_since_last=0
            )
        )


async def compute_user_state(user_id: str) -> UserState:
    """
    Compute current user state for MAB decision.
    
    Gathers all relevant features:
    - Semantic drift (knowledge graph changes)
    - Activity velocity (usage rate)
    - Time since last analysis
    - Crystal statistics
    
    Args:
        user_id: User ID
    
    Returns:
        UserState with all features
    """
    from app.convex_toolkit.api.crystal_convex import get_crystals
    
    # Get intelligence config (contains last analysis time)
    config_response = await get_user_intelligence_config(user_id)
    config = config_response.get("data") or {} if config_response.get("success") else {}
    
    last_analysis = config.get("last_analysis", 0)
    hours_since_last = (time.time() * 1000 - last_analysis) / (1000 * 60 * 60) if last_analysis else 999
    
    # Get activity counters
    activity_counters = config.get("activity_counters", {})
    since_last = activity_counters.get("since_last_analysis", {})
    formations_since_last = since_last.get("crystal_formations", 0)
    chat_messages = since_last.get("chat_messages", 0)
    
    # Activity velocity (messages per hour)
    activity_velocity = chat_messages / max(1, hours_since_last) if hours_since_last > 0 else 0
    
    # Compute semantic drift
    semantic_drift = await compute_semantic_drift(user_id)
    
    # Get crystal statistics
    crystals_response = await get_crystals(user_id, limit=1000)
    crystals = crystals_response.get("data") or [] if crystals_response.get("success") else []
    
    crystal_count = len(crystals)
    active_crystals = sum(1 for c in crystals if c.get("status") == "active")
    
    state = UserState(
        semantic_drift=semantic_drift,
        activity_velocity=activity_velocity,
        hours_since_last=hours_since_last,
        crystal_count=crystal_count,
        active_crystals=active_crystals,
        formations_since_last=formations_since_last
    )
    
    logger.debug(
        f"[MAB] State for user {user_id}: drift={semantic_drift:.3f}, "
        f"velocity={activity_velocity:.2f}/hr, hours={hours_since_last:.1f}, "
        f"crystals={crystal_count}, formations={formations_since_last}"
    )
    
    return state


def sample_beta(alpha: float, beta: float) -> float:
    """
    Sample from Beta(alpha, beta) distribution.
    
    Thompson Sampling uses this to explore/exploit.
    Higher alpha = more success history
    Higher beta = more failure history
    
    Args:
        alpha: Success parameter
        beta: Failure parameter
    
    Returns:
        Sample value 0-1
    """
    try:
        return float(np.random.beta(alpha, beta))
    except Exception as e:
        logger.warning(f"[MAB] Error sampling beta({alpha}, {beta}): {e}")
        # Fallback to mean
        return alpha / (alpha + beta)


async def update_arm_reward(
    user_id: str,
    decision_id: str,
    analysis_result: Dict[str, Any]
):
    """
    Update MAB arm with reward after intelligence analysis completes.
    
    Computes value score from analysis outcome and updates Beta distribution.
    
    Value Score Formula:
    - Relationships found: 0.3 weight
    - Contradictions found: 0.5 weight (high value!)
    - Health updates: 0.2 weight
    
    Args:
        user_id: User ID
        decision_id: Decision record ID
        analysis_result: Analysis results from intelligence executor
    """
    try:
        # Compute value score (0-1)
        value_score = compute_value_score(analysis_result)
        
        logger.info(
            f"[MAB] Updating arm reward for user {user_id}: "
            f"value_score={value_score:.3f}, "
            f"rels={analysis_result.get('relationships_found', 0)}, "
            f"contras={analysis_result.get('contradictions_found', 0)}"
        )
        
        # Update arm's Beta distribution in Convex
        # The Convex mutation will look up the decision record and get the arm ID
        result = await intelligence_bandit_convex.update_arm_performance(
            user_id=user_id,
            decision_id=decision_id,
            value_score=value_score
        )
        
        if result.get("success"):
            logger.info(f"[MAB] Successfully updated arm performance for user {user_id}")
        else:
            logger.error(f"[MAB] Failed to update arm: {result.get('message') or result.get('error')}", exc_info=True)
            
    except Exception as e:
        logger.error(f"[MAB] Error updating arm reward: {e}", exc_info=True)


def compute_value_score(analysis_result: Dict[str, Any]) -> float:
    """
    Compute value score (0-1) from analysis outcome.
    
    Higher score = more valuable analysis
    Lower score = wasted analysis
    
    Factors:
    - Relationships found (moderate value)
    - Contradictions found (high value!)
    - Health updates (low value)
    - Crystals analyzed (for normalization)
    
    Args:
        analysis_result: Analysis results dict
    
    Returns:
        float: 0 = no value, 1 = high value
    """
    relationships = analysis_result.get("relationships_found", 0)
    contradictions = analysis_result.get("contradictions_found", 0)
    health_updates = analysis_result.get("health_scores_updated", 0)
    crystals_analyzed = max(1, analysis_result.get("crystals_analyzed", 1))
    
    # Normalize by crystals analyzed
    rel_per_crystal = relationships / crystals_analyzed
    contra_per_crystal = contradictions / crystals_analyzed
    health_per_crystal = health_updates / crystals_analyzed
    
    # Weighted score
    # Contradictions are most valuable (discovering conflicts)
    # Relationships are moderately valuable (discovering connections)
    # Health updates are less valuable (routine maintenance)
    score = (
        0.3 * min(1.0, rel_per_crystal * 2) +      # Relationships
        0.5 * min(1.0, contra_per_crystal * 5) +   # Contradictions (high value!)
        0.2 * min(1.0, health_per_crystal * 1)     # Health updates
    )
    
    logger.debug(
        f"[MAB] Value score breakdown: "
        f"rels={rel_per_crystal:.2f}, contras={contra_per_crystal:.2f}, "
        f"health={health_per_crystal:.2f}, total={score:.3f}"
    )
    
    return min(1.0, max(0.0, score))

