"""
Async Worker Pool - Manages workers that consume and execute jobs.

Simple, production-ready worker pool that:
- Consumes jobs from Redis queue
- Uses existing distributed lock manager
- Executes jobs with registered async handlers
- Handles errors gracefully
- No over-engineering
"""

import asyncio
import logging
from typing import Dict, Any, Callable, Optional
from datetime import datetime

from app.background_jobs.redis_job_queue import get_redis_job_queue
from app.background_jobs.types.job_types import JobType, JobStatus
from app.agents.shared_services.distributed_lock_manager import get_distributed_lock_manager
from app.convex_toolkit.api import background_jobs_convex

logger = logging.getLogger(__name__)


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
        
        while self.running:
            try:
                job = await self.queue.consume_next_job(self.worker_id)
                
                if job:
                    await self._execute_job(job)
                    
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
        
        logger.info(f"[WORKER-{self.worker_id}] Executing {job_type} job {job_id}")
        start_time = datetime.now()
        
        # Update status: running (with retry for missing records)
        update_success = False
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
                    logger.warning(
                        f"[WORKER-{self.worker_id}] Failed to update job status (attempt {attempt + 1}): "
                        f"{response.get('message', 'Unknown error')}"
                    )
                    if attempt < 2:
                        await asyncio.sleep(0.5 * (attempt + 1))  # 0.5s, 1s backoff
            except Exception as e:
                logger.warning(
                    f"[WORKER-{self.worker_id}] Exception updating job status (attempt {attempt + 1}): {e}"
                )
                if attempt < 2:
                    await asyncio.sleep(0.5 * (attempt + 1))
        
        if not update_success:
            logger.error(
                f"[WORKER-{self.worker_id}] Could not update job status after 3 attempts, "
                f"continuing with execution anyway"
            )
        
        try:
            # Check if executor exists
            executor = self.executors.get(job_type)
            if not executor:
                raise ValueError(f"No executor registered for job type: {job_type}")
            
            # Acquire distributed lock for this user's operations
            lock_key = f"job:{job_type}:{user_id}"
            
            async with self.lock_manager.lock(lock_key, timeout_seconds=300):
                # Execute async function directly (efficient for I/O-bound work)
                result = await executor(user_id, payload)
            
            duration = (datetime.now() - start_time).total_seconds()
            
            # Update status: completed
            await background_jobs_convex.update_job_status(
                job_id=job_id,
                status=JobStatus.COMPLETED.value,
                result={**result, "duration_seconds": duration}
            )
            
            # ACK to Redis (use redis_message_id for acknowledgment)
            await self.queue.acknowledge_job(redis_message_id)
            
            # Run post-execution hook if registered (with distributed lock)
            hook = self.hooks.get(job_type)
            if hook:
                # Acquire lock for post-hook to prevent concurrent execution
                # This prevents race conditions where multiple jobs complete simultaneously
                # and trigger duplicate cascade operations (e.g., MAB decisions)
                hook_lock_key = f"post_hook:{job_type}:{user_id}"
                
                try:
                    # Try to acquire lock with 5s timeout
                    async with self.lock_manager.lock(hook_lock_key, timeout_seconds=5):
                        await hook(user_id, result)
                        
                except asyncio.TimeoutError:
                    # Lock acquisition timed out - another hook is running
                    logger.info(
                        f"[WORKER-{self.worker_id}] Post-hook already running for "
                        f"{job_type}/{user_id}, skipping (prevents duplicate cascade)"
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
            
            # Update status: failed
            try:
                await background_jobs_convex.update_job_status(
                    job_id=job_id,
                    status=JobStatus.FAILED.value,
                    error=str(e)
                )
            except Exception as update_error:
                logger.error(
                    f"[WORKER-{self.worker_id}] Failed to update error status: {update_error}",
                    exc_info=True
                )
            
            # Reject job (will retry via Redis XPENDING) - use redis_message_id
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

