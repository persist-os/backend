"""
Chaos Engine Redis Storage

Redis operations for storing and retrieving chaos insights.
"""

import json
import time
import random
import logging
from typing import Optional, Dict, Any, List
from app.rate_limiter.redis_client import get_redis_client, execute_with_retry
from .models import ChaosInsight

logger = logging.getLogger(__name__)


class ChaosRedisStorage:
    """Redis storage for chaos insights."""
    
    @staticmethod
    async def store_chaos_insight(user_id: str, insight: ChaosInsight) -> bool:
        """Store a chaos insight in Redis."""
        try:
            redis_client = await get_redis_client()
            if not redis_client:
                logger.warning("Redis client not available, skipping chaos storage")
                return False
            
            # Create unique key
            key = f"chaos:{user_id}:{insight.arm_id}:{int(insight.generated_at)}"
            
            # Store insight data
            insight_data = insight.model_dump()
            
            async def _store_operation(client):
                # Store with 1 hour TTL
                await client.setex(key, 3600, json.dumps(insight_data))
                
                # Add to user's chaos set
                await client.sadd(f"chaos_set:{user_id}", key)
                
                logger.debug(f"Stored chaos insight for user {user_id}: {insight.arm_name}")
                return True
            
            result = await execute_with_retry(_store_operation, redis_client)
            return bool(result)
            
        except Exception as e:
            logger.error(f"Failed to store chaos insight: {e}", exc_info=True)
            return False
    
    @staticmethod
    async def get_random_chaos_insight(user_id: str) -> Optional[ChaosInsight]:
        """Get a random unused chaos insight for a user."""
        try:
            redis_client = await get_redis_client()
            if not redis_client:
                logger.debug("Redis client not available, no chaos insights")
                return None
            
            async def _get_operation(client):
                # Get available chaos keys
                keys = await client.smembers(f"chaos_set:{user_id}")
                
                if not keys:
                    logger.debug(f"No chaos insights available for user {user_id}")
                    return None
                
                # Pick random key
                random_key = random.choice(list(keys))
                
                # Get insight data
                insight_data = await client.get(random_key)
                if not insight_data:
                    # Clean up invalid key
                    await client.srem(f"chaos_set:{user_id}", random_key)
                    return None
                
                # Parse insight
                insight_dict = json.loads(insight_data)
                insight = ChaosInsight(**insight_dict)
                
                # Mark as used
                insight.used = True
                insight.used_at = time.time()
                
                # Update in Redis
                await client.set(random_key, json.dumps(insight.model_dump()))
                
                # Remove from available set
                await client.srem(f"chaos_set:{user_id}", random_key)
                
                logger.debug(f"Retrieved chaos insight for user {user_id}: {insight.arm_name}")
                return insight
            
            result = await execute_with_retry(_get_operation, redis_client)
            return result
            
        except Exception as e:
            logger.error(f"Failed to get chaos insight: {e}", exc_info=True)
            return None
    
    @staticmethod
    async def get_available_chaos_count(user_id: str) -> int:
        """Get count of available chaos insights for a user."""
        try:
            redis_client = await get_redis_client()
            if not redis_client:
                return 0
            
            async def _count_operation(client):
                keys = await client.scard(f"chaos_set:{user_id}")
                return keys
            
            result = await execute_with_retry(_count_operation, redis_client)
            return result or 0
            
        except Exception as e:
            logger.error(f"Failed to get chaos count: {e}", exc_info=True)
            return 0
    
    @staticmethod
    async def cleanup_expired_chaos(user_id: str) -> int:
        """Clean up expired chaos insights for a user."""
        try:
            redis_client = await get_redis_client()
            if not redis_client:
                return 0
            
            async def _cleanup_operation(client):
                keys = await client.smembers(f"chaos_set:{user_id}")
                cleaned_count = 0
                
                for key in keys:
                    # Check if key still exists (not expired)
                    exists = await client.exists(key)
                    if not exists:
                        await client.srem(f"chaos_set:{user_id}", key)
                        cleaned_count += 1
                
                return cleaned_count
            
            result = await execute_with_retry(_cleanup_operation, redis_client)
            return result or 0
            
        except Exception as e:
            logger.error(f"Failed to cleanup expired chaos: {e}", exc_info=True)
            return 0


# Singleton instance
chaos_redis_storage = ChaosRedisStorage()
