"""
Formation Eligibility Hook

Activity-based crystal formation triggering with zero race conditions.
Triggered after shard creation is fully complete.
"""

import logging
from typing import List, Optional, Dict, Any

from app.background_jobs.crystal_thresholds_mab import get_formation_threshold
from app.background_jobs.job_triggers import trigger_crystal_formation
from app.agents.persona_crystallization.shard_formation import shard_utils

logger = logging.getLogger(__name__)


async def check_and_trigger_formation_after_shard_creation(
    user_id: str,
    created_shard_ids: List[str],
    trigger_source: str = "shard_creation"
) -> Optional[str]:
    """
    Check formation eligibility and trigger formation if threshold is met.
    
    Called AFTER shard creation is fully complete (zero race conditions).
    Uses MAB to determine optimal threshold for this user.
    
    Args:
        user_id: User ID
        created_shard_ids: List of shard IDs that were just created
        trigger_source: Source of the trigger (for tracking)
    
    Returns:
        job_id if formation was triggered, None otherwise
    """
    try:
        logger.info(
            f"[FORMATION_HOOK] Checking eligibility after shard creation | "
            f"user: {user_id} | shards_created: {len(created_shard_ids)} | "
            f"source: {trigger_source}"
        )
        
        # Try to get cached shard count first
        from app.agents.persona_crystallization.crystal_formation.redis_cache import (
            get_cached_shard_count, cache_shard_count, invalidate_user_cache
        )
        
        cached_count = await get_cached_shard_count(user_id)
        if cached_count is not None:
            # Cache was updated by dual species processor - use it directly
            current_shard_count = cached_count
            logger.info(f"[FORMATION_HOOK] Using updated cache count: {current_shard_count}")
        else:
            # Cache miss - get fresh count from Convex
            unprocessed_shards = await shard_utils.get_unprocessed_shards(user_id, limit=1000)
            current_shard_count = len(unprocessed_shards)
            logger.info(f"[FORMATION_HOOK] Cache miss - fetched fresh shard count: {current_shard_count}")
            
            # Cache the fresh count
            await cache_shard_count(user_id, current_shard_count)
        
        # Try to get cached MAB threshold
        from app.agents.persona_crystallization.crystal_formation.redis_cache import (
            get_cached_mab_threshold, cache_mab_threshold
        )
        
        cached_threshold = await get_cached_mab_threshold(user_id)
        if cached_threshold is not None:
            min_shards_required, decision_id = cached_threshold
            logger.info(f"[FORMATION_HOOK] Using cached MAB threshold: {min_shards_required}")
        else:
            # Cache miss - get fresh threshold from MAB
            min_shards_required, decision_id = await get_formation_threshold(user_id)
            logger.info(f"[FORMATION_HOOK] Cache miss - fetched fresh MAB threshold: {min_shards_required}")
            
            # Cache the fresh threshold
            if decision_id:
                await cache_mab_threshold(user_id, min_shards_required, decision_id)
        
        logger.info(
            f"[FORMATION_HOOK] MAB decision | user: {user_id} | "
            f"current_shards: {current_shard_count} | "
            f"required_threshold: {min_shards_required} | "
            f"decision_id: {decision_id}"
        )
        
        # Check if threshold is met
        if current_shard_count >= min_shards_required:
            logger.info(
                f"[FORMATION_HOOK] Threshold met - triggering formation | "
                f"user: {user_id} | shards: {current_shard_count}/{min_shards_required}"
            )
            
            # Trigger formation with specific shard IDs
            job_id = await trigger_crystal_formation(
                user_id=user_id,
                trigger_source=trigger_source
            )
            
            if job_id:
                logger.info(
                    f"[FORMATION_HOOK] Formation triggered successfully | "
                    f"user: {user_id} | job_id: {job_id} | "
                    f"shards: {current_shard_count}"
                )
                
                # Invalidate cache after formation trigger (shards will be consumed)
                await invalidate_user_cache(user_id)
                
                return job_id
            else:
                logger.error(
                    f"[FORMATION_HOOK] Failed to trigger formation | "
                    f"user: {user_id} | shards: {current_shard_count}"
                )
                return None
        else:
            logger.info(
                f"[FORMATION_HOOK] Threshold not met - no formation | "
                f"user: {user_id} | shards: {current_shard_count}/{min_shards_required}"
            )
            return None
            
    except Exception as e:
        logger.error(
            f"[FORMATION_HOOK] Error checking formation eligibility | "
            f"user: {user_id} | error: {str(e)}",
            exc_info=True
        )
        return None


async def trigger_formation_if_eligible(
    user_id: str,
    trigger_source: str = "manual"
) -> Optional[str]:
    """
    Unified formation trigger - single entry point for all formation triggers.
    
    Uses MAB to determine if formation should happen based on current shard count.
    
    Args:
        user_id: User ID
        trigger_source: Source of the trigger (manual, dam, etc.)
    
    Returns:
        job_id if formation was triggered, None otherwise
    """
    try:
        logger.info(
            f"[FORMATION_HOOK] Unified trigger check | "
            f"user: {user_id} | source: {trigger_source}"
        )
        
        # Try to get cached shard count first
        from app.agents.persona_crystallization.crystal_formation.redis_cache import (
            get_cached_shard_count, cache_shard_count
        )
        
        cached_count = await get_cached_shard_count(user_id)
        if cached_count is not None:
            current_shard_count = cached_count
            logger.info(f"[FORMATION_HOOK] Using cached shard count: {current_shard_count}")
        else:
            # Cache miss - get fresh count from Convex
            unprocessed_shards = await shard_utils.get_unprocessed_shards(user_id, limit=1000)
            current_shard_count = len(unprocessed_shards)
            logger.info(f"[FORMATION_HOOK] Cache miss - fetched fresh shard count: {current_shard_count}")
            
            # Cache the fresh count
            await cache_shard_count(user_id, current_shard_count)
        
        # Try to get cached MAB threshold
        from app.agents.persona_crystallization.crystal_formation.redis_cache import (
            get_cached_mab_threshold, cache_mab_threshold
        )
        
        cached_threshold = await get_cached_mab_threshold(user_id)
        if cached_threshold is not None:
            min_shards_required, decision_id = cached_threshold
            logger.info(f"[FORMATION_HOOK] Using cached MAB threshold: {min_shards_required}")
        else:
            # Cache miss - get fresh threshold from MAB
            min_shards_required, decision_id = await get_formation_threshold(user_id)
            logger.info(f"[FORMATION_HOOK] Cache miss - fetched fresh MAB threshold: {min_shards_required}")
            
            # Cache the fresh threshold
            if decision_id:
                await cache_mab_threshold(user_id, min_shards_required, decision_id)
        
        logger.info(
            f"[FORMATION_HOOK] Unified MAB decision | user: {user_id} | "
            f"current_shards: {current_shard_count} | "
            f"required_threshold: {min_shards_required} | "
            f"decision_id: {decision_id}"
        )
        
        # Check if threshold is met
        if current_shard_count >= min_shards_required:
            logger.info(
                f"[FORMATION_HOOK] Unified threshold met - triggering formation | "
                f"user: {user_id} | shards: {current_shard_count}/{min_shards_required}"
            )
            
            # Trigger formation
            job_id = await trigger_crystal_formation(
                user_id=user_id,
                trigger_source=trigger_source
            )
            
            if job_id:
                logger.info(
                    f"[FORMATION_HOOK] Unified formation triggered | "
                    f"user: {user_id} | job_id: {job_id} | "
                    f"shards: {current_shard_count}"
                )
                return job_id
            else:
                logger.error(
                    f"[FORMATION_HOOK] Unified formation failed | "
                    f"user: {user_id} | shards: {current_shard_count}"
                )
                return None
        else:
            logger.info(
                f"[FORMATION_HOOK] Unified threshold not met | "
                f"user: {user_id} | shards: {current_shard_count}/{min_shards_required}"
            )
            return None
            
    except Exception as e:
        logger.error(
            f"[FORMATION_HOOK] Unified trigger error | "
            f"user: {user_id} | error: {str(e)}",
            exc_info=True
        )
        return None
