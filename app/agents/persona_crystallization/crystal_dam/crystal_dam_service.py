"""
Crystal Dam: Clean, modular content accumulation and batch processing service.
Provides functions to add content, check triggers, process user dam, and various utility functions to check dam status, clear the dam, and more. 
"""
import os
import logging
import time
from typing import Dict, Optional, Union
from collections import defaultdict, deque
from threading import Lock

from app.models.crystal_dam_models import DamContent, ContentSource
from .token_utils import get_content_stats, validate_content_length
from .dam_triggers import determine_trigger_reason, get_trigger_status, get_dam_fullness_metrics, log_dam_fullness
from .dam_state_manager import DamStateManager
from .batch_processor import process_batch_to_shards_unified, update_stats_after_processing
from app.agents.shared_services.distributed_lock_manager import distributed_lock_manager
from .processing_utils import ProcessingStatusHelper, MetricsBuilder

logger = logging.getLogger(__name__)


def normalize_user_id(user_id: Union[str, Dict]) -> str:
    """
    Normalize user_id to string format.
    
    Args:
        user_id: User ID as string or dict (with user_id field)
        
    Returns:
        str: Normalized user ID
        
    Raises:
        ValueError: If user_id cannot be normalized to string
    """
    if isinstance(user_id, str):
        return user_id.strip()
    elif isinstance(user_id, dict):
        if 'user_id' in user_id:
            return str(user_id['user_id']).strip()
        elif 'userId' in user_id:
            return str(user_id['userId']).strip()
        else:
            raise ValueError("user_id dict must contain 'user_id' or 'userId' field")
    else:
        raise ValueError("user_id must be a string or dict with user_id/userId field")


class CrystalDam:
    """Accumulates user content and processes it in batches for shard generation."""
    
    def __init__(self, max_tokens=None, max_words=1500, max_items=20, min_content_length=50):
        self.max_tokens = int(os.getenv('TOKEN_DAM_CAP', '2000')) if max_tokens is None else max_tokens
        self.max_words = max_words
        self.max_items = max_items
        self.min_content_length = min_content_length
        
        # Storage
        self._user_dams: Dict[str, deque] = defaultdict(deque)
        self._user_locks: Dict[str, Lock] = defaultdict(Lock)
        self._user_token_counts: Dict[str, int] = defaultdict(int)
        self._user_word_counts: Dict[str, int] = defaultdict(int)
        
        # Managers
        self._lock_manager = distributed_lock_manager
        self._state_manager = DamStateManager(self._user_dams, self._user_token_counts, self._user_word_counts)
        self._status_helper = ProcessingStatusHelper(self._lock_manager)
        
        # Stats
        self._stats = {"total_added": 0, "total_processed": 0, "total_batches": 0, 
                      "total_tokens_processed": 0, "total_words_processed": 0}
        
        # Recoverable error patterns
        self._recoverable_errors = ['network', 'timeout', 'connection', 'service unavailable']

    def _is_recoverable_error(self, error: Exception) -> bool:
        """Check if error is recoverable based on error message."""
        error_msg = str(error).lower()
        return any(recoverable in error_msg for recoverable in self._recoverable_errors)

    async def add_content(self, user_id: Union[str, Dict], content: str, source: ContentSource, 
                         source_id: Optional[str] = None, metadata: Optional[Dict] = None) -> bool:
        """Add content to dam. Returns True if added, False if rejected."""
        logger.info(f"[CRYSTAL_DAM] 🚀 ADD_CONTENT START - user_id: {user_id}, source: {source}, source_id: {source_id}")
        
        try:
            # Validate and normalize user_id at service boundary
            normalized_user_id = normalize_user_id(user_id)
            logger.info(f"[CRYSTAL_DAM] ✅ Normalized user_id: '{user_id}' -> '{normalized_user_id}'")
        except ValueError as e:
            logger.error(f"[CRYSTAL_DAM] ❌ Invalid user_id format - user_id: {user_id}, error: {e}")
            raise ValueError(f"user_id validation failed: {e}")
        
        # Validate content length
        content_length = len(content)
        logger.info(f"[CRYSTAL_DAM] 📏 Content validation - user: {normalized_user_id}, length: {content_length}, min_required: {self.min_content_length}")
        
        if not validate_content_length(content, self.min_content_length):
            logger.warning(f"[CRYSTAL_DAM] ⚠️ CONTENT_REJECTED - user: {normalized_user_id}, length: {content_length} < min: {self.min_content_length}")
            return False
        
        # Create dam content object
        dam_content = DamContent(user_id=normalized_user_id, content=content.strip(), source=source, 
                               source_id=source_id, metadata=metadata or {})
        logger.debug(f"[CRYSTAL_DAM] 📦 Created DamContent object - user: {normalized_user_id}, timestamp: {dam_content.timestamp}")
        
        # Calculate content stats
        content_stats = get_content_stats(content.strip())
        tokens, words = content_stats["estimated_tokens"], content_stats["words"]
        logger.info(f"[CRYSTAL_DAM] 📊 Content stats - user: {normalized_user_id}, tokens: {tokens}, words: {words}")
        
        # Acquire lock and add to dam
        logger.debug(f"[CRYSTAL_DAM] 🔒 Acquiring user lock - user: {normalized_user_id}")
        with self._user_locks[normalized_user_id]:
            logger.debug(f"[CRYSTAL_DAM] 🔓 Lock acquired - user: {normalized_user_id}")
            
            dam_size, total_tokens, total_words = self._state_manager.add_content_with_counters(
                normalized_user_id, dam_content, tokens, words
            )
            
            logger.info(f"[CRYSTAL_DAM] ✅ Content added - user: {normalized_user_id}, dam_size: {dam_size}, total_tokens: {total_tokens}, total_words: {total_words}")
        
        # Log dam state progress towards thresholds
        token_pct = (total_tokens / self.max_tokens * 100) if self.max_tokens > 0 else 0
        word_pct = (total_words / self.max_words * 100) if self.max_words > 0 else 0
        logger.info(
            f"[CRYSTAL_DAM] 📊 DAM STATE - user: {normalized_user_id} | "
            f"Items: {dam_size}/{self.max_items} | "
            f"Tokens: {total_tokens}/{self.max_tokens} ({token_pct:.0f}%) | "
            f"Words: {total_words}/{self.max_words} ({word_pct:.0f}%)"
        )
        
        logger.debug(f"[CRYSTAL_DAM] 🔓 Lock released - user: {normalized_user_id}")
        
        # Update global stats
        self._stats["total_added"] += 1
        logger.debug(f"[CRYSTAL_DAM] 📈 Global stats updated - total_added: {self._stats['total_added']}")
        
        # Check triggers
        await self._check_triggers(normalized_user_id, dam_size, total_tokens, total_words)
        
        logger.info(f"[CRYSTAL_DAM] ✅ ADD_CONTENT COMPLETE - user: {normalized_user_id}, added successfully")
        return True

    async def _check_triggers(self, user_id: str, dam_size: int, total_tokens: int, total_words: int):
        """Check and handle trigger conditions."""
        logger.debug(f"[CRYSTAL_DAM] 🔍 TRIGGER_CHECK START - user: {user_id}, dam_size: {dam_size}, tokens: {total_tokens}/{self.max_tokens}, words: {total_words}/{self.max_words}")
        
        should_trigger, trigger_reason = determine_trigger_reason(total_tokens, self.max_tokens, total_words, self.max_words, dam_size, self.max_items)
        
        if should_trigger:
            logger.info(f"[CRYSTAL_DAM] 🚨 TRIGGER_ACTIVATED - user: {user_id}, reason: {trigger_reason}, dam_size: {dam_size}, tokens: {total_tokens}, words: {total_words}")
            await self._process_user_dam(user_id)
        else:
            logger.debug(f"[CRYSTAL_DAM] ⏳ No trigger - user: {user_id}, dam_size: {dam_size}, tokens: {total_tokens}/{self.max_tokens}, words: {total_words}/{self.max_words}")


    async def _process_user_dam(self, user_id: str):
        """Process all content in user's dam with distributed locking."""
        resource_key = f"dam_processing:{user_id}"
        processing_start_time = time.time()
        
        logger.info(f"[CRYSTAL_DAM] 🔨 PROCESS_DAM START - user: {user_id}, resource_key: {resource_key}")
        
        try:
            # Distributed lock prevents multiple instances from processing same user's dam
            # Redis backend with 5min timeout and automatic cleanup
            logger.info(f"[CRYSTAL_DAM] 🔒 Acquiring distributed lock - user: {user_id}, resource_key: {resource_key}, timeout: 300s")
            
            async with self._lock_manager.timed_lock(
                resource_key, 
                timeout_seconds=300, 
                owner_id=f"crystal_dam_{user_id}",
                operation_name="DAM PROCESSING"
            ):
                logger.info(f"[CRYSTAL_DAM] ✅ Distributed lock acquired - user: {user_id}")
                
                # Acquire user-specific lock
                logger.debug(f"[CRYSTAL_DAM] 🔒 Acquiring user lock - user: {user_id}")
                with self._user_locks[user_id]:
                    logger.debug(f"[CRYSTAL_DAM] ✅ User lock acquired - user: {user_id}")
                    
                    # Check content exists inside lock to prevent race conditions
                    has_content = self._state_manager.has_content(user_id)
                    logger.info(f"[CRYSTAL_DAM] 📊 Content check - user: {user_id}, has_content: {has_content}")
                    
                    if not has_content:
                        logger.info(f"[CRYSTAL_DAM] ⏭️ No content to process - user: {user_id}, exiting early")
                        return
                    
                    # ATOMIC: Extract content and clear dam immediately to prevent double-processing
                    logger.info(f"[CRYSTAL_DAM] 🗑️ Clearing dam atomically - user: {user_id}")
                    batch_content, batch_tokens, batch_words = self._state_manager.clear_dam_with_counters(user_id)
                    logger.info(f"[CRYSTAL_DAM] ✅ Dam cleared - user: {user_id}, items: {len(batch_content)}, tokens: {batch_tokens}, words: {batch_words}")
                
                logger.debug(f"[CRYSTAL_DAM] 🔓 User lock released - user: {user_id}")
                
                if not batch_content:
                    logger.warning(f"[CRYSTAL_DAM] ⚠️ Batch content empty after clear - user: {user_id}")
                    return
                
                try:
                    logger.info(f"[CRYSTAL_DAM] 🚀 Starting batch processing - user: {user_id}, batch_size: {len(batch_content)}")
                    
                    await process_batch_to_shards_unified(
                        user_id=user_id,
                        batch_content=batch_content,
                        return_format="tuples",
                        enable_formation_check=True,
                        validate_convex_ids=True
                    )
                    
                    processing_duration = time.time() - processing_start_time
                    logger.info(
                        f"[CRYSTAL_DAM] ✅ PROCESSING COMPLETE - user: {user_id} | "
                        f"Items: {len(batch_content)}, Tokens: {batch_tokens}, Words: {batch_words} | "
                        f"Duration: {processing_duration:.2f}s | Formation check initiated"
                    )
                    
                    update_stats_after_processing(self._stats, len(batch_content), batch_tokens, batch_words)
                    logger.debug(f"[CRYSTAL_DAM] 📈 Stats updated - user: {user_id}, total_processed: {self._stats['total_processed']}, total_batches: {self._stats['total_batches']}")
                    
                except Exception as e:
                    # Handle processing errors
                    processing_duration = time.time() - processing_start_time
                    is_recoverable = self._is_recoverable_error(e)
                    
                    logger.error(
                        f"[CRYSTAL_DAM] ❌ PROCESSING_FAILED - user: {user_id}, "
                        f"error: {str(e)}, error_type: {type(e).__name__}, "
                        f"is_recoverable: {is_recoverable}, duration: {processing_duration:.2f}s",
                        exc_info=True
                    )
                    
                    # Restore content for recoverable errors (except debug mode)
                    if self.max_items > 1 and is_recoverable:
                        logger.info(f"[CRYSTAL_DAM] ♻️ Restoring content for recoverable error - user: {user_id}, items: {len(batch_content)}")
                        
                        with self._user_locks[user_id]:
                            self._state_manager.restore_content_with_counters(user_id, batch_content, batch_tokens, batch_words)
                        
                        logger.info(f"[CRYSTAL_DAM] ✅ Content restored - user: {user_id}")
                    else:
                        logger.warning(f"[CRYSTAL_DAM] ⚠️ Content NOT restored - user: {user_id}, max_items: {self.max_items}, is_recoverable: {is_recoverable}")
                    
                    raise
                
                logger.info(f"[CRYSTAL_DAM] 🔓 Distributed lock released - user: {user_id}")
                    
        except Exception as e:
            # Handle outer exceptions
            processing_duration = time.time() - processing_start_time
            logger.error(
                f"[CRYSTAL_DAM] ❌ OUTER_PROCESSING_FAILED - user: {user_id}, "
                f"error: {str(e)}, error_type: {type(e).__name__}, "
                f"duration: {processing_duration:.2f}s",
                exc_info=True
            )
            raise

    def get_dam_status(self, user_id: str) -> Dict:
        """Get comprehensive dam status for user."""
        with self._user_locks[user_id]:
            status_info = self._state_manager.get_comprehensive_status(user_id)
        
        trigger_status = get_trigger_status(
            status_info["total_tokens"], self.max_tokens, 
            status_info["total_words"], self.max_words, 
            status_info["dam_size"], self.max_items
        )
        fullness_metrics = get_dam_fullness_metrics(
            status_info["total_tokens"], self.max_tokens, 
            status_info["total_words"], self.max_words, 
            status_info["dam_size"], self.max_items
        )
        
        # Check if dam is currently being processed
        processing_status = self._status_helper.get_processing_status(user_id)
        
        return {
            "user_id": user_id, 
            **status_info,
            "token_threshold": self.max_tokens, 
            "word_threshold": self.max_words, 
            "item_threshold": self.max_items,
            **trigger_status, 
            **fullness_metrics, 
            "processing": processing_status["is_processing"],
            "processing_lock_info": processing_status["lock_status"]
        }

    def get_system_stats(self) -> Dict:
        """Get overall system statistics including distributed lock metrics."""
        lock_metrics = self._lock_manager.get_metrics()
        
        return {
            **self._stats, "active_dams": sum(1 for dam in self._user_dams.values() if dam),
            "total_pending_tokens": sum(self._user_token_counts.values()),
            "total_pending_words": sum(self._user_word_counts.values()),
            "distributed_lock_metrics": lock_metrics,
            "config": {"max_tokens": self.max_tokens, "max_words": self.max_words, "max_items": self.max_items,
                      "min_content_length": self.min_content_length}
        }

    async def force_process_user(self, user_id: str) -> bool:
        """Manually trigger processing for user's dam."""
        with self._user_locks[user_id]:
            has_content = self._state_manager.has_content(user_id)
        if has_content:
            await self._process_user_dam(user_id)
            return True
        return False

    def clear_user_dam(self, user_id: str) -> Dict:
        """Clear user's dam and return cleared counts."""
        with self._user_locks[user_id]:
            cleared_content, tokens_cleared, words_cleared = self._state_manager.clear_dam_with_counters(user_id)
        
        
        items_cleared = len(cleared_content)
        
        return {"items_cleared": items_cleared, "tokens_cleared": tokens_cleared, "words_cleared": words_cleared}

    def log_dam_status(self, user_id: str, context: str = "STATUS_CHECK"):
        """Log current dam status for a user."""
        status = self.get_dam_status(user_id)
        fullness_metrics = MetricsBuilder.build_fullness_metrics(
            status, self.max_tokens, self.max_words, self.max_items
        )
        log_dam_fullness(user_id, fullness_metrics, context)
    
    async def get_lock_contention_info(self) -> Dict:
        """Get detailed information about lock contention and performance."""
        return self._lock_manager.get_metrics()
    
    async def cleanup_expired_locks(self):
        """Clean up expired locks to prevent resource leaks."""
        await self._lock_manager.cleanup_expired_locks()
    
    def get_processing_status(self, user_id: str) -> Dict:
        """Get detailed processing status for a specific user."""
        processing_status = self._status_helper.get_processing_status(user_id)
        
        return {
            "user_id": user_id,
            **processing_status,
            "lock_details": processing_status["lock_status"],
        }


# Global instance
crystal_dam = CrystalDam()