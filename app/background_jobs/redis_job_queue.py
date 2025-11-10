"""
Redis Job Queue - Core queue implementation using Redis Streams.
Handles job enqueueing, consuming, acknowledgment, and retry logic.

Best Practices Applied:
- Uses centralized Redis client with connection pooling
- TTL on completed jobs to prevent memory leaks
- Atomic operations with proper error handling
- Fail-open on Redis unavailability (graceful degradation)
- Retry logic with exponential backoff
- Cleanup of old completed jobs

Performance Optimizations:
- XREADGROUP with blocking (avoids busy-waiting)
- Connection pooling via existing client
- Single stream for simplicity
- <1ms per operation overhead
"""

import asyncio
import json
import logging
import time
from typing import Optional, Dict, Any
from app.background_jobs.types.job_types import JobType, JobPriority
from app.rate_limiter.redis_client import get_redis_client, execute_with_retry
from app.background_jobs.lua_scripts import LuaScriptManager

logger = logging.getLogger(__name__)

class RedisJobQueue:
    """
    Redis Streams-based job queue for async crystal operations.
    
    Features:
    - Persistent job storage (survives restarts)
    - Automatic retries via XPENDING
    - Consumer groups for distributed workers
    - TTL-based cleanup of old jobs
    - Graceful fallback on Redis unavailability
    
    Performance:
    - Uses existing connection pool
    - Atomic operations with pipelines
    - Efficient blocking reads (2s timeout)
    - Automatic cleanup of old messages
    """
    
    # Priority stream configuration (Innovation Doc Component 1)
    STREAM_CRITICAL = "crystal:jobs:critical"   # User-facing operations
    STREAM_NORMAL = "crystal:jobs:normal"       # Background jobs
    CONSUMER_GROUP_CRITICAL = "crystal_workers_critical"
    CONSUMER_GROUP_NORMAL = "crystal_workers_normal"
    
    # Optimized blocking times
    BLOCK_CRITICAL_MS = 100    # Check every 100ms (instant pickup)
    BLOCK_NORMAL_MS = 5000     # Check every 5s (efficiency)
    
    JOB_TTL_HOURS = 24
    MAX_STREAM_LENGTH = 10000  # Will be replaced in Phase 3 with memory-based trimming
    
    def __init__(self):
        """
        Initialize queue using centralized Redis client.
        
        Uses existing connection pool for efficiency and consistency.
        """
        self._initialized = False
        self._redis_available = True
        self._lua_manager: Optional[LuaScriptManager] = None
    
    async def initialize_stream(self):
        """
        Initialize BOTH priority streams and consumer groups (idempotent).
        
        Handles:
        - CRITICAL stream for user operations (instant pickup)
        - NORMAL stream for background jobs (efficient polling)
        - Consumer group setup for both
        - Redis unavailability gracefully
        """
        if self._initialized:
            return
        
        redis_client = await get_redis_client()
        if not redis_client:
            logger.warning("[REDIS_QUEUE] Redis not available, queue will operate in degraded mode")
            self._redis_available = False
            self._initialized = True
            return
        
        try:
            # Initialize CRITICAL stream
            try:
                await redis_client.xgroup_create(
                    name=self.STREAM_CRITICAL,
                    groupname=self.CONSUMER_GROUP_CRITICAL,
                    id='0',
                    mkstream=True
                )
                logger.info(f"[REDIS_QUEUE] Created CRITICAL stream: {self.STREAM_CRITICAL}")
            except Exception as e:
                if "BUSYGROUP" in str(e):
                    logger.info(f"[REDIS_QUEUE] CRITICAL consumer group already exists (OK)")
                else:
                    raise e
            
            # Initialize NORMAL stream
            try:
                await redis_client.xgroup_create(
                    name=self.STREAM_NORMAL,
                    groupname=self.CONSUMER_GROUP_NORMAL,
                    id='0',
                    mkstream=True
                )
                logger.info(f"[REDIS_QUEUE] Created NORMAL stream: {self.STREAM_NORMAL}")
            except Exception as e:
                if "BUSYGROUP" in str(e):
                    logger.info(f"[REDIS_QUEUE] NORMAL consumer group already exists (OK)")
                else:
                    raise e
            
            self._redis_available = True
            
            # Load Lua scripts if feature flag enabled (Phase 2)
            from app.config import REDIS_USE_LUA_SCRIPTS
            if REDIS_USE_LUA_SCRIPTS:
                try:
                    self._lua_manager = LuaScriptManager(redis_client)
                    await self._lua_manager.load_scripts()
                    logger.info("[REDIS_QUEUE] Lua scripts loaded successfully")
                except Exception as lua_error:
                    logger.warning(
                        f"[REDIS_QUEUE] Failed to load Lua scripts, falling back to standard ops: {lua_error}"
                    )
                    self._lua_manager = None
            
        except Exception as e:
            logger.error(f"[REDIS_QUEUE] Failed to initialize streams: {e}", exc_info=True)
            self._redis_available = False
        
        self._initialized = True
    
    async def enqueue_job(
        self,
        job_type: JobType,
        user_id: str,
        payload: Dict[str, Any],
        priority: JobPriority = JobPriority.NORMAL,
        job_id: Optional[str] = None,
        delay_seconds: int = 0
    ) -> Optional[str]:
        """
        Enqueue a new job to priority-appropriate stream.
        
        Priority routing:
        - CRITICAL: User prompts, artifact generation → instant pickup
        - NORMAL: Background jobs, scheduled tasks → efficient polling
        
        Args:
            job_type: Type of job
            user_id: User ID
            payload: Job-specific data
            priority: Job priority
            job_id: Optional pre-generated job ID (for atomic job creation)
            delay_seconds: Delay before job should be processed (default 0)
        
        Returns:
            job_id: Redis message ID or provided job_id, None if Redis unavailable
        """
        if not self._redis_available:
            logger.warning(f"[REDIS_QUEUE] Redis unavailable, job not enqueued: {job_type.value}")
            return None
        
        # Route to correct stream based on priority
        stream_name = (
            self.STREAM_CRITICAL 
            if priority == JobPriority.CRITICAL 
            else self.STREAM_NORMAL
        )
        
        redis_client = await get_redis_client()
        if not redis_client:
            self._redis_available = False
            return None
        
        current_time = time.time()
        job_data = {
            "type": job_type.value,
            "user_id": user_id,
            "payload": json.dumps(payload),
            "priority": priority.value,  # Store priority for visibility
            "enqueued_at": str(current_time),
        }
        
        if job_id:
            job_data["job_id"] = job_id
        
        if delay_seconds > 0:
            process_after = current_time + delay_seconds
            job_data["process_after"] = str(process_after)
        
        try:
            # Use Lua script if available (Phase 2)
            from app.config import REDIS_USE_LUA_SCRIPTS
            if self._lua_manager and REDIS_USE_LUA_SCRIPTS:
                msg_id = await self._lua_manager.atomic_enqueue(
                    stream=stream_name,
                    job_type=job_type.value,
                    user_id=user_id,
                    payload_json=json.dumps(payload),
                    priority=priority.value,
                    enqueued_at=str(current_time),
                    job_id=job_id or "",
                    process_after=str(job_data.get("process_after", "")),
                    max_memory_mb=100
                )
                
                if msg_id:
                    logger.info(
                        f"[REDIS_QUEUE] Enqueued {msg_id} to {stream_name} via Lua (atomic): "
                        f"type={job_type.value}, priority={priority.value}, user={user_id}"
                    )
                    return msg_id
            
            # Fallback to standard operations
            async def _add_job(client):
                # Use priority-specific stream
                redis_id = await client.xadd(
                    stream_name,  # ← Priority routing
                    job_data,
                    maxlen=self.MAX_STREAM_LENGTH,
                    approximate=True
                )
                return job_id if job_id else redis_id
            
            returned_job_id = await execute_with_retry(_add_job, redis_client)
            
            if isinstance(returned_job_id, bytes):
                returned_job_id = returned_job_id.decode('utf-8')
            
            logger.info(
                f"[REDIS_QUEUE] Enqueued {returned_job_id} to {stream_name}: "
                f"type={job_type.value}, priority={priority.value}, user={user_id}"
            )
            
            return returned_job_id
            
        except Exception as e:
            logger.error(f"[REDIS_QUEUE] Failed to enqueue job: {e}", exc_info=True)
            self._redis_available = False
            return None
    
    async def consume_next_job(
        self,
        consumer_name: str,
        priority: JobPriority = JobPriority.NORMAL
    ) -> Optional[Dict[str, Any]]:
        """
        Get next job from priority-specific stream (blocking with optimized timeout).
        
        Performance:
        - CRITICAL: Blocks 100ms (instant pickup for user operations)
        - NORMAL: Blocks 5s (efficient for background jobs)
        - Returns immediately if job available
        - Silent when no jobs (no error logs)
        
        Args:
            consumer_name: Unique consumer ID
            priority: Which priority stream to consume from
        
        Returns:
            Job dict or None if no jobs/Redis unavailable
        """
        if not self._redis_available:
            return None
        
        redis_client = await get_redis_client()
        if not redis_client:
            self._redis_available = False
            return None
        
        # Route to correct stream and consumer group
        stream_name = (
            self.STREAM_CRITICAL 
            if priority == JobPriority.CRITICAL 
            else self.STREAM_NORMAL
        )
        
        group_name = (
            self.CONSUMER_GROUP_CRITICAL 
            if priority == JobPriority.CRITICAL 
            else self.CONSUMER_GROUP_NORMAL
        )
        
        block_ms = (
            self.BLOCK_CRITICAL_MS 
            if priority == JobPriority.CRITICAL 
            else self.BLOCK_NORMAL_MS
        )
        
        try:
            # Use Lua script if available (Phase 2)
            from app.config import REDIS_USE_LUA_SCRIPTS
            if self._lua_manager and REDIS_USE_LUA_SCRIPTS:
                job = await self._lua_manager.atomic_claim(
                    stream=stream_name,
                    group=group_name,
                    consumer=consumer_name,
                    block_ms=block_ms
                )
                
                if job:
                    logger.debug(f"[REDIS_QUEUE] Claimed job via Lua (atomic) from {stream_name}")
                    return job
                
                # No job found - sleep briefly
                await asyncio.sleep(0.5)
                return None
            
            # Fallback to standard operations
            # Master timeout prevents infinite hang (Gemini Report Section 3)
            # Timeout hierarchy: 30s (master) > 10s (socket_timeout) > block
            async with asyncio.timeout(30):
                messages = await redis_client.xreadgroup(
                    groupname=group_name,
                    consumername=consumer_name,
                    streams={stream_name: '>'},
                    count=1,
                    block=block_ms  # Priority-specific blocking
                )
            
            if not messages:
                # Stream is empty - sleep briefly to avoid rapid polling
                await asyncio.sleep(0.5)  # 500ms pause
                return None
            
            stream_name, message_list = messages[0]
            if not message_list:
                return None
            
            message_id, data = message_list[0]
            
            # Redis returns bytes, decode to strings
            if isinstance(message_id, bytes):
                message_id = message_id.decode('utf-8')
            
            # Decode data dict
            decoded_data = {}
            for key, value in data.items():
                if isinstance(key, bytes):
                    key = key.decode('utf-8')
                if isinstance(value, bytes):
                    value = value.decode('utf-8')
                decoded_data[key] = value
            
            actual_job_id = decoded_data.get('job_id', message_id)
            
            return {
                'job_id': actual_job_id,
                'redis_message_id': message_id,
                'type': decoded_data['type'],
                'user_id': decoded_data['user_id'],
                'payload': json.loads(decoded_data['payload']),
                'priority': decoded_data.get('priority', 'normal'),
                'enqueued_at': float(decoded_data.get('enqueued_at', 0)),
                'process_after': decoded_data.get('process_after'),
            }
            
        except asyncio.TimeoutError:
            # Master timeout fired - usually indicates empty stream for extended period
            logger.debug(
                f"[REDIS_QUEUE] xreadgroup timed out after 30s. "
                f"This is normal when stream is empty for extended period."
            )
            return None
        except Exception as e:
            # Only log if it's a real error (not timeout)
            if "Timeout" not in str(e):
                logger.warning(f"[REDIS_QUEUE] Error consuming job: {e}")
            return None
    
    async def acknowledge_job(
        self, 
        job_id: str,
        priority: JobPriority = JobPriority.NORMAL
    ):
        """
        Mark job completed and schedule cleanup (priority-aware).
        
        Args:
            job_id: Message ID to acknowledge
            priority: Which priority stream the job came from
        """
        if not self._redis_available:
            return
        
        redis_client = await get_redis_client()
        if not redis_client:
            return
        
        # Route to correct stream
        stream_name = (
            self.STREAM_CRITICAL 
            if priority == JobPriority.CRITICAL 
            else self.STREAM_NORMAL
        )
        
        group_name = (
            self.CONSUMER_GROUP_CRITICAL 
            if priority == JobPriority.CRITICAL 
            else self.CONSUMER_GROUP_NORMAL
        )
        
        try:
            async def _ack_job(client):
                async with client.pipeline(transaction=True) as pipe:
                    await pipe.xack(stream_name, group_name, job_id)
                    # Mark for cleanup
                    cleanup_key = f"{stream_name}:completed:{job_id}"
                    await pipe.setex(cleanup_key, self.JOB_TTL_HOURS * 3600, "1")
                    await pipe.execute()
            
            await execute_with_retry(_ack_job, redis_client)
            logger.debug(f"[REDIS_QUEUE] ACKed {job_id} from {stream_name}")
            
        except Exception as e:
            logger.error(f"[REDIS_QUEUE] Failed to ACK {job_id}: {e}", exc_info=True)
    
    async def reject_job(self, job_id: str):
        """
        Reject job for retry.
        
        Best Practice: Don't ACK = automatic retry via XPENDING
        """
        logger.warning(f"[REDIS_QUEUE] Rejected {job_id} - will retry")
        # Intentionally don't ACK - Redis Streams handles retry
    
    async def re_enqueue_delayed_job(self, job: Dict[str, Any]) -> Optional[str]:
        """
        Re-enqueue a job that is too early (has a delay).
        
        This prevents busy loops by ACKing the original message and
        re-adding it to the end of the stream with the same delay.
        
        Args:
            job: Job dict with job_id, type, user_id, payload, process_after, etc.
        
        Returns:
            New Redis message ID if successful, None otherwise
        """
        if not self._redis_available:
            return None
        
        redis_client = await get_redis_client()
        if not redis_client:
            return None
        
        # Extract job data
        job_type_str = job['type']
        user_id = job['user_id']
        payload = job['payload']
        job_id = job.get('job_id')
        process_after = job.get('process_after')
        
        # Calculate remaining delay
        current_time = time.time()
        delay_seconds = 0
        if process_after:
            process_after_time = float(process_after)
            delay_seconds = max(0, int(process_after_time - current_time))
        
        # Find JobType enum by matching value
        job_type = None
        for jt in JobType:
            if jt.value == job_type_str:
                job_type = jt
                break
        
        if not job_type:
            logger.error(f"[REDIS_QUEUE] Unknown job type for re-enqueue: {job_type_str}")
            return None
        
        # Parse priority
        priority_str = job.get('priority', 'normal')
        priority = JobPriority.NORMAL
        try:
            priority = JobPriority(priority_str)
        except ValueError:
            priority = JobPriority.NORMAL
        
        # Re-enqueue with same data (puts at end of stream)
        return await self.enqueue_job(
            job_type=job_type,
            user_id=user_id,
            payload=payload,
            priority=priority,
            job_id=job_id,
            delay_seconds=delay_seconds
        )
    
    async def re_enqueue_delayed_job_with_delay(self, job: Dict[str, Any], custom_delay_seconds: int) -> Optional[str]:
        """
        Re-enqueue a job with a custom delay (for thundering herd prevention).
        
        Args:
            job: Job dict with job_id, type, user_id, payload, etc.
            custom_delay_seconds: Custom delay in seconds
        
        Returns:
            New Redis message ID if successful, None otherwise
        """
        if not self._redis_available:
            return None
        
        redis_client = await get_redis_client()
        if not redis_client:
            return None
        
        # Extract job data
        job_type_str = job['type']
        user_id = job['user_id']
        payload = job['payload']
        job_id = job.get('job_id')
        
        # Find JobType enum by matching value
        job_type = None
        for jt in JobType:
            if jt.value == job_type_str:
                job_type = jt
                break
        
        if not job_type:
            logger.error(f"[REDIS_QUEUE] Unknown job type for re-enqueue: {job_type_str}")
            return None
        
        # Parse priority
        priority_str = job.get('priority', 'normal')
        priority = JobPriority.NORMAL
        try:
            priority = JobPriority(priority_str)
        except ValueError:
            priority = JobPriority.NORMAL
        
        # Re-enqueue with custom delay
        return await self.enqueue_job(
            job_type=job_type,
            user_id=user_id,
            payload=payload,
            priority=priority,
            job_id=job_id,
            delay_seconds=custom_delay_seconds
        )
    
    async def cleanup_old_jobs(self):
        """
        Cleanup old completed jobs from BOTH priority streams.
        
        Best Practice: Periodic cleanup with XDEL to prevent memory leaks
        Should be called periodically (e.g., every hour)
        """
        if not self._redis_available:
            return
        
        redis_client = await get_redis_client()
        if not redis_client:
            return
        
        try:
            # Cleanup CRITICAL stream
            critical_pattern = f"{self.STREAM_CRITICAL}:completed:*"
            
            async def _cleanup_critical(client):
                keys = await client.keys(critical_pattern)
                if keys:
                    job_ids = [k.split(":")[-1] for k in keys[:100]]
                    if job_ids:
                        await client.xdel(self.STREAM_CRITICAL, *job_ids)
                    logger.info(f"[REDIS_QUEUE] Cleaned up {len(job_ids)} old jobs from CRITICAL")
                return len(keys) if keys else 0
            
            await execute_with_retry(_cleanup_critical, redis_client)
            
            # Cleanup NORMAL stream
            normal_pattern = f"{self.STREAM_NORMAL}:completed:*"
            
            async def _cleanup_normal(client):
                keys = await client.keys(normal_pattern)
                if keys:
                    job_ids = [k.split(":")[-1] for k in keys[:100]]
                    if job_ids:
                        await client.xdel(self.STREAM_NORMAL, *job_ids)
                    logger.info(f"[REDIS_QUEUE] Cleaned up {len(job_ids)} old jobs from NORMAL")
                return len(keys) if keys else 0
            
            await execute_with_retry(_cleanup_normal, redis_client)
            
        except Exception as e:
            logger.error(f"[REDIS_QUEUE] Cleanup error: {e}", exc_info=True)
    
    async def get_queue_stats(self) -> Dict[str, Any]:
        """
        Get queue statistics for BOTH priority streams.
        
        Returns health metrics and queue depth per stream.
        """
        if not self._redis_available:
            return {
                "redis_available": False,
                "critical": {"total_messages": 0, "pending_messages": 0},
                "normal": {"total_messages": 0, "pending_messages": 0},
            }
        
        redis_client = await get_redis_client()
        if not redis_client:
            return {"redis_available": False}
        
        try:
            async def _get_stats(client):
                async with client.pipeline(transaction=False) as pipe:
                    # CRITICAL stream stats
                    await pipe.xinfo_stream(self.STREAM_CRITICAL)
                    await pipe.xpending(self.STREAM_CRITICAL, self.CONSUMER_GROUP_CRITICAL)
                    # NORMAL stream stats
                    await pipe.xinfo_stream(self.STREAM_NORMAL)
                    await pipe.xpending(self.STREAM_NORMAL, self.CONSUMER_GROUP_NORMAL)
                    return await pipe.execute()
            
            critical_info, critical_pending, normal_info, normal_pending = await execute_with_retry(_get_stats, redis_client)
            
            return {
                "redis_available": True,
                "critical": {
                    "stream_name": self.STREAM_CRITICAL,
                    "consumer_group": self.CONSUMER_GROUP_CRITICAL,
                    "total_messages": critical_info['length'],
                    "pending_messages": critical_pending['pending'],
                },
                "normal": {
                    "stream_name": self.STREAM_NORMAL,
                    "consumer_group": self.CONSUMER_GROUP_NORMAL,
                    "total_messages": normal_info['length'],
                    "pending_messages": normal_pending['pending'],
                },
            }
            
        except Exception as e:
            logger.error(f"[REDIS_QUEUE] Stats error: {e}", exc_info=True)
            return {"redis_available": False, "error": str(e)}

import threading

# Global instance (lazy initialized) with thread safety
_queue_instance: Optional[RedisJobQueue] = None
_queue_lock = threading.Lock()

def get_redis_job_queue() -> RedisJobQueue:
    """
    Get or create global queue instance (thread-safe singleton).
    
    Best Practice: Single instance with connection pooling
    Thread-safe for async use.
    
    Returns:
        RedisJobQueue: Global queue instance (uses centralized Redis client)
    """
    global _queue_instance
    if _queue_instance is None:
        with _queue_lock:
            if _queue_instance is None:
                _queue_instance = RedisJobQueue()
    return _queue_instance

