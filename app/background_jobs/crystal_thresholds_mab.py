"""
Crystal Thresholds MAB Controller - Multi-Armed Bandit for optimal crystal thresholds.

Uses Thompson Sampling to learn which thresholds work best per user for:
- Crystal evolution similarity thresholds
- Formation min_shards requirements

Reuses existing MAB infrastructure from intelligence_bandit_convex.py.
"""

import logging
import asyncio
import time
from typing import Dict, Any, List, Optional, Tuple
import numpy as np

logger = logging.getLogger(__name__)


# ===== ARM DEFINITIONS =====

EVOLUTION_SIMILARITY_ARMS = [
    {
        "arm_id": "evo_sim_045",
        "arm_name": "Evolution Similarity 0.45",
        "description": "Lower threshold - more frequent evolution (0.45)",
        "params": {"threshold": 0.45}
    },
    {
        "arm_id": "evo_sim_050",
        "arm_name": "Evolution Similarity 0.50",
        "description": "Moderate-low threshold - frequent evolution (0.50)",
        "params": {"threshold": 0.50}
    },
    {
        "arm_id": "evo_sim_055",
        "arm_name": "Evolution Similarity 0.55",
        "description": "Balanced threshold - current default (0.55)",
        "params": {"threshold": 0.55}
    },
    {
        "arm_id": "evo_sim_060",
        "arm_name": "Evolution Similarity 0.60",
        "description": "Moderate-high threshold - selective evolution (0.60)",
        "params": {"threshold": 0.60}
    },
    {
        "arm_id": "evo_sim_065",
        "arm_name": "Evolution Similarity 0.65",
        "description": "High threshold - conservative evolution (0.65)",
        "params": {"threshold": 0.65}
    },
]


FORMATION_MIN_SHARDS_ARMS = [
    {
        "arm_id": "threshold_shards_08",
        "arm_name": "Formation Min Shards 8",
        "description": "Low threshold - frequent formation (8 shards)",
        "params": {"min_shards": 8}
    },
    {
        "arm_id": "threshold_shards_10",
        "arm_name": "Formation Min Shards 10",
        "description": "Moderate-low threshold - regular formation (10 shards)",
        "params": {"min_shards": 10}
    },
    {
        "arm_id": "threshold_shards_12",
        "arm_name": "Formation Min Shards 12",
        "description": "Balanced threshold - current default (12 shards)",
        "params": {"min_shards": 12}
    },
    {
        "arm_id": "threshold_shards_15",
        "arm_name": "Formation Min Shards 15",
        "description": "Moderate-high threshold - selective formation (15 shards)",
        "params": {"min_shards": 15}
    },
    {
        "arm_id": "threshold_shards_20",
        "arm_name": "Formation Min Shards 20",
        "description": "High threshold - conservative formation (20 shards)",
        "params": {"min_shards": 20}
    },
]


# ===== SELECTION FUNCTIONS =====

async def get_evolution_threshold(user_id: str) -> Tuple[float, Optional[str]]:
    """
    Use Thompson Sampling to select best evolution similarity threshold for this user.
    
    Args:
        user_id: User ID
    
    Returns:
        Tuple of (threshold_value, decision_id)
        - threshold_value: Selected similarity threshold (0.45-0.65)
        - decision_id: Convex decision record ID for reward tracking (None on error)
    """
    from app.convex_toolkit.api.intelligence_bandit_convex import (
        get_user_arms,
        initialize_user_arms,
        create_decision_record
    )
    
    try:
        # Get user's arms for evolution thresholds
        arms = await get_user_arms(user_id)
        
        # Filter to only evolution arms (arms with prefix "evo_sim_")
        evolution_arms = [arm for arm in arms if arm.get("armId", "").startswith("evo_sim_")]
        
        if not evolution_arms:
            # Initialize with uniform priors (alpha=1, beta=1)
            logger.info(f"[CrystalMAB] Initializing evolution arms for user {user_id}")
            await initialize_user_arms(user_id, EVOLUTION_SIMILARITY_ARMS)
            arms = await get_user_arms(user_id)
            evolution_arms = [arm for arm in arms if arm.get("armId", "").startswith("evo_sim_")]
        
        if not evolution_arms:
            # Fallback to default if initialization failed
            logger.warning(f"[CrystalMAB] Failed to initialize arms, using default threshold")
            return 0.55, None
        
        # Thompson Sampling: Sample from each arm's Beta distribution
        sampled_arms = []
        for arm in evolution_arms:
            alpha = arm.get("alpha", 1)
            beta = arm.get("beta", 1)
            sampled_value = np.random.beta(alpha, beta)
            sampled_arms.append({
                "arm_id": arm.get("armId"),
                "arm_name": arm.get("armName"),
                "alpha": alpha,
                "beta": beta,
                "sampled_value": sampled_value,
                "threshold": arm.get("params", {}).get("threshold", 0.55)
            })
        
        # Select arm with highest sampled value
        selected_arm = max(sampled_arms, key=lambda a: a["sampled_value"])
        arm_id = selected_arm["arm_id"]
        threshold = selected_arm["threshold"]
        
        logger.info(
            f"[CrystalMAB:Evolution] Selected arm: {arm_id} | "
            f"threshold: {threshold} | "
            f"user: {user_id} | "
            f"sampled_value: {selected_arm['sampled_value']:.3f}"
        )
        
        # Create decision record in Convex (for reward tracking)
        decision_id = await create_decision_record(
            user_id=user_id,
            arm_pulled=arm_id,
            triggered=True,  # Always trigger for evolution decisions
            state_snapshot={
                "decision_type": "evolution_threshold",
                "threshold": threshold
            },
            arms_state=[{
                "armId": a["arm_id"],
                "armName": a["arm_name"],
                "alpha": a["alpha"],
                "beta": a["beta"],
                "sampled_value": a["sampled_value"]
            } for a in sampled_arms]
        )
        
        if decision_id:
            logger.info(
                f"[CrystalMAB:Evolution] Decision recorded | "
                f"decision_id: {decision_id} | user: {user_id} | arm: {arm_id}"
            )
        
        return threshold, decision_id
        
    except Exception as e:
        logger.error(f"[CrystalMAB:Evolution] Error selecting threshold: {str(e)}", exc_info=True)
        # Fallback to balanced default
        return 0.55, None


async def get_formation_threshold(user_id: str) -> Tuple[int, Optional[str]]:
    """
    Use Thompson Sampling to select best formation min_shards threshold for this user.
    
    Args:
        user_id: User ID
    
    Returns:
        Tuple of (min_shards_value, decision_id)
        - min_shards_value: Selected minimum shards (8-20)
        - decision_id: Convex decision record ID for reward tracking (None on error)
    """
    from app.convex_toolkit.api.intelligence_bandit_convex import (
        get_user_arms,
        initialize_user_arms,
        create_decision_record
    )
    
    try:
        # Get user's arms for formation thresholds
        arms = await get_user_arms(user_id)
        
        # Filter to only formation arms (arms with prefix "threshold_shards_")
        formation_arms = [arm for arm in arms if arm.get("armId", "").startswith("threshold_shards_")]
        
        if not formation_arms:
            # Initialize with uniform priors (alpha=1, beta=1)
            logger.info(f"[CrystalMAB] Initializing formation arms for user {user_id}")
            await initialize_user_arms(user_id, FORMATION_MIN_SHARDS_ARMS)
            arms = await get_user_arms(user_id)
            formation_arms = [arm for arm in arms if arm.get("armId", "").startswith("threshold_shards_")]
        
        if not formation_arms:
            # Fallback to default if initialization failed
            logger.warning(f"[CrystalMAB] Failed to initialize arms, using default min_shards")
            return 12, None
        
        # Thompson Sampling: Sample from each arm's Beta distribution
        sampled_arms = []
        for arm in formation_arms:
            alpha = arm.get("alpha", 1)
            beta = arm.get("beta", 1)
            sampled_value = np.random.beta(alpha, beta)
            sampled_arms.append({
                "arm_id": arm.get("armId"),
                "arm_name": arm.get("armName"),
                "alpha": alpha,
                "beta": beta,
                "sampled_value": sampled_value,
                "min_shards": arm.get("params", {}).get("min_shards", 12)
            })
        
        # Select arm with highest sampled value
        selected_arm = max(sampled_arms, key=lambda a: a["sampled_value"])
        arm_id = selected_arm["arm_id"]
        min_shards = selected_arm["min_shards"]
        
        logger.info(
            f"[CrystalMAB:Formation] Selected arm: {arm_id} | "
            f"min_shards: {min_shards} | "
            f"user: {user_id} | "
            f"sampled_value: {selected_arm['sampled_value']:.3f}"
        )
        
        # Create decision record in Convex (for reward tracking)
        decision_id = await create_decision_record(
            user_id=user_id,
            arm_pulled=arm_id,
            triggered=True,  # Always trigger for formation decisions
            state_snapshot={
                "decision_type": "formation_threshold",
                "min_shards": min_shards
            },
            arms_state=[{
                "armId": a["arm_id"],
                "armName": a["arm_name"],
                "alpha": a["alpha"],
                "beta": a["beta"],
                "sampled_value": a["sampled_value"]
            } for a in sampled_arms]
        )
        
        if decision_id:
            logger.info(
                f"[CrystalMAB:Formation] Decision recorded | "
                f"decision_id: {decision_id} | user: {user_id} | arm: {arm_id}"
            )
        
        return min_shards, decision_id
        
    except Exception as e:
        logger.error(f"[CrystalMAB:Formation] Error selecting min_shards: {str(e)}", exc_info=True)
        # Fallback to balanced default
        return 12, None


# ===== REWARD FUNCTIONS =====

async def record_evolution_outcome(
    user_id: str,
    decision_id: str,
    crystal_id: str
):
    """
    Compute reward and update MAB arm after crystal evolution.
    
    This is called as a background job 5 minutes after evolution to allow
    the intelligence system to compute health scores.
    
    Reward calculation:
    - 70% from crystal health score (overall quality)
    - 30% from usage metrics (retrieval count, normalized)
    
    Args:
        user_id: User ID
        decision_id: Convex decision record ID
        crystal_id: ID of the evolved crystal
    """
    from app.convex_toolkit.api.intelligence_bandit_convex import update_arm_performance
    from app.convex_toolkit.api.intelligence_convex import get_crystal_intelligence
    
    try:
        # Wait 5 min for health score calculation (background job)
        logger.info(
            f"[CrystalMAB:Reward] Waiting 5min for intelligence analysis | "
            f"user: {user_id} | crystal: {crystal_id}"
        )
        await asyncio.sleep(300)
        
        # Get crystal intelligence data
        intelligence = await get_crystal_intelligence(user_id, crystal_id)
        
        if intelligence and intelligence.get("success"):
            intel_data = intelligence.get("data", {})
            health = intel_data.get("health", {}).get("overall_score", 0.5)
            usage = intel_data.get("usage", {}).get("total_retrievals", 0)
            
            # Reward: 70% health, 30% usage (normalized to 0-1)
            # Usage is capped at 10 retrievals for normalization
            usage_normalized = min(usage / 10.0, 1.0)
            reward = 0.7 * health + 0.3 * usage_normalized
            
            logger.info(
                f"[CrystalMAB:Reward] Evolution reward computed | "
                f"user: {user_id} | crystal: {crystal_id} | "
                f"health: {health:.3f} | usage: {usage} | final_reward: {reward:.3f}"
            )
        else:
            # No intelligence data - use neutral reward
            reward = 0.5
            logger.warning(
                f"[CrystalMAB:Reward] No intelligence data, using neutral reward | "
                f"user: {user_id} | crystal: {crystal_id}"
            )
        
        # Update arm's Beta distribution in Convex
        result = await update_arm_performance(
            user_id=user_id,
            decision_id=decision_id,
            value_score=reward
        )
        
        if result.get("success"):
            logger.info(
                f"[CrystalMAB:Reward] Updated arm performance | "
                f"user: {user_id} | decision: {decision_id} | reward: {reward:.3f}"
            )
        else:
            logger.error(
                f"[CrystalMAB:Reward] Failed to update arm performance | "
                f"user: {user_id} | error: {result.get('message')}"
            )
        
    except Exception as e:
        logger.error(
            f"[CrystalMAB:Reward] Error recording evolution outcome: {str(e)}",
            exc_info=True
        )


async def record_formation_outcome(
    user_id: str,
    decision_id: str,
    formation_run_id: str
):
    """
    Compute reward and update MAB arm after crystal formation.
    
    This is called as a background job 5 minutes after formation to allow
    the intelligence system to compute health scores for new crystals.
    
    Reward calculation:
    - 50% from average crystal health (quality of formed crystals)
    - 30% from formation success rate (% of crystals created vs attempted)
    - 20% from crystal count (normalized, more crystals = better)
    
    Args:
        user_id: User ID
        decision_id: Convex decision record ID
        formation_run_id: ID of the formation run
    """
    from app.convex_toolkit.api.intelligence_bandit_convex import update_arm_performance
    from app.convex_toolkit.api.formation_convex import get_formation_status
    from app.convex_toolkit.api.intelligence_convex import get_crystal_intelligence
    from app.convex_toolkit.api.crystal_convex import get_user_crystals
    
    try:
        # Wait 5 min for intelligence analysis on new crystals
        logger.info(
            f"[CrystalMAB:Reward] Waiting 5min for formation intelligence | "
            f"user: {user_id} | formation: {formation_run_id}"
        )
        await asyncio.sleep(300)
        
        # Get formation run details
        formation_status = await get_formation_status(user_id, formation_run_id)
        
        if not formation_status or not formation_status.get("success"):
            # Formation failed - penalize heavily
            reward = 0.1
            logger.warning(
                f"[CrystalMAB:Reward] Formation failed, using penalty reward | "
                f"user: {user_id} | formation: {formation_run_id}"
            )
        else:
            formation_data = formation_status.get("data", {})
            crystals_created = formation_data.get("crystals_created", 0)
            crystals_failed = formation_data.get("crystals_failed", 0)
            
            # Calculate formation success rate
            total_attempted = crystals_created + crystals_failed
            success_rate = crystals_created / total_attempted if total_attempted > 0 else 0.5
            
            # Get average health of created crystals
            avg_health = 0.5  # Default neutral
            if crystals_created > 0:
                # Get user's crystals (recently created ones)
                from app.convex_toolkit.convex_response_handler import unwrap_convex_list
                crystals_response = await get_user_crystals(user_id)
                crystals = unwrap_convex_list(crystals_response, context="user_crystals")
                
                # Filter to crystals created in this formation run
                # (Approximate: crystals created in the last 10 minutes)
                import time
                recent_threshold = int((time.time() - 600) * 1000)  # 10 minutes ago in ms
                recent_crystals = [
                    c for c in crystals 
                    if c.get("createdAt", 0) > recent_threshold
                ]
                
                # Get health scores for recent crystals
                health_scores = []
                for crystal in recent_crystals[:5]:  # Sample max 5 crystals for performance
                    crystal_id = crystal.get("_id")
                    if crystal_id:
                        intel = await get_crystal_intelligence(user_id, crystal_id)
                        if intel and intel.get("success"):
                            intel_data = intel.get("data", {})
                            health = intel_data.get("health", {}).get("overall_score", 0.5)
                            health_scores.append(health)
                
                if health_scores:
                    avg_health = sum(health_scores) / len(health_scores)
            
            # Normalize crystal count (more crystals = better, cap at 5)
            crystal_count_normalized = min(crystals_created / 5.0, 1.0)
            
            # Combined reward: 50% health, 30% success rate, 20% count
            reward = (
                0.5 * avg_health +
                0.3 * success_rate +
                0.2 * crystal_count_normalized
            )
            
            logger.info(
                f"[CrystalMAB:Reward] Formation reward computed | "
                f"user: {user_id} | formation: {formation_run_id} | "
                f"avg_health: {avg_health:.3f} | success_rate: {success_rate:.3f} | "
                f"crystals: {crystals_created} | final_reward: {reward:.3f}"
            )
        
        # Update arm's Beta distribution in Convex
        result = await update_arm_performance(
            user_id=user_id,
            decision_id=decision_id,
            value_score=reward
        )
        
        if result.get("success"):
            logger.info(
                f"[CrystalMAB:Reward] Updated arm performance | "
                f"user: {user_id} | decision: {decision_id} | reward: {reward:.3f}"
            )
        else:
            logger.error(
                f"[CrystalMAB:Reward] Failed to update arm performance | "
                f"user: {user_id} | error: {result.get('message')}"
            )
        
    except Exception as e:
        logger.error(
            f"[CrystalMAB:Reward] Error recording formation outcome: {str(e)}",
            exc_info=True
        )
