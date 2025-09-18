# app/agents/persona_crystallization/crystal_dam.py

import asyncio
import time
import logging
from typing import Dict, List, Optional
from collections import defaultdict, deque
from threading import Lock
from app.models.crystal_dam_models import DamContent, ContentSource
from app.agents.persona_crystallization.shard_agent import process_batch_to_shards

logger = logging.getLogger(__name__)


class CrystalDam:
    """
    Crystal Dam: Accumulates user content and processes it in batches for shard generation.
    
    Storage: In-memory collections per user with automatic cleanup
    Triggers: Size threshold (5 items) or time threshold (5 minutes)
    Thread Safety: Locks per user to prevent race conditions
    """
    
    def __init__(
        self, 
        max_items: int = 1, 
        max_wait_seconds: int = 300,
        min_content_length: int = 50
    ):
        self.max_items = max_items
        self.max_wait_seconds = max_wait_seconds
        self.min_content_length = min_content_length
        
        # Storage: In-memory per-user collections
        self._user_dams: Dict[str, deque] = defaultdict(deque)
        self._user_timers: Dict[str, asyncio.Task] = {}
        self._user_locks: Dict[str, Lock] = defaultdict(Lock)
        self._processing_locks: Dict[str, asyncio.Lock] = defaultdict(asyncio.Lock)
        
        # Stats
        self._stats = {
            "total_added": 0,
            "total_processed": 0,
            "total_batches": 0
        }
    
    async def add_content(
        self,
        user_id: str,
        content: str,
        source: ContentSource,
        source_id: Optional[str] = None,
        metadata: Dict = None
    ) -> bool:
        """
        Add content to the crystal dam for a user.
        
        Returns:
            bool: True if content was added, False if rejected
        """
        # Validate content
        if not self._should_include_content(content):
            logger.debug(f"Content rejected for user {user_id}: too short or empty")
            return False
        
        dam_content = DamContent(
            user_id=user_id,
            content=content.strip(),
            source=source,
            source_id=source_id,
            metadata=metadata or {}
        )
        
        # Thread-safe addition to dam
        with self._user_locks[user_id]:
            self._user_dams[user_id].append(dam_content)
            dam_size = len(self._user_dams[user_id])
            
        self._stats["total_added"] += 1
        
        logger.info(f"Added {source.value} content for user {user_id}. Dam size: {dam_size} (max_items={self.max_items})")
        
        # Check if we should process
        await self._check_triggers(user_id, dam_size)
        
        return True
    
    async def _check_triggers(self, user_id: str, dam_size: int):
        """Check if dam should be processed based on triggers."""
        # Size trigger
        if dam_size >= self.max_items:
            logger.info(f"Size trigger hit for user {user_id}: {dam_size} items")
            await self._process_user_dam(user_id)
            return
        
        # Time trigger (start timer if not already running)
        if user_id not in self._user_timers:
            logger.debug(f"Starting timer for user {user_id}")
            self._user_timers[user_id] = asyncio.create_task(
                self._timer_process(user_id)
            )
    
    async def _timer_process(self, user_id: str):
        """Handle time-based processing."""
        try:
            await asyncio.sleep(self.max_wait_seconds)
            
            # Check if dam still has content
            with self._user_locks[user_id]:
                has_content = len(self._user_dams[user_id]) > 0
                
            if has_content:
                logger.info(f"Time trigger hit for user {user_id}")
                await self._process_user_dam(user_id)
                
        except asyncio.CancelledError:
            logger.debug(f"Timer cancelled for user {user_id}")
        finally:
            # Clean up timer reference
            self._user_timers.pop(user_id, None)
    
    async def _process_user_dam(self, user_id: str):
        """Process all content in a user's dam."""
        # Prevent concurrent processing for same user
        async with self._processing_locks[user_id]:
            # Cancel timer if exists
            if user_id in self._user_timers:
                self._user_timers[user_id].cancel()
                self._user_timers.pop(user_id, None)
            
            # Extract all content from dam
            with self._user_locks[user_id]:
                if not self._user_dams[user_id]:
                    return  # Nothing to process
                    
                batch_content = list(self._user_dams[user_id])
                self._user_dams[user_id].clear()
            
            if not batch_content:
                return
            
            logger.info(f"Processing dam for user {user_id} with {len(batch_content)} items")
            
            try:
                await self._generate_shards_for_batch(user_id, batch_content)
                self._stats["total_processed"] += len(batch_content)
                self._stats["total_batches"] += 1
                logger.info(f"Successfully processed and cleared {len(batch_content)} items from dam for user {user_id}")
                
            except Exception as e:
                logger.error(f"Error processing dam for user {user_id}: {str(e)}", exc_info=True)
                
                # IMPROVED ERROR HANDLING: Only re-add on specific recoverable errors
                # For debugging with max_items=1, we'll avoid re-adding to prevent infinite loops
                if self.max_items > 1:
                    # Only re-add for network/database errors, not validation errors
                    error_msg = str(e).lower()
                    if any(recoverable in error_msg for recoverable in ['network', 'timeout', 'connection', 'service unavailable']):
                        logger.warning(f"Recoverable error detected, re-adding {len(batch_content)} items to dam for user {user_id}")
                        with self._user_locks[user_id]:
                            self._user_dams[user_id].extendleft(reversed(batch_content))
                    else:
                        logger.error(f"Non-recoverable error, discarding {len(batch_content)} items for user {user_id}: {error_msg}")
                else:
                    # In debug mode (max_items=1), never re-add to avoid infinite loops
                    logger.error(f"Debug mode: discarding failed batch of {len(batch_content)} items for user {user_id} to prevent infinite loop")
                
                raise
    
    async def _generate_shards_for_batch(self, user_id: str, batch_content: List[DamContent]):
        """Generate shards from batch of content."""
        logger.info(f"Starting shard generation for user {user_id} with {len(batch_content)} items")
        
        # Sort by timestamp for chronological order
        sorted_content = sorted(batch_content, key=lambda x: x.timestamp)
        
        # Combine all content with metadata
        combined_content = "\n\n".join([
            content.get_formatted_content() 
            for content in sorted_content
        ])
        
        batch_metadata = {
            "batch_size": len(batch_content),
            "sources": [c.source.value for c in batch_content],
            "time_span": sorted_content[-1].timestamp - sorted_content[0].timestamp,
            "processed_at": time.time()
        }
        
        formatted_content = f"""BATCH METADATA: {batch_metadata}

{combined_content}"""
        
        # Generate shards using the shard agent
        try:
            logger.debug(f"Calling process_batch_to_shards for user {user_id}")
            shards = await process_batch_to_shards(user_id, formatted_content)
            logger.info(f"Successfully generated {len(shards)} shards for user {user_id} from {len(batch_content)} items")
            
            # Verify that each shard was actually saved
            for i, (convex_id, shard) in enumerate(shards):
                if not convex_id:
                    raise ValueError(f"Shard {i} was not saved properly - no Convex ID returned")
                logger.debug(f"Shard {i} saved with Convex ID: {convex_id}")
            
            logger.info(f"All {len(shards)} shards verified as saved for user {user_id}")
            
        except Exception as e:
            logger.error(f"Shard generation failed for user {user_id}: {str(e)}", exc_info=True)
            raise
    
    def _should_include_content(self, content: str) -> bool:
        """Determine if content should be included in the dam."""
        if not content or not content.strip():
            return False
        return len(content.strip()) >= self.min_content_length
    
    def get_dam_status(self, user_id: str) -> Dict:
        """Get status of a user's dam."""
        with self._user_locks[user_id]:
            dam_size = len(self._user_dams[user_id])
            oldest_timestamp = (
                self._user_dams[user_id][0].timestamp 
                if self._user_dams[user_id] else None
            )
            # Get details of all items in dam for debugging
            dam_items = [
                {
                    "source": item.source.value,
                    "source_id": item.source_id,
                    "timestamp": item.timestamp,
                    "content_preview": item.content[:100] + "..." if len(item.content) > 100 else item.content
                }
                for item in list(self._user_dams[user_id])
            ]
        
        return {
            "user_id": user_id,
            "dam_size": dam_size,
            "has_timer": user_id in self._user_timers,
            "oldest_content_age": (
                time.time() - oldest_timestamp 
                if oldest_timestamp else None
            ),
            "processing": user_id in self._processing_locks and self._processing_locks[user_id].locked(),
            "dam_items": dam_items  # Debug info
        }
    
    def get_system_stats(self) -> Dict:
        """Get overall system statistics."""
        active_dams = sum(1 for dam in self._user_dams.values() if dam)
        
        return {
            **self._stats,
            "active_dams": active_dams,
            "active_timers": len(self._user_timers),
            "config": {
                "max_items": self.max_items,
                "max_wait_seconds": self.max_wait_seconds,
                "min_content_length": self.min_content_length
            }
        }
    
    async def force_process_user(self, user_id: str) -> bool:
        """Manually trigger processing for a user's dam."""
        with self._user_locks[user_id]:
            has_content = len(self._user_dams[user_id]) > 0
            
        if has_content:
            await self._process_user_dam(user_id)
            return True
        return False
    
    def clear_user_dam(self, user_id: str) -> int:
        """Clear a user's dam and return count of cleared items."""
        with self._user_locks[user_id]:
            count = len(self._user_dams[user_id])
            self._user_dams[user_id].clear()
        
        # Cancel timer if exists
        if user_id in self._user_timers:
            self._user_timers[user_id].cancel()
            self._user_timers.pop(user_id, None)
        
        logger.info(f"Cleared {count} items from dam for user {user_id}")
        return count


# Global Crystal Dam instance
crystal_dam = CrystalDam()