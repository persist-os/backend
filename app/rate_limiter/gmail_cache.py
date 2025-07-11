"""
Gmail-specific Redis caching utilities for Cloud Run stateless operation.

Provides efficient caching of Gmail data during processing to avoid redundant API calls
within the same processing session while maintaining Cloud Run's stateless architecture.
"""

import json
import time
import logging
from typing import Dict, Any, Optional
from .redis_client import get_redis_client, execute_with_retry

logger = logging.getLogger(__name__)

# Cache configuration
GMAIL_CACHE_TTL = 300  # 5 minutes TTL
GMAIL_CACHE_PREFIX = "gmail_refresh"


async def get_cached_gmail_data(user_id: str) -> Optional[Dict[str, Any]]:
    """Get cached Gmail data for a user from Redis if still valid."""
    cache_key = f"{GMAIL_CACHE_PREFIX}:{user_id}"
    
    async def _get_operation(client):
        cached_json = await client.get(cache_key)
        if not cached_json:
            return None
            
        try:
            cache_entry = json.loads(cached_json)
            # Check if cache is still valid
            if time.time() - cache_entry.get("timestamp", 0) > GMAIL_CACHE_TTL:
                # Cache expired, remove it
                await client.delete(cache_key)
                logger.info(f"[GMAIL CACHE] Expired cache for user {user_id}")
                return None
                
            logger.info(f"[GMAIL CACHE HIT] Using cached Gmail data for user {user_id}")
            return cache_entry["data"]
        except (json.JSONDecodeError, KeyError) as e:
            logger.warning(f"[GMAIL CACHE] Invalid cache data for user {user_id}: {e}")
            await client.delete(cache_key)  # Clean up corrupted cache
            return None
    
    try:
        result = await execute_with_retry(_get_operation)
        return result
    except Exception as e:
        logger.warning(f"[GMAIL CACHE] Failed to get cached data for user {user_id}: {e}")
        return None


async def cache_gmail_data(user_id: str, data: Dict[str, Any]) -> None:
    """Cache Gmail data for a user in Redis."""
    cache_key = f"{GMAIL_CACHE_PREFIX}:{user_id}"
    
    async def _set_operation(client):
        cache_entry = {
            "data": data,
            "timestamp": time.time()
        }
        
        # Store with TTL to prevent memory leaks
        cache_json = json.dumps(cache_entry, default=str)  # default=str handles datetime objects
        await client.setex(cache_key, GMAIL_CACHE_TTL, cache_json)
        logger.info(f"[GMAIL CACHE SET] Cached Gmail data for user {user_id} (TTL: {GMAIL_CACHE_TTL}s)")
        return True
    
    try:
        await execute_with_retry(_set_operation)
    except Exception as e:
        logger.warning(f"[GMAIL CACHE] Failed to cache data for user {user_id}: {e}")


async def clear_gmail_cache(user_id: str) -> None:
    """Clear cached Gmail data for a user from Redis."""
    cache_key = f"{GMAIL_CACHE_PREFIX}:{user_id}"
    
    async def _delete_operation(client):
        result = await client.delete(cache_key)
        if result:
            logger.info(f"[GMAIL CACHE CLEAR] Cleared Gmail cache for user {user_id}")
        return result
    
    try:
        await execute_with_retry(_delete_operation)
    except Exception as e:
        logger.warning(f"[GMAIL CACHE] Failed to clear cache for user {user_id}: {e}")


async def get_cache_metrics() -> Dict[str, Any]:
    """Get Gmail cache metrics for monitoring."""
    try:
        redis_client = await get_redis_client()
        if not redis_client:
            return {"redis_available": False, "cache_keys": 0}
        
        async def _get_cache_stats(client):
            # Count gmail refresh cache keys
            cache_pattern = f"{GMAIL_CACHE_PREFIX}:*"
            keys = await client.keys(cache_pattern)
            return len(keys)
        
        cache_count = await execute_with_retry(_get_cache_stats, redis_client, max_retries=1)
        return {
            "redis_available": True,
            "cache_keys": cache_count or 0,
            "cache_ttl_seconds": GMAIL_CACHE_TTL
        }
    except Exception as e:
        logger.warning(f"Failed to get Gmail cache stats: {e}")
        return {"redis_available": False, "cache_keys": 0, "error": str(e)} 