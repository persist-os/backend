"""
Shard Retry Scheduler

Periodically retries failed shard creation attempts to ensure no data is lost.
"""

import asyncio
import logging
from typing import Dict, Any

from app.background_jobs.job_triggers import trigger_background_job
from app.background_jobs.types.job_types import JobType, JobPriority

logger = logging.getLogger(__name__)


async def schedule_shard_retry_for_user(user_id: str) -> bool:
    """
    Schedule a shard retry job for a specific user.
    
    Args:
        user_id: User ID to retry shards for
        
    Returns:
        True if job was scheduled successfully
    """
    try:
        job_id = await trigger_background_job(
            job_type=JobType.SHARD_RETRY,
            user_id=user_id,
            payload={},  # No specific payload needed
            priority=JobPriority.LOW  # Low priority since it's a retry
        )
        
        if job_id:
            logger.info(f"[SHARD_RETRY_SCHEDULER] ✅ Scheduled retry job for user {user_id}: {job_id}")
            return True
        else:
            logger.error(f"[SHARD_RETRY_SCHEDULER] ❌ Failed to schedule retry job for user {user_id}")
            return False
            
    except Exception as e:
        logger.error(f"[SHARD_RETRY_SCHEDULER] Error scheduling retry for user {user_id}: {str(e)}")
        return False


async def schedule_shard_retry_for_all_users() -> Dict[str, Any]:
    """
    Schedule shard retry jobs for all users who have failed shards.
    
    Returns:
        Dict with scheduling results
    """
    try:
        import redis
        from app.config import REDIS_URL
        
        redis_client = redis.from_url(REDIS_URL, decode_responses=True)
        
        # Find all users with failed shards
        pattern = "shard_retry_users:*"
        user_keys = redis_client.keys(pattern)
        
        if not user_keys:
            logger.info("[SHARD_RETRY_SCHEDULER] No users with failed shards found")
            return {"success": True, "scheduled": 0, "message": "No failed shards to retry"}
        
        scheduled_count = 0
        failed_count = 0
        
        for user_key in user_keys:
            # Extract user_id from key (format: shard_retry_users:user_id)
            user_id = user_key.split(":", 1)[1]
            
            success = await schedule_shard_retry_for_user(user_id)
            if success:
                scheduled_count += 1
            else:
                failed_count += 1
        
        logger.info(
            f"[SHARD_RETRY_SCHEDULER] ✅ Scheduled {scheduled_count} retry jobs, "
            f"failed to schedule {failed_count}"
        )
        
        return {
            "success": True,
            "scheduled": scheduled_count,
            "failed": failed_count,
            "total_users": len(user_keys)
        }
        
    except Exception as e:
        logger.error(f"[SHARD_RETRY_SCHEDULER] Error scheduling retry jobs: {str(e)}")
        return {"success": False, "error": str(e)}


async def run_periodic_shard_retry():
    """
    Run periodic shard retry for all users.
    This should be called by a cron job or scheduler.
    """
    logger.info("[SHARD_RETRY_SCHEDULER] 🔄 Starting periodic shard retry...")
    
    result = await schedule_shard_retry_for_all_users()
    
    if result.get("success"):
        logger.info(
            f"[SHARD_RETRY_SCHEDULER] ✅ Periodic retry completed: "
            f"scheduled={result.get('scheduled', 0)}, failed={result.get('failed', 0)}"
        )
    else:
        logger.error(f"[SHARD_RETRY_SCHEDULER] ❌ Periodic retry failed: {result.get('error')}")
    
    return result
