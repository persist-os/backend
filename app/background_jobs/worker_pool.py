"""
Async Worker Pool - Manages workers that consume and execute jobs.

Simple, production-ready worker pool that:
- Consumes jobs from Redis queue
- Uses existing distributed lock manager
- Executes jobs with registered async handlers
- Handles errors gracefully
- Supports long-running AI jobs (10+ minutes)
- No over-engineering
"""

import asyncio
import logging
from typing import Dict, Any, Callable, Optional
from datetime import datetime

from app.background_jobs.redis_job_queue import get_redis_job_queue
from app.background_jobs.types.job_types import JobType, JobStatus, JobPriority
from app.agents.shared_services.distributed_lock_manager import get_distributed_lock_manager
from app.convex_toolkit.api import background_jobs_convex

logger = logging.getLogger(__name__)


# Job timeout configuration (in seconds)
# Adjust these based on expected execution times for different job types
JOB_TIMEOUTS = {
    # Crystal Dam & Intelligence Jobs (can process large batches)
    JobType.SHARD_EXTRACTION.value: 900,      # 15 minutes (batch processing)
    JobType.COGNITIVE_FIELD_FORMATION.value: 600,     # 10 minutes (LLM synthesis)
    # Import Jobs (process potentially large datasets)
    JobType.CHATGPT_IMPORT.value: 300,        # 5 minutes (streaming, no large batches)
    
    # Feedback Jobs (lightweight metric computation)
    JobType.CONTEXT_ENRICHMENT_FEEDBACK.value: 60,  # 1 minute (engagement scoring + Convex update)
    JobType.EVOLUTION_MAB_REWARD.value: 360,  # 6 minutes (5 min wait + computation)
    JobType.FORMATION_MAB_REWARD.value: 360,  # 6 minutes (5 min wait + computation)
    
    # Convergence Optimization Jobs (parameter optimization with multiple API calls)
    JobType.CONVERGENCE_OPTIMIZATION.value: 1800,  # 30 minutes (multiple generations, API calls)
    
    # Widget Jobs (long-running AI agents)
    "widget_execution": 1200,                  # 20 minutes (research, analysis)
    "widget_research": 900,                    # 15 minutes
    "widget_analysis": 900,                   # 15 minutes
    
    # Chaos Generation Jobs (LLM generation with multiple arms)
    JobType.CHAOS_GENERATION.value: 300,      # 5 minutes (LLM generation with multiple arms)
    JobType.COGNITIVE_FIELD_MERGE.value: 300,  # 5 minutes (usage-based merge evaluation)
    
    # Default for unknown job types
    "default": 600,                            # 10 minutes
}


class AsyncWorker:
    """
    Single async worker that consumes and executes jobs.
    
    Uses:
    - Redis queue for job consumption
    - Distributed lock manager for concurrency control
    - Thread pool for blocking operations
    - Registered executors for different job types
    """
    
    def __init__(self, worker_id: str):
        self.worker_id = worker_id
        self.running = False
        self.queue = get_redis_job_queue()
        self.lock_manager = get_distributed_lock_manager()
        
        # Registry: job_type -> executor function
        self.executors: Dict[str, Callable] = {}
        # Registry: job_type -> post-execution hook
        self.hooks: Dict[str, Callable] = {}
    
    def register_executor(self, job_type: str, executor_fn: Callable):
        """Register executor function for a job type."""
        self.executors[job_type] = executor_fn
        logger.info(f"[WORKER-{self.worker_id}] Registered executor: {job_type}")
    
    def register_hook(self, job_type: str, hook_fn: Callable):
        """Register post-execution hook for a job type."""
        self.hooks[job_type] = hook_fn
        logger.debug(f"[WORKER-{self.worker_id}] Registered hook: {job_type}")
    
    async def start(self):
        """
        Start consuming jobs (runs until stopped).
        
        Main loop that:
        1. Gets next job from queue (blocks up to 5s)
        2. Executes job with locking
        3. Updates Convex tracking
        4. Runs post-execution hooks
        """
        self.running = True
        logger.info(f"[WORKER-{self.worker_id}] Started")
        logger.info(f"[WORKER-{self.worker_id}] Entering main loop...")
        
        while self.running:
            try:
                # Priority-aware consumption: CRITICAL first, then NORMAL (Phase 1)
                logger.debug(f"[WORKER-{self.worker_id}] Checking CRITICAL stream...")
                job = await self.queue.consume_next_job(self.worker_id, JobPriority.CRITICAL)
                
                if not job:
                    # No critical jobs, check normal stream
                    logger.debug(f"[WORKER-{self.worker_id}] Checking NORMAL stream...")
                    job = await self.queue.consume_next_job(self.worker_id, JobPriority.NORMAL)
                
                logger.debug(f"[WORKER-{self.worker_id}] consume_next_job returned: {job is not None}")
                
                if job:
                    await self._execute_job(job)
                else:
                    # No job available - brief sleep to prevent busy-waiting
                    await asyncio.sleep(1)
                    
            except asyncio.CancelledError:
                logger.info(f"[WORKER-{self.worker_id}] Cancelled")
                break
            except Exception as e:
                logger.error(f"[WORKER-{self.worker_id}] Error in main loop: {e}", exc_info=True)
                await asyncio.sleep(1)  # Brief pause on error
        
        logger.info(f"[WORKER-{self.worker_id}] Stopped")
    
    def stop(self):
        """Stop consuming jobs."""
        self.running = False
    
    async def _execute_job(self, job: Dict[str, Any]):
        """Execute a single job with full error handling."""
        job_id = job['job_id']
        redis_message_id = job.get('redis_message_id', job_id)  # Fallback for old jobs
        job_type = job['type']
        user_id = job['user_id']
        payload = job['payload']
        
        # No delay checking needed - delayed jobs are handled by the scheduler
        # and only ready jobs reach the main stream
        
        logger.info(f"[WORKER-{self.worker_id}] Executing {job_type} job {job_id}")
        start_time = datetime.now()
        
        # Update status: running (with retry for missing records)
        update_success = False
        job_not_found = False
        last_error_message = None
        
        for attempt in range(3):
            try:
                response = await background_jobs_convex.update_job_status(
                    job_id=job_id,
                    status=JobStatus.RUNNING.value,
                    worker_id=self.worker_id
                )
                if response.get("success"):
                    update_success = True
                    break
                else:
                    error_msg = response.get('message', 'Unknown error')
                    last_error_message = error_msg
                    
                    # Check if job doesn't exist in Convex (stale job in Redis)
                    if "Job not found" in error_msg:
                        job_not_found = True
                        logger.warning(
                            f"[WORKER-{self.worker_id}] ⚠️ STALE JOB DETECTED: {job_id} - "
                            f"exists in Redis but not in Convex. Cleaning up..."
                        )
                        break
                    
                    logger.warning(
                        f"[WORKER-{self.worker_id}] Failed to update job status (attempt {attempt + 1}): {error_msg}"
                    )
                    if attempt < 2:
                        await asyncio.sleep(0.5 * (attempt + 1))  # 0.5s, 1s backoff
            except Exception as e:
                error_str = str(e)
                last_error_message = error_str
                
                # Check if exception message indicates job not found
                if "Job not found" in error_str:
                    job_not_found = True
                    logger.warning(
                        f"[WORKER-{self.worker_id}] ⚠️ STALE JOB DETECTED: {job_id} - "
                        f"exists in Redis but not in Convex. Cleaning up..."
                    )
                    break
                
                logger.warning(
                    f"[WORKER-{self.worker_id}] Exception updating job status (attempt {attempt + 1}): {e}"
                )
                if attempt < 2:
                    await asyncio.sleep(0.5 * (attempt + 1))
        
        # Handle stale jobs - acknowledge and skip execution
        if job_not_found:
            logger.info(
                f"[WORKER-{self.worker_id}] ✅ CLEANED STALE JOB: {job_id} - "
                f"acknowledged in Redis to prevent re-execution"
            )
            # Pass priority for stream-aware ACK (Phase 1)
            job_priority = JobPriority.CRITICAL if job.get('priority') == 'critical' else JobPriority.NORMAL
            await self.queue.acknowledge_job(redis_message_id, priority=job_priority)
            return
        
        if not update_success:
            logger.error(
                f"[WORKER-{self.worker_id}] Could not update job status after 3 attempts: {last_error_message}. "
                f"Continuing with execution anyway"
            )
        
        try:
            # Check if executor exists
            executor = self.executors.get(job_type)
            if not executor:
                raise ValueError(f"No executor registered for job type: {job_type}")
            
            # Acquire distributed lock for this user's operations
            # Use job-specific timeout to support long-running AI jobs
            # For widget execution jobs, use widget-specific lock to enable parallel execution
            if job_type == JobType.WIDGET_EXECUTION.value:
                widget_id = payload.get("widget_id")
                if widget_id:
                    lock_key = f"job:{job_type}:{widget_id}"  # Widget-level lock (enables parallel execution)
                else:
                    lock_key = f"job:{job_type}:{user_id}"  # Fallback to user-level if widget_id missing
            else:
                lock_key = f"job:{job_type}:{user_id}"  # Other jobs remain user-level
            
            lock_timeout = JOB_TIMEOUTS.get(job_type, JOB_TIMEOUTS["default"])
            
            logger.debug(
                f"[WORKER-{self.worker_id}] Acquiring lock for {job_type} "
                f"with {lock_timeout}s timeout (lock_key: {lock_key})"
            )
            
            async with self.lock_manager.lock(lock_key, timeout_seconds=lock_timeout):
                # Execute async function directly (efficient for I/O-bound work)
                result = await executor(user_id, payload)
            
            duration = (datetime.now() - start_time).total_seconds()
            
            # CRITICAL FIX: Check result.success before setting status (Pattern 45: maxAttempts Enforcement)
            # WHY: Worker was always setting status to "completed" even when result.success === false.
            # This caused failed jobs to bypass maxAttempts check and get rescheduled infinitely.
            # Failed jobs must be marked as "failed" to trigger maxAttempts enforcement.
            result_success = result.get("success", False) if isinstance(result, dict) else False
            status = JobStatus.COMPLETED.value if result_success else JobStatus.FAILED.value
            
            # Update status based on result.success
            await background_jobs_convex.update_job_status(
                job_id=job_id,
                status=status,
                result={**result, "duration_seconds": duration},
                error=result.get("error") if not result_success else None
            )
            
            # CRITICAL FIX: Check maxAttempts for failed jobs BEFORE ACKing (Pattern 45)
            # WHY: If job failed and maxAttempts exceeded, ACK job to stop retry loop.
            # This prevents infinite retry loops when jobs fail permanently (e.g., deleted widgets).
            if status == JobStatus.FAILED.value:
                # Query job to get updated attempts count (after status update)
                jobs_response = await background_jobs_convex.get_user_jobs(
                    user_id=user_id,
                    limit=1000
                )
                
                if jobs_response.get("success") and jobs_response.get("data"):
                    jobs = jobs_response["data"]
                    # Handle case where jobs contains strings (job IDs) instead of dicts
                    updated_job = next((j for j in jobs if isinstance(j, dict) and j.get("jobId") == job_id), None)
                    
                    if updated_job:
                        attempts = updated_job.get("attempts", 0)
                        max_attempts = updated_job.get("maxAttempts", 3)
                        
                        if attempts >= max_attempts:
                            # Max attempts exceeded - ACK job (don't allow retry) to stop retry loop
                            logger.warning(
                                f"[WORKER-{self.worker_id}] ⚠️ MAX ATTEMPTS ({max_attempts}) EXCEEDED for job {job_id} "
                                f"(attempts: {attempts}). ACKing to stop retry loop."
                            )
                            job_priority = JobPriority.CRITICAL if job.get('priority') == 'critical' else JobPriority.NORMAL
                            await self.queue.acknowledge_job(redis_message_id, priority=job_priority)
                            
                            # Also remove recurring job from Redis ZSET if it's a recurring job
                            # This prevents scheduler from rescheduling failed jobs
                            try:
                                from app.background_jobs.delayed_job_scheduler import get_delayed_job_scheduler
                                from app.rate_limiter.redis_client import get_redis_client
                                import json
                                
                                scheduler = get_delayed_job_scheduler()
                                redis_client = await get_redis_client()
                                if redis_client:
                                    all_jobs = await redis_client.zrange(scheduler.DELAYED_JOBS_ZSET, 0, -1, withscores=True)
                                    for job_data, score in all_jobs:
                                        try:
                                            job_info_check = json.loads(job_data)
                                            if job_info_check.get("job_id") == job_id:
                                                await redis_client.zrem(scheduler.DELAYED_JOBS_ZSET, job_data)
                                                logger.info(f"[WORKER-{self.worker_id}] Removed failed recurring job {job_id} from Redis ZSET")
                                                break
                                        except Exception:
                                            continue
                            except Exception as cleanup_error:
                                logger.warning(f"[WORKER-{self.worker_id}] Failed to remove recurring job from Redis: {cleanup_error}")
                            
                            return  # Don't ACK again below - already ACKed
            
            # ACK to Redis (only if not already ACKed above)
            # Pass priority for stream-aware ACK (Phase 1)
            job_priority = JobPriority.CRITICAL if job.get('priority') == 'critical' else JobPriority.NORMAL
            await self.queue.acknowledge_job(redis_message_id, priority=job_priority)
            
            # Run post-execution hook if registered (with distributed lock)
            hook = self.hooks.get(job_type)
            if hook:
                # Acquire lock for post-hook to prevent concurrent execution
                # This prevents race conditions where multiple jobs complete simultaneously
                # and trigger duplicate cascade operations (e.g., MAB decisions)
                # For widget execution jobs, use widget-specific lock to match main execution lock
                if job_type == JobType.WIDGET_EXECUTION.value:
                    widget_id = payload.get("widget_id")
                    if widget_id:
                        hook_lock_key = f"post_hook:{job_type}:{widget_id}"  # Widget-level lock
                    else:
                        hook_lock_key = f"post_hook:{job_type}:{user_id}"  # Fallback to user-level
                else:
                    hook_lock_key = f"post_hook:{job_type}:{user_id}"  # Other jobs remain user-level
                
                try:
                    # Try to acquire lock with 5s timeout
                    async with self.lock_manager.lock(hook_lock_key, timeout_seconds=5):
                        await hook(user_id, result)
                        
                except RuntimeError as lock_error:
                    # Lock acquisition failed - another hook is running
                    # RuntimeError is raised by lock() context manager when acquisition fails
                    logger.info(
                        f"[WORKER-{self.worker_id}] Post-hook already running for "
                        f"{job_type}/{user_id}, skipping (prevents duplicate cascade): {lock_error}"
                    )
                except Exception as hook_error:
                    logger.error(
                        f"[WORKER-{self.worker_id}] Hook failed for {job_type}: {hook_error}",
                        exc_info=True
                    )
            
            logger.info(
                f"[WORKER-{self.worker_id}] Completed {job_type} job {job_id} "
                f"in {duration:.2f}s"
            )
            
        except Exception as e:
            logger.error(
                f"[WORKER-{self.worker_id}] Failed {job_type} job {job_id}: {e}",
                exc_info=True
            )
            
            # Update status: failed (this increments attempts in Convex)
            try:
                response = await background_jobs_convex.update_job_status(
                    job_id=job_id,
                    status=JobStatus.FAILED.value,
                    error=str(e)
                )
                
                # CRITICAL: Check maxAttempts before rejecting (Pattern 45: maxAttempts Enforcement)
                # WHY: Redis Streams automatically retries rejected jobs (XPENDING), creating infinite loops
                # if maxAttempts not enforced. Job had 43,104 attempts despite maxAttempts: 3.
                # After update_job_status, attempts is incremented in Convex - query to get updated count.
                jobs_response = await background_jobs_convex.get_user_jobs(
                    user_id=user_id,
                    limit=1000
                )
                
                if jobs_response.get("success") and jobs_response.get("data"):
                    jobs = jobs_response["data"]
                    # Handle case where jobs contains strings (job IDs) instead of dicts
                    updated_job = next((j for j in jobs if isinstance(j, dict) and j.get("jobId") == job_id), None)
                    
                    if updated_job:
                        attempts = updated_job.get("attempts", 0)
                        max_attempts = updated_job.get("maxAttempts", 3)
                        
                        if attempts >= max_attempts:
                            # Max attempts exceeded - ACK job (don't reject) to stop retry loop
                            logger.warning(
                                f"[WORKER-{self.worker_id}] ⚠️ MAX ATTEMPTS ({max_attempts}) EXCEEDED for job {job_id} "
                                f"(attempts: {attempts}). ACKing to stop retry loop."
                            )
                            job_priority = JobPriority.CRITICAL if job.get('priority') == 'critical' else JobPriority.NORMAL
                            await self.queue.acknowledge_job(redis_message_id, priority=job_priority)
                            return  # Don't reject - stops retry loop
                
                # Reject job (will retry via Redis XPENDING) - only if attempts < maxAttempts
                await self.queue.reject_job(redis_message_id)
            except Exception as update_error:
                logger.error(
                    f"[WORKER-{self.worker_id}] Failed to update error status: {update_error}",
                    exc_info=True
                )
                # Still reject if update fails (better than leaving job stuck)
            await self.queue.reject_job(redis_message_id)


class WorkerPool:
    """Simple pool of async workers."""
    
    def __init__(self, num_workers: int = 3):
        self.num_workers = num_workers
        self.workers: list[AsyncWorker] = []
        self.tasks: list[asyncio.Task] = []
    
    def create_workers(self) -> list[AsyncWorker]:
        """
        Create workers (don't start yet).
        Call this to configure executors before starting.
        """
        self.workers = [AsyncWorker(f"worker-{i}") for i in range(self.num_workers)]
        return self.workers
    
    async def start(self):
        """Start all workers."""
        if not self.workers:
            self.create_workers()
        
        for worker in self.workers:
            task = asyncio.create_task(worker.start())
            self.tasks.append(task)
        
        # Brief sleep to ensure tasks are scheduled and started
        await asyncio.sleep(0.1)
        
        # Verify at least one task is running
        if self.tasks:
            # Check if any task is done (which would indicate an immediate failure)
            done_tasks = [t for t in self.tasks if t.done()]
            if done_tasks:
                # Log but don't fail - some workers might fail while others succeed
                logger.warning(f"[WORKER_POOL] {len(done_tasks)} worker task(s) completed immediately (may indicate startup issue)")
        
        logger.info(f"[WORKER_POOL] Started {self.num_workers} workers")
    
    async def stop(self):
        """Stop all workers."""
        logger.info("[WORKER_POOL] Stopping all workers")
        
        for worker in self.workers:
            worker.stop()
        
        for task in self.tasks:
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass
        
        logger.info("[WORKER_POOL] All workers stopped")


# Global pool instance
_worker_pool: Optional[WorkerPool] = None

def get_worker_pool() -> WorkerPool:
    """Get or create global worker pool."""
    global _worker_pool
    if _worker_pool is None:
        _worker_pool = WorkerPool(num_workers=3)
    return _worker_pool
