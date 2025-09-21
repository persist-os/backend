"""
Crystal Dam: Clean, modular content accumulation and batch processing service.
"""
import asyncio
import os
import logging
import time
from typing import Dict, Optional
from collections import defaultdict, deque
from threading import Lock

from app.models.crystal_dam_models import DamContent, ContentSource
from .token_utils import get_content_stats, validate_content_length
from .dam_triggers import determine_trigger_reason, get_trigger_status, get_dam_fullness_metrics, log_dam_fullness
from .dam_storage import (
    add_content_to_dam, clear_dam_contents, get_dam_size, update_user_counters,
    reset_user_counters, get_user_counters, get_dam_items_summary, 
    get_oldest_timestamp, calculate_content_age
)
from .timer_manager import TimerManager
from .batch_processor import process_batch_to_shards_with_validation, update_stats_after_processing
from .error_handler import handle_processing_error
from .distributed_lock_manager import distributed_lock_manager

logger = logging.getLogger(__name__)


class CrystalDam:
    """Accumulates user content and processes it in batches for shard generation."""
    
    def __init__(self, max_tokens=None, max_words=1500, max_items=20, max_wait_seconds=300, min_content_length=50):
        self.max_tokens = int(os.getenv('TOKEN_DAM_CAP', '2000')) if max_tokens is None else max_tokens
        self.max_words = max_words
        self.max_items = max_items
        self.max_wait_seconds = max_wait_seconds
        self.min_content_length = min_content_length
        
        # Storage
        self._user_dams: Dict[str, deque] = defaultdict(deque)
        self._user_locks: Dict[str, Lock] = defaultdict(Lock)
        self._user_token_counts: Dict[str, int] = defaultdict(int)
        self._user_word_counts: Dict[str, int] = defaultdict(int)
        
        # Managers
        self._timer_manager = TimerManager()
        self._lock_manager = distributed_lock_manager
        
        # Stats
        self._stats = {"total_added": 0, "total_processed": 0, "total_batches": 0, 
                      "total_tokens_processed": 0, "total_words_processed": 0}

    async def add_content(self, user_id: str, content: str, source: ContentSource, 
                         source_id: Optional[str] = None, metadata: Dict = None) -> bool:
        """Add content to dam. Returns True if added, False if rejected."""
        logger.info(f"🌊 [CRYSTAL DAM] CONTENT TRIGGER: Adding content for user {user_id}")
        logger.info(f"  • Source: {source.value if hasattr(source, 'value') else source}")
        logger.info(f"  • Source ID: {source_id}")
        logger.info(f"  • Content length: {len(content)} chars")
        logger.info(f"  • Content preview: '{content[:100]}{'...' if len(content) > 100 else ''}'")
        
        if not validate_content_length(content, self.min_content_length):
            logger.warning(f"🚫 [CRYSTAL DAM] CONTENT REJECTED: Below minimum length ({self.min_content_length}) for user {user_id}")
            return False
        
        dam_content = DamContent(user_id=user_id, content=content.strip(), source=source, 
                               source_id=source_id, metadata=metadata or {})
        
        content_stats = get_content_stats(content.strip())
        tokens, words = content_stats["estimated_tokens"], content_stats["words"]
        
        with self._user_locks[user_id]:
            dam_size = add_content_to_dam(self._user_dams[user_id], dam_content)
            update_user_counters(self._user_token_counts, self._user_word_counts, user_id, tokens, words)
            total_tokens, total_words = get_user_counters(self._user_token_counts, self._user_word_counts, user_id)
        
        # Log detailed dam fullness after adding content
        fullness_metrics = get_dam_fullness_metrics(total_tokens, self.max_tokens, total_words, self.max_words, dam_size, self.max_items)
        log_dam_fullness(user_id, fullness_metrics, "ADD_CONTENT")
        
        # Log detailed content addition
        logger.info(f"📝 [CRYSTAL DAM] CONTENT ADDED: Successfully added to dam for user {user_id}")
        logger.info(f"  • Tokens added: +{tokens}")
        logger.info(f"  • Words added: +{words}")
        logger.info(f"  • Items added: +1")
        logger.info(f"  • New dam size: {dam_size} items")
        logger.info(f"  • Total tokens: {total_tokens}/{self.max_tokens}")
        logger.info(f"  • Total words: {total_words}/{self.max_words}")
        logger.info(f"  • Fullness: {fullness_metrics['overall_percentage']:.1f}%")
        
        self._stats["total_added"] += 1
        
        logger.info(f"🌊 [CRYSTAL DAM] CHECKING TRIGGERS: Evaluating trigger conditions for user {user_id}")
        await self._check_triggers(user_id, dam_size, total_tokens, total_words)
        return True

    async def _check_triggers(self, user_id: str, dam_size: int, total_tokens: int, total_words: int):
        """Check and handle trigger conditions."""
        logger.info(f"🌊 [CRYSTAL DAM] TRIGGER EVALUATION: Checking conditions for user {user_id}")
        logger.info(f"  • Current tokens: {total_tokens}/{self.max_tokens} ({total_tokens/self.max_tokens*100:.1f}%)")
        logger.info(f"  • Current words: {total_words}/{self.max_words} ({total_words/self.max_words*100:.1f}%)")
        logger.info(f"  • Current items: {dam_size}/{self.max_items} ({dam_size/self.max_items*100:.1f}%)")
        
        should_trigger, trigger_reason = determine_trigger_reason(total_tokens, self.max_tokens, total_words, self.max_words, dam_size, self.max_items)
        
        if should_trigger:
            logger.info(f"🚨 [CRYSTAL DAM] TRIGGER ACTIVATED for user {user_id}: {trigger_reason}")
            logger.info(f"🌊 [CRYSTAL DAM] PROCESSING TRIGGER: Starting dam processing")
            await self._process_user_dam(user_id)
        elif not self._timer_manager.has_timer(user_id):
            logger.info(f"⏰ [CRYSTAL DAM] TIMER TRIGGER: Starting timer for user {user_id} (max wait: {self.max_wait_seconds}s)")
            logger.info(f"  • No immediate trigger conditions met")
            logger.info(f"  • Timer will trigger processing if no activity")
            self._timer_manager.start_timer(user_id, self.max_wait_seconds, self._timer_callback)
        else:
            logger.debug(f"🌊 [CRYSTAL DAM] TRIGGER PENDING: No triggers activated, timer already running for user {user_id}")

    async def _timer_callback(self, user_id: str):
        """Timer callback to process dam when time threshold is hit."""
        logger.info(f"⏰ [CRYSTAL DAM] TIMER CALLBACK: Timer triggered for user {user_id}")
        
        with self._user_locks[user_id]:
            has_content = get_dam_size(self._user_dams[user_id]) > 0
            
        logger.info(f"⏰ [CRYSTAL DAM] Timer check: has_content={has_content} for user {user_id}")
        
        if has_content:
            logger.info(f"⏰ [CRYSTAL DAM] TIMER PROCESSING: Triggering dam processing via timer for user {user_id}")
            await self._process_user_dam(user_id)
        else:
            logger.info(f"⏰ [CRYSTAL DAM] TIMER SKIPPED: No content to process for user {user_id}")

    async def _process_user_dam(self, user_id: str):
        """Process all content in user's dam with distributed locking."""
        logger.info(f"🏔️ [CRYSTAL DAM] DAM PROCESSING: Starting for user {user_id}")
        
        resource_key = f"dam_processing:{user_id}"
        processing_start_time = time.time()
        
        try:
            logger.info(f"🔒 [CRYSTAL DAM] DISTRIBUTED LOCK: Acquiring lock for user {user_id}")
            lock_acquire_start = time.time()
            
            # Use distributed lock with 5-minute timeout for dam processing
            async with self._lock_manager.lock(resource_key, timeout_seconds=300, owner_id=f"crystal_dam_{user_id}"):
                lock_acquire_duration = time.time() - lock_acquire_start
                logger.info(f"🔒 [CRYSTAL DAM] LOCK ACQUIRED: Successfully acquired distributed lock in {lock_acquire_duration:.2f}s")
                
                self._timer_manager.cancel_timer(user_id)
                logger.info(f"⏰ [CRYSTAL DAM] Timer cancelled for user {user_id}")
                
                # Get batch content under lock
                batch_prep_start = time.time()
                with self._user_locks[user_id]:
                    dam_size = get_dam_size(self._user_dams[user_id])
                    if dam_size == 0:
                        logger.info(f"🏔️ [CRYSTAL DAM] PROCESSING SKIPPED: No content to process for user {user_id}")
                        return
                    
                    batch_content = clear_dam_contents(self._user_dams[user_id])
                    batch_tokens, batch_words = reset_user_counters(self._user_token_counts, self._user_word_counts, user_id)
                
                batch_prep_duration = time.time() - batch_prep_start
                logger.info(f"🏔️ [CRYSTAL DAM] BATCH PREPARED: {len(batch_content)} items, {batch_tokens} tokens, {batch_words} words in {batch_prep_duration:.2f}s")
                
                if not batch_content:
                    logger.info(f"🏔️ [CRYSTAL DAM] PROCESSING SKIPPED: Empty batch for user {user_id}")
                    return
                
                # Log sample content for debugging
                sample_content = batch_content[0] if batch_content else None
                if sample_content:
                    logger.info(f"🏔️ [CRYSTAL DAM] Sample content: source={sample_content.source}, preview='{sample_content.content[:50]}...'")
                
                logger.info(f"🏔️ [CRYSTAL DAM] SHARD GENERATION: Starting batch processing to shards")
                shard_generation_start = time.time()
                
                try:
                    await process_batch_to_shards_with_validation(user_id, batch_content)
                    
                    shard_generation_duration = time.time() - shard_generation_start
                    processing_duration = time.time() - processing_start_time
                    
                    update_stats_after_processing(self._stats, len(batch_content), batch_tokens, batch_words)
                    
                    logger.info(f"✅ [CRYSTAL DAM] DAM PROCESSING SUCCESS for user {user_id}:")
                    logger.info(f"  • Items processed: {len(batch_content)}")
                    logger.info(f"  • Tokens processed: {batch_tokens}")
                    logger.info(f"  • Words processed: {batch_words}")
                    logger.info(f"  • Shard generation time: {shard_generation_duration:.2f}s")
                    logger.info(f"  • Total processing time: {processing_duration:.2f}s")
                    logger.info(f"  • Processing rate: {len(batch_content)/processing_duration:.1f} items/sec")
                except Exception as e:
                    processing_duration = time.time() - processing_start_time
                    shard_generation_duration = time.time() - shard_generation_start
                    
                    logger.error(f"❌ [CRYSTAL DAM] DAM PROCESSING FAILED for user {user_id}:")
                    logger.error(f"  • Items attempted: {len(batch_content)}")
                    logger.error(f"  • Tokens attempted: {batch_tokens}")
                    logger.error(f"  • Words attempted: {batch_words}")
                    logger.error(f"  • Processing time before failure: {processing_duration:.2f}s")
                    logger.error(f"  • Shard generation time before failure: {shard_generation_duration:.2f}s")
                    logger.error(f"  • Error: {str(e)}")
                    
                    handle_processing_error(e, user_id, batch_content, batch_tokens, batch_words, self.max_items,
                                          self._user_dams[user_id], self._user_token_counts, self._user_word_counts, 
                                          self._user_locks[user_id])
                    raise
                    
        except RuntimeError as e:
            processing_duration = time.time() - processing_start_time
            if "Failed to acquire lock" in str(e):
                logger.warning(f"🔒 [CRYSTAL DAM] LOCK CONTENTION: Processing skipped for user {user_id}")
                logger.warning(f"  • Could not acquire distributed lock (likely already processing)")
                logger.warning(f"  • Time spent trying to acquire lock: {processing_duration:.2f}s")
                logger.warning(f"  • This is expected behavior when another instance is processing")
                # Don't raise the error - this is expected behavior when another instance is processing
                return
            else:
                logger.error(f"❌ [CRYSTAL DAM] RUNTIME ERROR: Unexpected runtime error for user {user_id}: {str(e)}")
                logger.error(f"  • Processing duration before error: {processing_duration:.2f}s")
                raise
        except Exception as e:
            processing_duration = time.time() - processing_start_time
            logger.error(f"❌ [CRYSTAL DAM] UNEXPECTED ERROR: Unexpected error in dam processing for user {user_id}: {str(e)}")
            logger.error(f"  • Processing duration before error: {processing_duration:.2f}s")
            raise

    def get_dam_status(self, user_id: str) -> Dict:
        """Get comprehensive dam status for user."""
        with self._user_locks[user_id]:
            dam_size = get_dam_size(self._user_dams[user_id])
            total_tokens, total_words = get_user_counters(self._user_token_counts, self._user_word_counts, user_id)
            oldest_timestamp = get_oldest_timestamp(self._user_dams[user_id])
            dam_items = get_dam_items_summary(self._user_dams[user_id])
        
        trigger_status = get_trigger_status(total_tokens, self.max_tokens, total_words, self.max_words, dam_size, self.max_items)
        fullness_metrics = get_dam_fullness_metrics(total_tokens, self.max_tokens, total_words, self.max_words, dam_size, self.max_items)
        
        # Check if dam is currently being processed (distributed lock status)
        resource_key = f"dam_processing:{user_id}"
        lock_status = self._lock_manager.get_lock_status(resource_key)
        is_processing = lock_status is not None and not lock_status.get('is_expired', True)
        
        return {
            "user_id": user_id, "dam_size": dam_size, "total_tokens": total_tokens, "total_words": total_words,
            "token_threshold": self.max_tokens, "word_threshold": self.max_words, "item_threshold": self.max_items,
            **trigger_status, **fullness_metrics, "has_timer": self._timer_manager.has_timer(user_id),
            "oldest_content_age": calculate_content_age(oldest_timestamp),
            "processing": is_processing,
            "processing_lock_info": lock_status,
            "dam_items": dam_items
        }

    def get_system_stats(self) -> Dict:
        """Get overall system statistics including distributed lock metrics."""
        lock_metrics = self._lock_manager.get_metrics()
        
        return {
            **self._stats, "active_dams": sum(1 for dam in self._user_dams.values() if dam),
            "active_timers": self._timer_manager.get_active_count(),
            "total_pending_tokens": sum(self._user_token_counts.values()),
            "total_pending_words": sum(self._user_word_counts.values()),
            "distributed_lock_metrics": lock_metrics,
            "config": {"max_tokens": self.max_tokens, "max_words": self.max_words, "max_items": self.max_items,
                      "max_wait_seconds": self.max_wait_seconds, "min_content_length": self.min_content_length}
        }

    async def force_process_user(self, user_id: str) -> bool:
        """Manually trigger processing for user's dam."""
        with self._user_locks[user_id]:
            has_content = get_dam_size(self._user_dams[user_id]) > 0
        if has_content:
            await self._process_user_dam(user_id)
            return True
        return False

    def clear_user_dam(self, user_id: str) -> Dict:
        """Clear user's dam and return cleared counts."""
        with self._user_locks[user_id]:
            count = get_dam_size(self._user_dams[user_id])
            tokens_cleared, words_cleared = get_user_counters(self._user_token_counts, self._user_word_counts, user_id)
            clear_dam_contents(self._user_dams[user_id])
            reset_user_counters(self._user_token_counts, self._user_word_counts, user_id)
        
        self._timer_manager.cancel_timer(user_id)
        
        logger.info(
            f"🧹 CLEARED DAM for user {user_id}: "
            f"Cleared {count} items, {tokens_cleared} tokens, {words_cleared} words"
        )
        
        return {"items_cleared": count, "tokens_cleared": tokens_cleared, "words_cleared": words_cleared}

    def log_dam_status(self, user_id: str, context: str = "STATUS_CHECK"):
        """Log current dam status for a user."""
        status = self.get_dam_status(user_id)
        fullness_metrics = {
            "current_tokens": status["total_tokens"],
            "max_tokens": status["token_threshold"],
            "current_words": status["total_words"],
            "max_words": status["word_threshold"],
            "current_items": status["dam_size"],
            "max_items": status["item_threshold"],
            "token_percentage": status["token_percentage"],
            "word_percentage": status["word_percentage"],
            "item_percentage": status["item_percentage"],
            "overall_percentage": status["overall_percentage"],
            "fullness_status": status["fullness_status"],
            "token_progress": status["token_progress"],
            "word_progress": status["word_progress"],
            "item_progress": status["item_progress"],
            "overall_progress": status["overall_progress"]
        }
        log_dam_fullness(user_id, fullness_metrics, context)
    
    async def get_lock_contention_info(self) -> Dict:
        """Get detailed information about lock contention and performance."""
        return self._lock_manager.get_metrics()
    
    async def cleanup_expired_locks(self):
        """Clean up expired locks to prevent resource leaks."""
        await self._lock_manager.cleanup_expired_locks()
    
    def get_processing_status(self, user_id: str) -> Dict:
        """Get detailed processing status for a specific user."""
        resource_key = f"dam_processing:{user_id}"
        lock_status = self._lock_manager.get_lock_status(resource_key)
        
        return {
            "user_id": user_id,
            "resource_key": resource_key,
            "is_processing": lock_status is not None and not lock_status.get('is_expired', True),
            "lock_details": lock_status,
            "has_timer": self._timer_manager.has_timer(user_id)
        }


# Global instance
crystal_dam = CrystalDam()