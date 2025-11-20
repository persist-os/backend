"""
Generic Job Trigger - Single function for all background jobs.

Eliminates code duplication by providing ONE trigger function that works for all job types.
Follows the atomic creation pattern: Convex record → Redis enqueue.

Usage:
    from app.background_jobs.job_trigger import trigger_background_job
    
    job_id = await trigger_background_job(
        job_type=JobType.STARDUST_STREAM_DETECTION,
        user_id=user_id,
        payload={"shard_ids": [...]},
        priority=JobPriority.LOW
    )
"""

import logging
from typing import Dict, Any, Optional

from app.background_jobs.redis_job_queue import get_redis_job_queue
from app.background_jobs.delayed_job_scheduler import get_delayed_job_scheduler
from app.background_jobs.types.job_types import JobType, JobPriority
from app.convex_toolkit.api import background_jobs_convex
from app.convex_toolkit.convex_response_handler import unwrap_convex_response

logger = logging.getLogger(__name__)


async def trigger_background_job(
    job_type: JobType,
    user_id: str,
    payload: Dict[str, Any],
    priority: JobPriority = JobPriority.NORMAL,
    delay_seconds: int = 0
) -> Optional[str]:
    """
    Generic trigger for ANY background job type.
    
    Implements atomic creation pattern:
    1. Check job creation rate limit (NEW - prevents job spam)
    2. Create Convex record first (get Convex-generated job ID)
    3. Enqueue to Redis with that job_id (worker-safe)
    
    Args:
        job_type: Type of job to trigger
        user_id: User ID
        payload: Job-specific data
        priority: Job priority (default NORMAL)
        delay_seconds: Delay before execution (default 0)
    
    Returns:
        job_id if successfully enqueued, None otherwise
    
    Example:
        # Trigger stardust detection
        job_id = await trigger_background_job(
            job_type=JobType.STARDUST_STREAM_DETECTION,
            user_id="user_123",
            payload={"shard_ids": ["shard_1", "shard_2"]},
            priority=JobPriority.LOW
        )
    """
    # STEP 0: Check job creation rate limit (NEW - prevents job spam)
    from app.services.safeguard_service import get_safeguard_service
    
    safeguard_service = await get_safeguard_service()
    rate_limit_result = await safeguard_service.check_rate_limit(
        identifier=user_id,
        limit_type="job_creation"  # 100 jobs/hour per user
    )
    
    if not rate_limit_result.is_allowed:
        logger.warning(
            f"[TRIGGER:{job_type.value}] Job creation rate limit exceeded for user {user_id}. "
            f"Retry after: {rate_limit_result.retry_after}s"
        )
        return None
    
    # STEP 1: Create Convex record FIRST to get job_id
    try:
        raw_response = await background_jobs_convex.create_job(
            user_id=user_id,
            job_type=job_type.value,
            payload=payload,
            priority=priority.value
        )
        
        # Use response handler to properly unwrap nested Convex response
        response = unwrap_convex_response(raw_response, context="create_job")
        
        if not response.success:
            logger.error(
                f"[TRIGGER:{job_type.value}] Failed to create Convex job record: "
                f"{response.error or response.message}"
            )
            return None
        
        # Extract jobId from unwrapped data
        data = response.data or {}
        job_id = data.get("jobId")
        
        logger.info(f"[TRIGGER:{job_type.value}] 🔍 Convex job created with jobId: {job_id}")
        
        if not job_id:
            logger.error(
                f"[TRIGGER:{job_type.value}] Convex record created but no jobId in response: {data}"
            )
            return None
            
    except Exception as e:
        logger.error(
            f"[TRIGGER:{job_type.value}] Exception creating Convex job record: {e}",
            exc_info=True
        )
        return None
    
    # STEP 2: Route to appropriate queue based on delay
    if delay_seconds > 0:
        # Use delayed job scheduler for jobs with delays
        logger.info(f"[TRIGGER:{job_type.value}] 🔄 Routing to delayed job scheduler with job_id: {job_id}, delay: {delay_seconds}s")
        scheduler = get_delayed_job_scheduler()
        scheduled_job_id = await scheduler.schedule_delayed_job(
            job_type=job_type,
            user_id=user_id,
            payload=payload,
            delay_seconds=delay_seconds,
            priority=priority,
            job_id=job_id
        )
        
        if not scheduled_job_id:
            logger.error(
                f"[TRIGGER:{job_type.value}] ❌ Failed to schedule delayed job {job_id}"
            )
            return None
        
        delay_msg = f", delay={delay_seconds}s"
        logger.info(
            f"[TRIGGER:{job_type.value}] ✅ Successfully scheduled delayed job {scheduled_job_id} "
            f"for user {user_id}{delay_msg} (original Convex job_id: {job_id})"
        )
        return scheduled_job_id
    
    else:
        # Use immediate Redis Stream for jobs without delays
        queue = get_redis_job_queue()
        redis_success = await queue.enqueue_job(
            job_type=job_type,
            user_id=user_id,
            payload=payload,
            priority=priority,
            job_id=job_id,
            delay_seconds=0
        )
        
        if not redis_success:
            logger.error(
                f"[TRIGGER:{job_type.value}] Failed to enqueue to Redis for job {job_id}"
            )
            return None
        
        logger.info(
            f"[TRIGGER:{job_type.value}] ✅ Atomically created job {job_id} "
            f"for user {user_id}"
        )
        return job_id

