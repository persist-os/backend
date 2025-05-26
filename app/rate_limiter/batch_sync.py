"""
Batch sync worker for Redis ➜ Convex usage durability.
- Periodically reads all Redis usage counters
- Writes deltas to Convex
- Resets Redis counters only after successful write
- Logs all actions and errors
- Can be started as a background task from middleware or FastAPI startup
"""
import asyncio
import logging
import time
from typing import Dict
import redis.asyncio as redis
from app.rate_limiter.convex_strategy import batch_write_usage_to_convex
from app.config import REDIS_ENABLED

logger = logging.getLogger("batch_sync")

BATCH_SYNC_INTERVAL = 60  # seconds
USAGE_COUNTER_PREFIX = "ratelimit:"

async def batch_sync_once(redis_client):
    """
    Perform a single batch sync: read usage, write to Convex, reset Redis, release lock.
    For use in tests or manual batch runs.
    """
    LOCK_KEY = "batch_sync_lock"
    LOCK_TTL = BATCH_SYNC_INTERVAL + 10  # seconds
    import uuid
    lock_id = str(uuid.uuid4())
    # Acquire lock
    have_lock = False
    try:
        have_lock = await redis_client.set(LOCK_KEY, lock_id, nx=True, ex=LOCK_TTL)
    except Exception:
        have_lock = False
    if not have_lock:
        return False  # Could not acquire lock
    usage = await get_all_usage(redis_client)
    if usage:
        from app.rate_limiter.convex_strategy import batch_write_usage_to_convex
        failed_keys = []
        try:
            failed_keys = await batch_write_usage_to_convex(usage, return_failed_keys=True)
        except TypeError:
            await batch_write_usage_to_convex(usage)
            failed_keys = []
        successful_keys = [k for k in usage.keys() if k not in failed_keys]
        if successful_keys:
            await reset_usage(redis_client, successful_keys)
    # Release lock
    try:
        lock_val = await redis_client.get(LOCK_KEY)
        if lock_val and lock_val.decode() == lock_id:
            await redis_client.delete(LOCK_KEY)
    except Exception:
        pass
    return True

async def get_all_usage(redis_client: redis.Redis) -> Dict[str, int]:
    """
    Scan all Redis keys with usage prefix and return {key: count}, parallelizing zcard calls for scalability.
    """
    usage = {}
    cursor = 0
    while True:
        cursor, keys = await redis_client.scan(cursor=cursor, match=f"{USAGE_COUNTER_PREFIX}*", count=100)
        if keys:
            # Parallelize zcard calls
            async def get_count(key):
                count = await redis_client.zcard(key)
                return (key.decode() if isinstance(key, bytes) else key, count)
            results = await asyncio.gather(*(get_count(key) for key in keys))
            usage.update(dict(results))
        if cursor == 0:
            break
    return usage

async def reset_usage(redis_client: redis.Redis, keys: list):
    """
    Reset usage counters for the given keys.
    """
    for key in keys:
        await redis_client.delete(key)

async def batch_sync_worker(redis_client: redis.Redis, shutdown_event: asyncio.Event = None):
    """
    Background worker to sync Redis usage to Convex and reset counters. Uses a Redis lock to avoid double batch sync if multiple workers are running.
    """
    logger.info("Starting batch sync worker for Redis ➜ Convex usage durability.")
    LOCK_KEY = "batch_sync_lock"
    LOCK_TTL = BATCH_SYNC_INTERVAL + 10  # seconds
    import uuid
    lock_id = str(uuid.uuid4())
    import aioredis
    while True:
        try:
            # Acquire lock (simple advisory lock)
            have_lock = False
            try:
                have_lock = await redis_client.set(LOCK_KEY, lock_id, nx=True, ex=LOCK_TTL)
            except Exception as lock_e:
                logger.warning(f"Could not acquire batch sync lock: {lock_e}")
            if not have_lock:
                logger.info("Another batch sync worker is running. Skipping this round.")
            else:
                usage = await get_all_usage(redis_client)
                if usage:
                    # Write batch to Convex, track failed keys
                    from app.rate_limiter.convex_strategy import batch_write_usage_to_convex
                    failed_keys = []
                    try:
                        failed_keys = await batch_write_usage_to_convex(usage, return_failed_keys=True)
                    except TypeError:
                        # Backward compatibility: if batch_write_usage_to_convex doesn't support return_failed_keys
                        await batch_write_usage_to_convex(usage)
                        failed_keys = []
                    successful_keys = [k for k in usage.keys() if k not in failed_keys]
                    if successful_keys:
                        await reset_usage(redis_client, successful_keys)
                        logger.info(f"Batch sync: Wrote {len(successful_keys)} user usage counters to Convex and reset Redis.")
                    if failed_keys:
                        logger.warning(f"Failed to write usage for keys: {failed_keys}")
                else:
                    logger.debug("Batch sync: No usage counters found in Redis.")
                # Release lock
                try:
                    lock_val = await redis_client.get(LOCK_KEY)
                    if lock_val and lock_val.decode() == lock_id:
                        await redis_client.delete(LOCK_KEY)
                except Exception as unlock_e:
                    logger.warning(f"Could not release batch sync lock: {unlock_e}")
        except Exception as e:
            logger.error(f"Batch sync error: {e}")
        # Wait for next interval or shutdown
        try:
            if shutdown_event:
                await asyncio.wait_for(shutdown_event.wait(), timeout=BATCH_SYNC_INTERVAL)
                if shutdown_event.is_set():
                    logger.info("Batch sync worker shutting down.")
                    break
            else:
                await asyncio.sleep(BATCH_SYNC_INTERVAL)
        except asyncio.TimeoutError:
            continue
