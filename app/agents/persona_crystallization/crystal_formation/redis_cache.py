"""
Redis Cache for Crystal Formation System

Reduces Convex queries by caching frequently accessed data:
- Shard counts per user
- MAB thresholds per user  
- Formation eligibility status
- Crystal counts per user
"""

import logging
import json
import time
from typing import Dict, Any, Optional, Tuple, List
from app.rate_limiter.redis_client import get_redis_client, execute_with_retry

logger = logging.getLogger(__name__)

# Cache TTL constants (in seconds)
SHARD_COUNT_TTL = 300  # 5 minutes - shard counts change frequently
MAB_THRESHOLD_TTL = 1800  # 30 minutes - MAB thresholds change less frequently
ELIGIBILITY_TTL = 600  # 10 minutes - eligibility status
CRYSTAL_COUNT_TTL = 900  # 15 minutes - crystal counts

# Redis key prefixes
SHARD_COUNT_PREFIX = "formation:shard_count"
MAB_THRESHOLD_PREFIX = "formation:mab_threshold"
ELIGIBILITY_PREFIX = "formation:eligibility"
CRYSTAL_COUNT_PREFIX = "formation:crystal_count"


async def get_cached_shard_count(user_id: str) -> Optional[int]:
    """
    Get cached shard count for user.
    
    Args:
        user_id: User ID
        
    Returns:
        Cached shard count or None if not cached/expired
    """
    try:
        redis_client = await get_redis_client()
        if not redis_client:
            return None
            
        key = f"{SHARD_COUNT_PREFIX}:{user_id}"
        
        async def _get_operation(client):
            cached_data = await client.get(key)
            if cached_data:
                data = json.loads(cached_data)
                # Check if cache is still valid
                if time.time() - data.get("timestamp", 0) < SHARD_COUNT_TTL:
                    logger.debug(f"[REDIS_CACHE] Hit shard count cache for user {user_id}: {data['count']}")
                    return data["count"]
            return None
            
        return await execute_with_retry(_get_operation, redis_client)
        
    except Exception as e:
        logger.warning(f"[REDIS_CACHE] Error getting cached shard count for {user_id}: {e}")
        return None


async def atomic_increment_shard_count(user_id: str, increment: int) -> Optional[int]:
    """
    Atomically increment shard count in cache using Redis INCRBY.
    
    Args:
        user_id: User ID
        increment: Number to add to current count
        
    Returns:
        New total count or None if operation failed
    """
    try:
        redis_client = await get_redis_client()
        if not redis_client:
            return None
            
        key = f"{SHARD_COUNT_PREFIX}:{user_id}"
        
        async def _increment_operation(client):
            # First, try to get existing count
            existing_data = await client.get(key)
            
            if existing_data:
                try:
                    data = json.loads(existing_data)
                    current_count = data.get("count", 0)
                except (json.JSONDecodeError, KeyError):
                    current_count = 0
            else:
                current_count = 0
            
            # Calculate new count
            new_count = current_count + increment
            
            # Store new count with timestamp
            timestamp_data = {
                "count": new_count,
                "timestamp": time.time()
            }
            await client.setex(key, SHARD_COUNT_TTL, json.dumps(timestamp_data))
            
            logger.debug(f"[REDIS_CACHE] Atomically incremented shard count for user {user_id}: {current_count} + {increment} = {new_count}")
            return new_count
            
        return await execute_with_retry(_increment_operation, redis_client)
        
    except Exception as e:
        logger.warning(f"[REDIS_CACHE] Error atomically incrementing shard count for {user_id}: {e}")
        return None


async def atomic_set_shard_count(user_id: str, count: int) -> bool:
    """
    Atomically set shard count in cache.
    
    Args:
        user_id: User ID
        count: Shard count to set
        
    Returns:
        True if successfully cached, False otherwise
    """
    try:
        redis_client = await get_redis_client()
        if not redis_client:
            return False
            
        key = f"{SHARD_COUNT_PREFIX}:{user_id}"
        
        async def _set_operation(client):
            data = {
                "count": count,
                "timestamp": time.time()
            }
            await client.setex(key, SHARD_COUNT_TTL, json.dumps(data))
            logger.debug(f"[REDIS_CACHE] Atomically set shard count for user {user_id}: {count}")
            return True
            
        return await execute_with_retry(_set_operation, redis_client) or False
        
    except Exception as e:
        logger.warning(f"[REDIS_CACHE] Error atomically setting shard count for {user_id}: {e}")
        return False


async def cache_shard_count(user_id: str, count: int) -> bool:
    """
    Cache shard count for user.
    
    Args:
        user_id: User ID
        count: Shard count to cache
        
    Returns:
        True if successfully cached, False otherwise
    """
    try:
        redis_client = await get_redis_client()
        if not redis_client:
            return False
            
        key = f"{SHARD_COUNT_PREFIX}:{user_id}"
        
        async def _set_operation(client):
            data = {
                "count": count,
                "timestamp": time.time()
            }
            await client.setex(key, SHARD_COUNT_TTL, json.dumps(data))
            logger.debug(f"[REDIS_CACHE] Cached shard count for user {user_id}: {count}")
            return True
            
        return await execute_with_retry(_set_operation, redis_client) or False
        
    except Exception as e:
        logger.warning(f"[REDIS_CACHE] Error caching shard count for {user_id}: {e}")
        return False


async def get_cached_mab_threshold(user_id: str) -> Optional[Tuple[int, str]]:
    """
    Get cached MAB threshold for user.
    
    Args:
        user_id: User ID
        
    Returns:
        Tuple of (threshold, decision_id) or None if not cached/expired
    """
    try:
        redis_client = await get_redis_client()
        if not redis_client:
            return None
            
        key = f"{MAB_THRESHOLD_PREFIX}:{user_id}"
        
        async def _get_operation(client):
            cached_data = await client.get(key)
            if cached_data:
                data = json.loads(cached_data)
                # Check if cache is still valid
                if time.time() - data.get("timestamp", 0) < MAB_THRESHOLD_TTL:
                    logger.debug(f"[REDIS_CACHE] Hit MAB threshold cache for user {user_id}: {data['threshold']}")
                    return (data["threshold"], data["decision_id"])
            return None
            
        return await execute_with_retry(_get_operation, redis_client)
        
    except Exception as e:
        logger.warning(f"[REDIS_CACHE] Error getting cached MAB threshold for {user_id}: {e}")
        return None


async def cache_mab_threshold(user_id: str, threshold: int, decision_id: str) -> bool:
    """
    Cache MAB threshold for user.
    
    Args:
        user_id: User ID
        threshold: MAB threshold value
        decision_id: MAB decision ID
        
    Returns:
        True if successfully cached, False otherwise
    """
    try:
        redis_client = await get_redis_client()
        if not redis_client:
            return False
            
        key = f"{MAB_THRESHOLD_PREFIX}:{user_id}"
        
        async def _set_operation(client):
            data = {
                "threshold": threshold,
                "decision_id": decision_id,
                "timestamp": time.time()
            }
            await client.setex(key, MAB_THRESHOLD_TTL, json.dumps(data))
            logger.debug(f"[REDIS_CACHE] Cached MAB threshold for user {user_id}: {threshold}")
            return True
            
        return await execute_with_retry(_set_operation, redis_client) or False
        
    except Exception as e:
        logger.warning(f"[REDIS_CACHE] Error caching MAB threshold for {user_id}: {e}")
        return False


async def get_cached_eligibility(user_id: str) -> Optional[Dict[str, Any]]:
    """
    Get cached formation eligibility for user.
    
    Args:
        user_id: User ID
        
    Returns:
        Cached eligibility data or None if not cached/expired
    """
    try:
        redis_client = await get_redis_client()
        if not redis_client:
            return None
            
        key = f"{ELIGIBILITY_PREFIX}:{user_id}"
        
        async def _get_operation(client):
            cached_data = await client.get(key)
            if cached_data:
                data = json.loads(cached_data)
                # Check if cache is still valid
                if time.time() - data.get("timestamp", 0) < ELIGIBILITY_TTL:
                    logger.debug(f"[REDIS_CACHE] Hit eligibility cache for user {user_id}")
                    return data["eligibility"]
            return None
            
        return await execute_with_retry(_get_operation, redis_client)
        
    except Exception as e:
        logger.warning(f"[REDIS_CACHE] Error getting cached eligibility for {user_id}: {e}")
        return None


async def cache_eligibility(user_id: str, eligibility_data: Dict[str, Any]) -> bool:
    """
    Cache formation eligibility for user.
    
    Args:
        user_id: User ID
        eligibility_data: Eligibility data to cache
        
    Returns:
        True if successfully cached, False otherwise
    """
    try:
        redis_client = await get_redis_client()
        if not redis_client:
            return False
            
        key = f"{ELIGIBILITY_PREFIX}:{user_id}"
        
        async def _set_operation(client):
            data = {
                "eligibility": eligibility_data,
                "timestamp": time.time()
            }
            await client.setex(key, ELIGIBILITY_TTL, json.dumps(data))
            logger.debug(f"[REDIS_CACHE] Cached eligibility for user {user_id}")
            return True
            
        return await execute_with_retry(_set_operation, redis_client) or False
        
    except Exception as e:
        logger.warning(f"[REDIS_CACHE] Error caching eligibility for {user_id}: {e}")
        return False


async def invalidate_user_cache(user_id: str) -> bool:
    """
    Invalidate all cached data for a user (called after shard creation/formation).
    
    Args:
        user_id: User ID
        
    Returns:
        True if successfully invalidated, False otherwise
    """
    try:
        redis_client = await get_redis_client()
        if not redis_client:
            return False
            
        keys_to_delete = [
            f"{SHARD_COUNT_PREFIX}:{user_id}",
            f"{MAB_THRESHOLD_PREFIX}:{user_id}",
            f"{ELIGIBILITY_PREFIX}:{user_id}",
            f"{CRYSTAL_COUNT_PREFIX}:{user_id}"
        ]
        
        async def _delete_operation(client):
            deleted_count = await client.delete(*keys_to_delete)
            logger.debug(f"[REDIS_CACHE] Invalidated {deleted_count} cache entries for user {user_id}")
            return deleted_count > 0
            
        return await execute_with_retry(_delete_operation, redis_client) or False
        
    except Exception as e:
        logger.warning(f"[REDIS_CACHE] Error invalidating cache for {user_id}: {e}")
        return False


async def get_cached_crystal_count(user_id: str) -> Optional[int]:
    """
    Get cached crystal count for user.
    
    Args:
        user_id: User ID
        
    Returns:
        Cached crystal count or None if not cached/expired
    """
    try:
        redis_client = await get_redis_client()
        if not redis_client:
            return None
            
        key = f"{CRYSTAL_COUNT_PREFIX}:{user_id}"
        
        async def _get_operation(client):
            cached_data = await client.get(key)
            if cached_data:
                data = json.loads(cached_data)
                # Check if cache is still valid
                if time.time() - data.get("timestamp", 0) < CRYSTAL_COUNT_TTL:
                    logger.debug(f"[REDIS_CACHE] Hit crystal count cache for user {user_id}: {data['count']}")
                    return data["count"]
            return None
            
        return await execute_with_retry(_get_operation, redis_client)
        
    except Exception as e:
        logger.warning(f"[REDIS_CACHE] Error getting cached crystal count for {user_id}: {e}")
        return None


async def cache_crystal_count(user_id: str, count: int) -> bool:
    """
    Cache crystal count for user.
    
    Args:
        user_id: User ID
        count: Crystal count to cache
        
    Returns:
        True if successfully cached, False otherwise
    """
    try:
        redis_client = await get_redis_client()
        if not redis_client:
            return False
            
        key = f"{CRYSTAL_COUNT_PREFIX}:{user_id}"
        
        async def _set_operation(client):
            data = {
                "count": count,
                "timestamp": time.time()
            }
            await client.setex(key, CRYSTAL_COUNT_TTL, json.dumps(data))
            logger.debug(f"[REDIS_CACHE] Cached crystal count for user {user_id}: {count}")
            return True
            
        return await execute_with_retry(_set_operation, redis_client) or False
        
    except Exception as e:
        logger.warning(f"[REDIS_CACHE] Error caching crystal count for {user_id}: {e}")
        return False
