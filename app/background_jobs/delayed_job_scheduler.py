"""
Delayed Job Scheduler - Clean solution for delayed job execution.

Uses Redis Sorted Sets (ZSET) for scheduling delayed jobs, then moves them
to the main Redis Stream when ready. This eliminates the busy loop problem
and provides proper delayed execution.

Architecture:
- Delayed jobs stored in ZSET with timestamp scores
- Scheduler runs every 10 seconds to move ready jobs to main stream
- Workers only consume from main stream (no delay checking needed)
- Clean separation of concerns
"""

import asyncio
import json
import logging
import time
from typing import Dict, Any, Optional

from app.background_jobs.redis_job_queue import get_redis_job_queue
from app.background_jobs.types.job_types import JobType, JobPriority
from app.rate_limiter.redis_client import get_redis_client, execute_with_retry

logger = logging.getLogger(__name__)

class DelayedJobScheduler:
    """
    Schedules delayed jobs using Redis Sorted Sets.
    
    Features:
    - Stores delayed jobs in ZSET with timestamp scores
    - Moves ready jobs to main Redis Stream
    - Runs every 10 seconds to check for ready jobs
    - Handles Redis unavailability gracefully
    - Prevents duplicate job creation
    """
    
    DELAYED_JOBS_ZSET = "crystal:delayed_jobs"
    SCHEDULER_INTERVAL = 10  # Check every 10 seconds
    BATCH_SIZE = 50  # Process up to 50 jobs per cycle
    
    def __init__(self):
        self.running = False
        self.queue = get_redis_job_queue()
        self._redis_available = True
    
    async def start(self):
        """Start the delayed job scheduler."""
        self.running = True
        logger.info("[DELAYED_SCHEDULER] Started")
        
        while self.running:
            try:
                await self._process_ready_jobs()
                await asyncio.sleep(self.SCHEDULER_INTERVAL)
            except asyncio.CancelledError:
                logger.info("[DELAYED_SCHEDULER] Cancelled")
                break
            except Exception as e:
                logger.error(f"[DELAYED_SCHEDULER] Error in main loop: {e}", exc_info=True)
                await asyncio.sleep(5)  # Brief pause on error
        
        logger.info("[DELAYED_SCHEDULER] Stopped")
    
    def stop(self):
        """Stop the scheduler."""
        self.running = False
    
    async def _process_ready_jobs(self):
        """Move ready jobs from ZSET to main Redis Stream."""
        if not self._redis_available:
            return
        
        redis_client = await get_redis_client()
        if not redis_client:
            self._redis_available = False
            return
        
        try:
            current_time = time.time()
            
            # Get ready jobs (score <= current_time)
            ready_jobs = await redis_client.zrangebyscore(
                self.DELAYED_JOBS_ZSET,
                min=0,
                max=current_time,
                withscores=True,
                start=0,
                num=self.BATCH_SIZE
            )
            
            if not ready_jobs:
                return
            
            logger.info(f"[DELAYED_SCHEDULER] Processing {len(ready_jobs)} ready jobs")
            
            # Process jobs in batch
            for job_data, score in ready_jobs:
                try:
                    # Parse job data
                    job_info = json.loads(job_data)
                    
                    # Move to main stream
                    success = await self._move_job_to_stream(job_info)
                    
                    if success:
                        # Remove from delayed queue
                        await redis_client.zrem(self.DELAYED_JOBS_ZSET, job_data)
                        logger.debug(f"[DELAYED_SCHEDULER] Moved job {job_info.get('job_id', 'unknown')} to main stream")
                    else:
                        logger.warning(f"[DELAYED_SCHEDULER] Failed to move job {job_info.get('job_id', 'unknown')} to stream")
                        
                except Exception as e:
                    logger.error(f"[DELAYED_SCHEDULER] Error processing job: {e}", exc_info=True)
                    # Remove problematic job to prevent infinite retry
                    await redis_client.zrem(self.DELAYED_JOBS_ZSET, job_data)
            
        except Exception as e:
            logger.error(f"[DELAYED_SCHEDULER] Error processing ready jobs: {e}", exc_info=True)
            self._redis_available = False
    
    async def _move_job_to_stream(self, job_info: Dict[str, Any]) -> bool:
        """Move a delayed job to the main Redis Stream."""
        try:
            # Extract job details
            job_type_str = job_info['type']
            user_id = job_info['user_id']
            payload = job_info['payload']
            job_id = job_info.get('job_id')
            priority_str = job_info.get('priority', 'normal')
            
            # Find JobType enum
            job_type = None
            for jt in JobType:
                if jt.value == job_type_str:
                    job_type = jt
                    break
            
            if not job_type:
                logger.error(f"[DELAYED_SCHEDULER] Unknown job type: {job_type_str}")
                return False
            
            # Parse priority
            priority = JobPriority.NORMAL
            try:
                priority = JobPriority(priority_str)
            except ValueError:
                priority = JobPriority.NORMAL
            
            # Enqueue to main stream (no delay - it's ready now)
            result = await self.queue.enqueue_job(
                job_type=job_type,
                user_id=user_id,
                payload=payload,
                priority=priority,
                job_id=job_id,
                delay_seconds=0  # No delay - ready to process
            )
            
            return result is not None
            
        except Exception as e:
            logger.error(f"[DELAYED_SCHEDULER] Error moving job to stream: {e}", exc_info=True)
            return False
    
    async def schedule_delayed_job(
        self,
        job_type: JobType,
        user_id: str,
        payload: Dict[str, Any],
        delay_seconds: int,
        priority: JobPriority = JobPriority.NORMAL,
        job_id: Optional[str] = None
    ) -> Optional[str]:
        """
        Schedule a job for delayed execution.
        
        Args:
            job_type: Type of job
            user_id: User ID
            payload: Job payload
            delay_seconds: Delay in seconds
            priority: Job priority
            job_id: Optional job ID
        
        Returns:
            job_id if successful, None otherwise
        """
        if not self._redis_available:
            logger.warning(f"[DELAYED_SCHEDULER] Redis unavailable, delayed job not scheduled: {job_type.value}")
            return None
        
        redis_client = await get_redis_client()
        if not redis_client:
            self._redis_available = False
            return None
        
        try:
            # Calculate execution time
            execute_at = time.time() + delay_seconds
            
            # Create job data
            job_data = {
                "type": job_type.value,
                "user_id": user_id,
                "payload": payload,
                "priority": priority.value,
                "job_id": job_id,
                "scheduled_at": time.time(),
                "execute_at": execute_at
            }
            
            # Add to delayed jobs ZSET
            await redis_client.zadd(
                self.DELAYED_JOBS_ZSET,
                {json.dumps(job_data): execute_at}
            )
            
            logger.info(
                f"[DELAYED_SCHEDULER] Scheduled {job_type.value} job for user {user_id} "
                f"in {delay_seconds}s (execute_at: {execute_at})"
            )
            
            return job_id
            
        except Exception as e:
            logger.error(f"[DELAYED_SCHEDULER] Failed to schedule delayed job: {e}", exc_info=True)
            self._redis_available = False
            return None
    
    async def get_delayed_job_stats(self) -> Dict[str, Any]:
        """Get statistics about delayed jobs."""
        if not self._redis_available:
            return {"redis_available": False}
        
        redis_client = await get_redis_client()
        if not redis_client:
            return {"redis_available": False}
        
        try:
            current_time = time.time()
            
            # Get total count
            total_count = await redis_client.zcard(self.DELAYED_JOBS_ZSET)
            
            # Get ready count (jobs that should execute now)
            ready_count = await redis_client.zcount(
                self.DELAYED_JOBS_ZSET,
                min=0,
                max=current_time
            )
            
            # Get next job time
            next_jobs = await redis_client.zrange(
                self.DELAYED_JOBS_ZSET,
                start=0,
                end=0,
                withscores=True
            )
            
            next_execute_at = None
            if next_jobs:
                next_execute_at = next_jobs[0][1]
            
            return {
                "redis_available": True,
                "total_delayed_jobs": total_count,
                "ready_jobs": ready_count,
                "next_execute_at": next_execute_at,
                "next_delay_seconds": max(0, next_execute_at - current_time) if next_execute_at else None
            }
            
        except Exception as e:
            logger.error(f"[DELAYED_SCHEDULER] Error getting stats: {e}", exc_info=True)
            return {"redis_available": False, "error": str(e)}


# Global scheduler instance
_scheduler: Optional[DelayedJobScheduler] = None

def get_delayed_job_scheduler() -> DelayedJobScheduler:
    """Get or create global delayed job scheduler."""
    global _scheduler
    if _scheduler is None:
        _scheduler = DelayedJobScheduler()
    return _scheduler
