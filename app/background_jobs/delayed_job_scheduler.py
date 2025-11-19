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
from app.background_jobs.job_triggers import trigger_cognitive_field_merge
from app.rate_limiter.redis_client import get_redis_client, execute_with_retry
from app.utility.scheduler_utils import calculate_next_run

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
    MERGE_CANDIDATE_SET = "cognitive_field:merge:candidates"
    MERGE_CHECK_INTERVAL = 60  # Seconds between merge scans
    
    def __init__(self):
        self.running = False
        self.queue = get_redis_job_queue()
        self._redis_available = True
        self._last_merge_check = 0.0
    
    async def start(self):
        """Start the delayed job scheduler."""
        self.running = True
        logger.info("[DELAYED_SCHEDULER] Started")
        
        while self.running:
            try:
                await self._process_ready_jobs()
                await self._process_merge_candidates()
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
            
            # Get ready jobs (score <= current_time) - wrapped in execute_with_retry
            ready_jobs = await execute_with_retry(
                lambda client: client.zrangebyscore(
                    self.DELAYED_JOBS_ZSET,
                    min=0,
                    max=current_time,
                    withscores=True,
                    start=0,
                    num=self.BATCH_SIZE
                ),
                client=redis_client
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
                        # CRITICAL FIX: Don't reschedule here - rescheduling happens AFTER execution completes
                        # This prevents infinite loops when jobs fail (widget deleted, etc.)
                        # Rescheduling is now handled by post-execution hook in worker_pool.py
                        
                        # Remove from delayed queue - wrapped in execute_with_retry
                        await execute_with_retry(
                            lambda client: client.zrem(self.DELAYED_JOBS_ZSET, job_data),
                            client=redis_client
                        )
                        logger.debug(f"[DELAYED_SCHEDULER] Moved job {job_info.get('job_id', 'unknown')} to main stream")
                    else:
                        logger.warning(f"[DELAYED_SCHEDULER] Failed to move job {job_info.get('job_id', 'unknown')} to stream")
                        
                except Exception as e:
                    logger.error(f"[DELAYED_SCHEDULER] Error processing job: {e}", exc_info=True)
                    # Remove problematic job to prevent infinite retry - wrapped in execute_with_retry
                    await execute_with_retry(
                        lambda client: client.zrem(self.DELAYED_JOBS_ZSET, job_data),
                        client=redis_client
                    )
            
        except Exception as e:
            logger.error(f"[DELAYED_SCHEDULER] Error processing ready jobs: {e}", exc_info=True)
            self._redis_available = False
    
    async def _process_merge_candidates(self):
        """Schedule cognitive field merges for users flagged by usage data."""
        if (time.time() - self._last_merge_check) < self.MERGE_CHECK_INTERVAL:
            return

        redis_client = await get_redis_client()
        if not redis_client:
            return

        self._last_merge_check = time.time()

        try:
            # Get candidate IDs - wrapped in execute_with_retry
            candidate_ids = await execute_with_retry(
                lambda client: client.smembers(self.MERGE_CANDIDATE_SET),
                client=redis_client
            )
            if not candidate_ids:
                return

            removals = []
            for raw_user_id in candidate_ids:
                user_id = raw_user_id.decode() if isinstance(raw_user_id, bytes) else raw_user_id
                try:
                    await trigger_cognitive_field_merge(
                        user_id=user_id,
                        candidate_field_ids=None,
                        trigger_source="usage_scheduler",
                        priority=JobPriority.LOW
                    )
                    removals.append(raw_user_id)
                except Exception as exc:
                    logger.error(
                        "[DELAYED_SCHEDULER] Failed to trigger cognitive field merge for %s: %s",
                        user_id,
                        exc,
                        exc_info=True
                    )

            # Remove processed candidates - wrapped in execute_with_retry
            if removals:
                async def _remove_candidates_operation(client):
                    pipe = client.pipeline()
                    for member in removals:
                        pipe.srem(self.MERGE_CANDIDATE_SET, member)
                    return await pipe.execute()
                
                await execute_with_retry(
                    _remove_candidates_operation,
                    client=redis_client
                )
        except Exception as exc:
            logger.error(
                "[DELAYED_SCHEDULER] Error processing merge candidates: %s",
                exc,
                exc_info=True
            )
    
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
        job_id: Optional[str] = None,
        is_recurring: bool = False,
        recurrence_config: Optional[Dict[str, Any]] = None
    ) -> Optional[str]:
        """
        Schedule a job for delayed execution.
        
        Args:
            job_type: Type of job
            user_id: User ID
            payload: Job payload
            delay_seconds: Delay in seconds
            priority: Job priority
            job_id: Convex job ID (required)
            is_recurring: Whether this is a recurring job (default: False)
            recurrence_config: Configuration for recurring jobs (required if is_recurring=True)
        
        Returns:
            job_id if successful, None otherwise
        """
        logger.info(f"[DELAYED_SCHEDULER] 🔍 Scheduling delayed job - job_id: {job_id}, type: {job_type.value}, delay: {delay_seconds}s, recurring: {is_recurring}")
        
        # Validate that job_id is provided (should be Convex job ID)
        if not job_id:
            logger.error(f"[DELAYED_SCHEDULER] ❌ No job_id provided for delayed job {job_type.value} - job_id is required")
            return None
        
        if is_recurring and not recurrence_config:
            logger.error(f"[DELAYED_SCHEDULER] ❌ Recurring job requires recurrence_config")
            return None
        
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
                "execute_at": execute_at,
                "is_recurring": is_recurring
            }
            
            # Add recurrence config if this is a recurring job
            if is_recurring and recurrence_config:
                job_data["recurrence_config"] = recurrence_config
            
            # Add to delayed jobs ZSET - wrapped in execute_with_retry
            result = await execute_with_retry(
                lambda client: client.zadd(
                    self.DELAYED_JOBS_ZSET,
                    {json.dumps(job_data): execute_at}
                ),
                client=redis_client
            )
            
            if result is None:
                logger.error(f"[DELAYED_SCHEDULER] Failed to schedule job: Redis operation failed")
                self._redis_available = False
                return None
            
            logger.info(
                f"[DELAYED_SCHEDULER] ✅ Scheduled {job_type.value} job for user {user_id} "
                f"in {delay_seconds}s (execute_at: {execute_at}) - job_id: {job_id}, recurring: {is_recurring}"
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
            
            # Get total count - wrapped in execute_with_retry
            total_count = await execute_with_retry(
                lambda client: client.zcard(self.DELAYED_JOBS_ZSET),
                client=redis_client
            ) or 0
            
            # Get ready count (jobs that should execute now) - wrapped in execute_with_retry
            ready_count = await execute_with_retry(
                lambda client: client.zcount(
                    self.DELAYED_JOBS_ZSET,
                    min=0,
                    max=current_time
                ),
                client=redis_client
            ) or 0
            
            # Get next job time - wrapped in execute_with_retry
            next_jobs = await execute_with_retry(
                lambda client: client.zrange(
                    self.DELAYED_JOBS_ZSET,
                    start=0,
                    end=0,
                    withscores=True
                ),
                client=redis_client
            ) or []
            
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
    
    async def _reschedule_recurring_job(self, job_info: Dict[str, Any]) -> None:
        """Reschedule a recurring job after execution."""
        try:
            recurrence_config = job_info.get("recurrence_config", {})
            if not recurrence_config:
                logger.warning("[DELAYED_SCHEDULER] Recurring job missing recurrence_config, skipping reschedule")
                return
            
            frequency = recurrence_config.get("frequency", "daily")
            widget_id = recurrence_config.get("widget_id")
            
            # Calculate next run time using completion time (current_time is when scheduler processes after execution)
            current_time = time.time()
            next_run = calculate_next_run(frequency, current_time=current_time)
            
            # CRITICAL FIX: Check widget exists before rescheduling (Pattern 47: Entity Existence Validation)
            # WHY: Deleted widgets kept getting rescheduled, causing 43K retries. Widget deleted from
            # Convex, but recurring job in Redis ZSET kept rescheduling it. Must check existence before
            # rescheduling and auto-disable scheduling if entity deleted.
            if widget_id:
                try:
                    from app.convex_toolkit.api.project_widgets_convex import get_widget, update_widget
                    from app.services.widget_scheduler import get_widget_scheduler
                    
                    widget_response = await get_widget(widget_id)
                    if not widget_response.success or not widget_response.data:
                        # Widget not found (deleted) - don't reschedule and auto-disable
                        logger.warning(
                            f"[DELAYED_SCHEDULER] ⚠️ Widget {widget_id} not found (deleted). "
                            f"Skipping reschedule and auto-disabling scheduling."
                        )
                        
                        # Try to remove recurring job from Redis ZSET
                        redis_client = await get_redis_client()
                        if redis_client:
                            all_jobs = await redis_client.zrange(self.DELAYED_JOBS_ZSET, 0, -1, withscores=True)
                            for job_data, score in all_jobs:
                                try:
                                    job_info_check = json.loads(job_data)
                                    if job_info_check.get("is_recurring"):
                                        recurrence_config_check = job_info_check.get("recurrence_config", {})
                                        if recurrence_config_check.get("widget_id") == widget_id:
                                            await redis_client.zrem(self.DELAYED_JOBS_ZSET, job_data)
                                            logger.info(f"[DELAYED_SCHEDULER] Removed recurring job for deleted widget {widget_id}")
                                except Exception:
                                    continue
                        
                        # Don't reschedule - widget is deleted
                        return
                    
                    # Widget exists - update metadata and continue with rescheduling
                    widget = widget_response.data
                    current_count = widget.get("scheduledRunCount", 0)
                    user_id = widget.get("userId")
                    if user_id:
                        update_response = await update_widget(widget_id, {
                            "lastScheduledRun": int(current_time),
                            "nextScheduledRun": next_run,
                            "scheduledRunCount": current_count + 1,
                            "updatedAt": int(current_time)
                        }, user_id)
                        if update_response.success:
                            logger.info(
                                f"[DELAYED_SCHEDULER] Updated widget {widget_id} metadata: "
                                f"next_run={next_run}, run_count={current_count + 1}"
                            )
                        else:
                            logger.warning(f"[DELAYED_SCHEDULER] Failed to update widget metadata: {update_response.error}")
                    else:
                        logger.warning(f"[DELAYED_SCHEDULER] Widget {widget_id} missing userId, skipping metadata update")
                except Exception as e:
                    logger.error(f"[DELAYED_SCHEDULER] Failed to check widget or update metadata: {e}", exc_info=True)
                    # Don't reschedule if widget check fails - safer to skip than reschedule deleted widget
                    return
            
            # Re-add job to ZSET with new execute_at
            job_info["execute_at"] = next_run
            job_info["scheduled_at"] = current_time
            
            redis_client = await get_redis_client()
            if redis_client:
                # Reschedule job - wrapped in execute_with_retry
                result = await execute_with_retry(
                    lambda client: client.zadd(
                        self.DELAYED_JOBS_ZSET,
                        {json.dumps(job_info): next_run}
                    ),
                    client=redis_client
                )
                
                if result is None:
                    logger.error("[DELAYED_SCHEDULER] Failed to reschedule job: Redis operation failed")
                else:
                    logger.info(
                        f"[DELAYED_SCHEDULER] Rescheduled recurring job {job_info.get('job_id', 'unknown')} "
                        f"for {frequency} execution at {next_run}"
                    )
            else:
                logger.error("[DELAYED_SCHEDULER] Redis unavailable, cannot reschedule job")
                
        except Exception as e:
            logger.error(f"[DELAYED_SCHEDULER] Error rescheduling recurring job: {e}", exc_info=True)
            raise
    
    async def schedule_recurring_job(
        self,
        job_type: JobType,
        user_id: str,
        payload: Dict[str, Any],
        frequency: str,
        widget_id: Optional[str] = None,
        priority: JobPriority = JobPriority.NORMAL,
        job_id: Optional[str] = None,
        delay_seconds: Optional[int] = None  # NEW: Optional delay for immediate execution
    ) -> Optional[str]:
        """
        Schedule a recurring job.
        
        Args:
            job_type: Type of job
            user_id: User ID
            payload: Job payload
            frequency: Recurrence frequency (hourly, daily, weekly, monthly)
            widget_id: Widget ID (if this is a widget job, for metadata updates)
            priority: Job priority
            job_id: Convex job ID (required)
            delay_seconds: Optional delay in seconds. If 0, runs immediately.
                          If None, calculates delay using calculate_next_run().
        
        Returns:
            job_id if successful, None otherwise
        """
        if not job_id:
            logger.error("[DELAYED_SCHEDULER] job_id is required for recurring jobs")
            return None
        
        # Generate unique schedule_id for this recurring schedule
        schedule_id = f"{job_type.value}:{widget_id or user_id}:{int(time.time())}"
        
        # Calculate delay_seconds if not provided
        if delay_seconds is None:
            # Calculate next run time using frequency
            next_run = calculate_next_run(frequency)
            delay_seconds = int(next_run - time.time())
        elif delay_seconds == 0:
            # Immediate execution - log it
            logger.info(f"[DELAYED_SCHEDULER] Scheduling immediate execution for recurring job {job_id}")
        
        # Build recurrence config
        recurrence_config = {
            "frequency": frequency,
            "widget_id": widget_id,
            "schedule_id": schedule_id
        }
        
        # Schedule using existing delayed job method with recurring flag
        return await self.schedule_delayed_job(
            job_type=job_type,
            user_id=user_id,
            payload=payload,
            delay_seconds=delay_seconds,  # Use provided or calculated delay
            priority=priority,
            job_id=job_id,
            is_recurring=True,
            recurrence_config=recurrence_config
        )
    
    async def cancel_recurring_job(self, schedule_id: str) -> bool:
        """
        Cancel a recurring job by schedule_id.
        
        Args:
            schedule_id: Unique schedule ID to cancel
        
        Returns:
            True if any jobs were removed, False otherwise
        """
        if not self._redis_available:
            logger.warning("[DELAYED_SCHEDULER] Redis unavailable, cannot cancel recurring job")
            return False
        
        redis_client = await get_redis_client()
        if not redis_client:
            self._redis_available = False
            return False
        
        try:
            # Get all jobs from ZSET - wrapped in execute_with_retry
            all_jobs = await execute_with_retry(
                lambda client: client.zrange(
                    self.DELAYED_JOBS_ZSET,
                    0,
                    -1,
                    withscores=True
                ),
                client=redis_client
            ) or []
            
            removed_count = 0
            for job_data, score in all_jobs:
                try:
                    job_info = json.loads(job_data)
                    recurrence_config = job_info.get("recurrence_config", {})
                    if recurrence_config.get("schedule_id") == schedule_id:
                        # Remove job - wrapped in execute_with_retry
                        result = await execute_with_retry(
                            lambda client: client.zrem(self.DELAYED_JOBS_ZSET, job_data),
                            client=redis_client
                        )
                        if result:
                            removed_count += 1
                            logger.info(
                                f"[DELAYED_SCHEDULER] Cancelled recurring job {job_info.get('job_id', 'unknown')} "
                                f"with schedule_id {schedule_id}"
                            )
                except Exception as e:
                    logger.error(f"[DELAYED_SCHEDULER] Error parsing job data during cancellation: {e}", exc_info=True)
                    continue
            
            if removed_count > 0:
                logger.info(f"[DELAYED_SCHEDULER] Cancelled {removed_count} recurring job(s) with schedule_id {schedule_id}")
            
            return removed_count > 0
            
        except Exception as e:
            logger.error(f"[DELAYED_SCHEDULER] Error cancelling recurring job: {e}", exc_info=True)
            return False


# Global scheduler instance
_scheduler: Optional[DelayedJobScheduler] = None

def get_delayed_job_scheduler() -> DelayedJobScheduler:
    """Get or create global delayed job scheduler."""
    global _scheduler
    if _scheduler is None:
        _scheduler = DelayedJobScheduler()
    return _scheduler
