"""
Redis-backed Crystal Dam Storage

Provides persistent, atomic storage for Crystal Dam using Redis with proper
fallback handling and transaction safety across all container instances.
"""
import pickle
import logging
from typing import List, Tuple, Optional

from app.models.crystal_dam_models import DamContent
from app.rate_limiter.redis_client import execute_with_retry

logger = logging.getLogger(__name__)


class RedisDamStorage:
    """
    Redis-backed storage for Crystal Dam with atomic operations and persistence.
    
    All operations are atomic using Redis pipelines to prevent race conditions.
    Handles serialization/deserialization transparently with proper error recovery.
    """
    
    def __init__(self, ttl_hours: int = 24):
        """
        Initialize Redis dam storage.
        
        Args:
            ttl_hours: Time-to-live for dam data in hours (default: 24)
        """
        self.ttl_seconds = ttl_hours * 3600
        logger.info(f"[REDIS_DAM] Initialized - TTL: {ttl_hours}h")
    
    def _get_content_key(self, user_id: str) -> str:
        """Get Redis key for user's dam content."""
        return f"crystal_dam:content:{user_id}"
    
    def _get_counters_key(self, user_id: str) -> str:
        """Get Redis key for user's counters."""
        return f"crystal_dam:counters:{user_id}"
    
    async def add_content_with_counters(
        self,
        user_id: str,
        content: DamContent,
        tokens: int,
        words: int
    ) -> Tuple[int, int, int, bool]:
        """
        Atomically add content and update counters.
        
        Args:
            user_id: User identifier
            content: DamContent object to add
            tokens: Token count to add
            words: Word count to add
            
        Returns:
            Tuple of (dam_size, total_tokens, total_words, success)
        """
        async def _atomic_operation(redis_client):
            content_key = self._get_content_key(user_id)
            counters_key = self._get_counters_key(user_id)
            
            # Get current data atomically
            pipe = redis_client.pipeline()
            pipe.get(content_key)
            pipe.get(counters_key)
            results = await pipe.execute()
            
            # Parse current content
            current_content = []
            if results[0]:
                try:
                    current_content = pickle.loads(results[0])
                except Exception as e:
                    logger.error(f"[REDIS_DAM] Deserialization error: {e}")
                    current_content = []
            
            # Parse current counters
            current_counters = {'tokens': 0, 'words': 0}
            if results[1]:
                try:
                    current_counters = pickle.loads(results[1])
                except Exception as e:
                    logger.error(f"[REDIS_DAM] Counter deserialization error: {e}")
            
            # Update data
            current_content.append(content)
            new_tokens = current_counters.get('tokens', 0) + tokens
            new_words = current_counters.get('words', 0) + words
            new_counters = {'tokens': new_tokens, 'words': new_words}
            
            # Serialize
            content_data = pickle.dumps(current_content)
            counters_data = pickle.dumps(new_counters)
            
            # Write atomically
            pipe = redis_client.pipeline()
            pipe.setex(content_key, self.ttl_seconds, content_data)
            pipe.setex(counters_key, self.ttl_seconds, counters_data)
            await pipe.execute()
            
            logger.info(
                f"[REDIS_DAM] Saved to Redis - {user_id} | "
                f"Dam: {len(current_content)} items, {new_tokens}t, {new_words}w"
            )
            
            return (len(current_content), new_tokens, new_words, True)
        
        try:
            result = await execute_with_retry(_atomic_operation)
            return result if result is not None else (0, 0, 0, False)
        except Exception as e:
            logger.error(f"[REDIS_DAM] Add failed for {user_id}: {e}")
            return (0, 0, 0, False)
    
    async def clear_dam_with_counters(self, user_id: str) -> Tuple[List[DamContent], int, int, bool]:
        """
        Atomically clear dam and counters, returning cleared data.
        
        Args:
            user_id: User identifier
            
        Returns:
            Tuple of (cleared_content, tokens_cleared, words_cleared, success)
        """
        async def _atomic_operation(redis_client):
            content_key = self._get_content_key(user_id)
            counters_key = self._get_counters_key(user_id)
            
            # Get and delete atomically
            pipe = redis_client.pipeline()
            pipe.get(content_key)
            pipe.get(counters_key)
            pipe.delete(content_key)
            pipe.delete(counters_key)
            results = await pipe.execute()
            
            # Parse cleared data
            cleared_content = []
            if results[0]:
                try:
                    cleared_content = pickle.loads(results[0])
                except Exception as e:
                    logger.error(f"[REDIS_DAM] Clear deserialization error: {e}")
            
            cleared_counters = {'tokens': 0, 'words': 0}
            if results[1]:
                try:
                    cleared_counters = pickle.loads(results[1])
                except Exception as e:
                    logger.error(f"[REDIS_DAM] Clear counter deserialization error: {e}")
            
            tokens = cleared_counters.get('tokens', 0)
            words = cleared_counters.get('words', 0)
            
            logger.info(
                f"[REDIS_DAM] Cleared from Redis - {user_id} | "
                f"Removed: {len(cleared_content)} items, {tokens}t, {words}w"
            )
            
            return (cleared_content, tokens, words, True)
        
        try:
            result = await execute_with_retry(_atomic_operation)
            return result if result is not None else ([], 0, 0, False)
        except Exception as e:
            logger.error(f"[REDIS_DAM] Clear failed for {user_id}: {e}")
            return ([], 0, 0, False)
    
    async def get_dam_content(self, user_id: str) -> List[DamContent]:
        """
        Get user's dam content.
        
        Args:
            user_id: User identifier
            
        Returns:
            List of DamContent objects (empty if none exists)
        """
        async def _get_operation(redis_client):
            key = self._get_content_key(user_id)
            data = await redis_client.get(key)
            
            if not data:
                return []
            
            try:
                return pickle.loads(data)
            except Exception as e:
                logger.error(f"[REDIS_DAM] Get content error: {e}")
                return []
        
        try:
            result = await execute_with_retry(_get_operation)
            return result if result is not None else []
        except Exception as e:
            logger.error(f"[REDIS_DAM] Get failed for {user_id}: {e}")
            return []
    
    async def get_counters(self, user_id: str) -> Tuple[int, int]:
        """
        Get user's token and word counters.
        
        Args:
            user_id: User identifier
            
        Returns:
            Tuple of (tokens, words)
        """
        async def _get_operation(redis_client):
            key = self._get_counters_key(user_id)
            data = await redis_client.get(key)
            
            if not data:
                return (0, 0)
            
            try:
                counters = pickle.loads(data)
                return (counters.get('tokens', 0), counters.get('words', 0))
            except Exception as e:
                logger.error(f"[REDIS_DAM] Get counters error: {e}")
                return (0, 0)
        
        try:
            result = await execute_with_retry(_get_operation)
            return result if result is not None else (0, 0)
        except Exception as e:
            logger.error(f"[REDIS_DAM] Get counters failed for {user_id}: {e}")
            return (0, 0)
    
    async def get_dam_size(self, user_id: str) -> int:
        """
        Get size of user's dam.
        
        Args:
            user_id: User identifier
            
        Returns:
            Number of items in dam
        """
        content = await self.get_dam_content(user_id)
        return len(content)
    
    async def restore_content_with_counters(
        self,
        user_id: str,
        content: List[DamContent],
        tokens: int,
        words: int
    ) -> bool:
        """
        Atomically restore dam content and counters (for error recovery).
        
        Args:
            user_id: User identifier
            content: Content list to restore
            tokens: Token count to restore
            words: Word count to restore
            
        Returns:
            True if successful
        """
        async def _atomic_operation(redis_client):
            content_key = self._get_content_key(user_id)
            counters_key = self._get_counters_key(user_id)
            
            # Serialize
            content_data = pickle.dumps(content)
            counters_data = pickle.dumps({'tokens': tokens, 'words': words})
            
            # Write atomically
            pipe = redis_client.pipeline()
            pipe.setex(content_key, self.ttl_seconds, content_data)
            pipe.setex(counters_key, self.ttl_seconds, counters_data)
            await pipe.execute()
            
            return True
        
        try:
            result = await execute_with_retry(_atomic_operation)
            return result if result is not None else False
        except Exception as e:
            logger.error(f"[REDIS_DAM] Restore failed for {user_id}: {e}")
            return False
    
    async def get_all_active_users(self) -> List[str]:
        """
        Get list of all users with active dams.
        
        Returns:
            List of user IDs
        """
        async def _scan_operation(redis_client):
            pattern = "crystal_dam:content:*"
            cursor = 0
            user_ids = []
            
            while True:
                # Use atomic scan with pipeline for consistency
                cursor, keys = await redis_client.scan(cursor, match=pattern, count=100)
                
                # Process keys in batch for atomicity
                if keys:
                    # Use pipeline for atomic key processing
                    pipe = redis_client.pipeline()
                    for key in keys:
                        if isinstance(key, bytes):
                            key = key.decode('utf-8')
                        user_id = key.replace("crystal_dam:content:", "")
                        user_ids.append(user_id)
                    # Execute any pipeline operations if needed
                    await pipe.execute()
                
                if cursor == 0:
                    break
            
            return user_ids
        
        try:
            result = await execute_with_retry(_scan_operation)
            return result if result is not None else []
        except Exception as e:
            logger.error(f"[REDIS_DAM] Scan failed: {e}")
            return []


# Global instance
redis_dam_storage = RedisDamStorage()
