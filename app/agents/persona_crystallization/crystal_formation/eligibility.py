"""
Crystal Formation Eligibility Checker

Determines if a user is eligible for crystal formation based on:
- Shard count thresholds
"""

import logging
from typing import Dict, Any, Optional
from dataclasses import dataclass

from app.background_jobs.crystal_thresholds_mab import get_formation_threshold
from app.convex_toolkit.models.base import ConvexResponse
from app.convex_toolkit.api.shard_convex import get_shards

logger = logging.getLogger(__name__)


@dataclass
class EligibilityResponse:
    success: bool
    data: Optional[Dict[str, Any]] = None
    error: Optional[str] = None


async def check_formation_eligibility(
    user_id: str,
    min_shards: int = 10,  # Fallback if MAB fails
    min_days_since_last_run: float = 0.25  # Added parameter for consistency with orchestrator
) -> EligibilityResponse:
    """
    Check if user is eligible for crystal formation using MAB-driven thresholds.
    
    Args:
        user_id: User ID to check
        min_shards: Fallback minimum shards if MAB fails (default: 10)
        min_days_since_last_run: Minimum days since last formation run (default: 0.25 = 6 hours)
        
    Returns:
        EligibilityResponse with eligibility data
    """
    try:
        logger.info(f"[ELIGIBILITY] Checking formation eligibility for user {user_id}")
        
        # Try to get cached eligibility first
        from app.agents.persona_crystallization.crystal_formation.redis_cache import (
            get_cached_eligibility, cache_eligibility, get_cached_shard_count, cache_shard_count,
            get_cached_mab_threshold, cache_mab_threshold
        )
        
        cached_eligibility = await get_cached_eligibility(user_id)
        if cached_eligibility is not None:
            logger.info(f"[ELIGIBILITY] Using cached eligibility for user {user_id}")
            return EligibilityResponse(success=True, data=cached_eligibility)
        
        # Cache miss - compute eligibility
        logger.info(f"[ELIGIBILITY] Cache miss - computing eligibility for user {user_id}")
        
        # Try to get cached shard count first
        cached_count = await get_cached_shard_count(user_id)
        if cached_count is not None:
            shard_count = cached_count
            logger.info(f"[ELIGIBILITY] Using cached shard count: {shard_count}")
        else:
            # Cache miss - get fresh count from Convex
            logger.info(f"📡 [ELIGIBILITY] Calling get_shards API for user {user_id}...")
            shards_response = await get_shards(user_id, limit=1000)
            
            if shards_response.success:
                shards = shards_response.data if shards_response.data else []
                shard_count = len(shards)
                logger.info(f"[ELIGIBILITY] Fetched fresh shard count: {shard_count}")
                
                # Cache the fresh count
                await cache_shard_count(user_id, shard_count)
            else:
                error_msg = shards_response.error or "Unknown error"
                logger.error(f"❌ [ELIGIBILITY] API call failed: {error_msg}")
                return EligibilityResponse(
                    success=False,
                    error=f"Failed to retrieve user shards: {error_msg}"
                )
        
        # Try to get cached MAB threshold
        cached_threshold = await get_cached_mab_threshold(user_id)
        if cached_threshold is not None:
            effective_min_shards, decision_id = cached_threshold
            logger.info(f"[ELIGIBILITY] Using cached MAB threshold: {effective_min_shards}")
        else:
            # Cache miss - get fresh threshold from MAB
            try:
                mab_min_shards, decision_id = await get_formation_threshold(user_id)
                logger.info(f"[ELIGIBILITY] MAB threshold: {mab_min_shards} shards for user {user_id}")
            except Exception as e:
                logger.warning(f"[ELIGIBILITY] MAB failed, using fallback threshold: {e}")
                mab_min_shards = min_shards
                decision_id = None
            
            # Use MAB threshold if available, otherwise fallback
            effective_min_shards = mab_min_shards if mab_min_shards else min_shards
            
            # Cache the fresh threshold
            if decision_id:
                await cache_mab_threshold(user_id, effective_min_shards, decision_id)
        
        
        # Check eligibility conditions using MAB threshold
        has_enough_shards = shard_count >= effective_min_shards
        is_eligible = has_enough_shards
        
        # Build response with detailed information
        eligibility_data = {
            "eligible": is_eligible,
            "shardCount": shard_count,
            "minimumShards": effective_min_shards,  # Use MAB threshold
            "mabThreshold": mab_min_shards,  # Include MAB threshold for debugging
            "fallbackThreshold": min_shards,  # Include fallback for debugging
            "mabDecisionId": decision_id,  # Include decision ID for tracking
            "daysSinceLastRun": min_days_since_last_run,  # Include for consistency
            "reasons": {}
        }
        
        # Add specific reasons if not eligible
        if not is_eligible:
            reasons = []
            if not has_enough_shards:
                reasons.append(f"Not enough shards ({shard_count}/{effective_min_shards} required)")
                eligibility_data["reasons"]["insufficient_shards"] = True
            
            eligibility_data["reasons"]["message"] = "; ".join(reasons)
            logger.warning(f"❌ [ELIGIBILITY] User NOT eligible: {'; '.join(reasons)}")
        else:
            logger.info(f"[ELIGIBILITY] User {user_id} is eligible for crystal formation")
        
        # Cache the eligibility result
        await cache_eligibility(user_id, eligibility_data)
        
        return EligibilityResponse(
            success=True,
            data=eligibility_data
        )
        
    except Exception as e:
        logger.error(f"❌ [ELIGIBILITY] Unexpected error: {str(e)}")
        return EligibilityResponse(
            success=False,
            error=f"Unexpected error during eligibility check: {str(e)}"
        )
