"""
Crystal Dam: Content accumulation and batch processing service with Redis persistence.

Accumulates user content until thresholds are reached, then processes in batches
for shard generation. Uses Redis for cross-instance state with automatic fallback
to immediate processing if Redis is unavailable.
"""
import os
import logging
import time
from typing import Dict, Optional, Union, List, Any

from app.models.crystal_dam_models import DamContent, ContentSource
from .token_utils import get_content_stats, validate_content_length
from .dam_triggers import determine_trigger_reason, get_trigger_status, get_dam_fullness_metrics, log_dam_fullness
from .batch_processor import update_stats_after_processing
from app.agents.shared_services.distributed_lock_manager import distributed_lock_manager
from .processing_utils import ProcessingStatusHelper, MetricsBuilder
from .redis_dam_storage import redis_dam_storage
from app.background_jobs.job_triggers import trigger_shard_extraction
from app.utility.log_sanitizer import sanitize_user_id_for_log

logger = logging.getLogger(__name__)


def normalize_user_id(user_id: Union[str, Dict]) -> str:
    """
    Normalize user_id to string format.
    
    Args:
        user_id: User ID as string or dict with user_id/userId field
        
    Returns:
        Normalized user ID string
        
    Raises:
        ValueError: If user_id format is invalid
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
    """
    Content accumulation service with Redis persistence and automatic fallback.
    
    Accumulates content until thresholds are met, then processes in batches.
    Uses Redis for persistence across instances. Falls back to immediate 3-item
    processing if Redis is unavailable.
    """
    
    def __init__(self, max_tokens=None, max_words=1500, max_items=20, min_content_length=50):
        self.max_tokens = int(os.getenv('TOKEN_DAM_CAP', '2000')) if max_tokens is None else max_tokens
        self.max_words = max_words
        self.max_items = max_items
        self.min_content_length = min_content_length
        self.fallback_process_size = 3  # Process immediately after 3 items if Redis fails
        
        # Bulk import mode multipliers for ChatGPT imports and other high-volume processing
        # This allows much more content to accumulate before triggering, reducing LLM calls
        # For Gemini 2.0 Flash (1M tokens), we can use VERY high multipliers
        # 100x = 150k words = ~200k tokens = only 20% of Gemini's capacity!
        self.bulk_import_multiplier = float(os.getenv('BULK_IMPORT_MULTIPLIER', '100.0'))
        
        self._storage = redis_dam_storage
        self._lock_manager = distributed_lock_manager
        self._status_helper = ProcessingStatusHelper(self._lock_manager)
        
        # In-memory stats (not critical if lost)
        self._stats = {
            "total_added": 0,
            "total_processed": 0,
            "total_batches": 0,
            "total_tokens_processed": 0,
            "total_words_processed": 0,
            "redis_failures": 0,
            "fallback_processes": 0,
            "bulk_import_triggers": 0
        }
        
        self._recoverable_errors = ['network', 'timeout', 'connection', 'service unavailable']
        
        logger.info(
            f"[CRYSTAL_DAM] Initialized - Redis persistence enabled | "
            f"Thresholds: {self.max_tokens}t/{self.max_words}w/{self.max_items}i | "
            f"Bulk Import Multiplier: {self.bulk_import_multiplier}x | "
            f"Fallback: {self.fallback_process_size} items"
        )

    def _is_recoverable_error(self, error: Exception) -> bool:
        """Check if error is recoverable."""
        error_msg = str(error).lower()
        return any(pattern in error_msg for pattern in self._recoverable_errors)

    async def add_content(
        self,
        user_id: Union[str, Dict],
        content: str,
        source: ContentSource,
        source_id: Optional[str] = None,
        metadata: Optional[Dict] = None,
        # Context parameters for project/widget linkage
        project_id: Optional[str] = None,
        widget_id: Optional[str] = None,
        conversation_id: Optional[str] = None,
        # Bulk import mode for high-volume processing
        bulk_import_mode: bool = False
    ) -> bool:
        """
        Add content to dam with atomic Redis operations and automatic fallback.
        
        Args:
            user_id: User identifier
            content: Content text to add
            source: Content source type
            source_id: Optional source identifier
            metadata: Optional metadata dict
            project_id: Optional project context identifier
            widget_id: Optional widget context identifier
            conversation_id: Optional conversation context identifier
            bulk_import_mode: If True, use higher thresholds for bulk imports (ChatGPT, etc.)
            
        Returns:
            True if added successfully, False if rejected
        """
        # Normalize and validate
        try:
            normalized_user_id = normalize_user_id(user_id)
        except ValueError as e:
            logger.error(f"[CRYSTAL_DAM] Invalid user_id: {e}")
            raise

        if not validate_content_length(content, self.min_content_length):
            return False
        
        # Create content object with context
        dam_content = DamContent(
            user_id=normalized_user_id,
            content=content.strip(),
            source=source,
            source_id=source_id,
            metadata=metadata or {},
            project_id=project_id,
            widget_id=widget_id,
            conversation_id=conversation_id,
            bulk_import_mode=bulk_import_mode
        )
        
        # Calculate stats
        content_stats = get_content_stats(content.strip())
        tokens, words = content_stats["estimated_tokens"], content_stats["words"]
        
        # Try Redis add with distributed lock for atomicity
        resource_key = f"dam_add:{normalized_user_id}"
        
        try:
            async with self._lock_manager.lock(resource_key, timeout_seconds=30):
                dam_size, total_tokens, total_words, success = await self._storage.add_content_with_counters(
                    normalized_user_id, dam_content, tokens, words
                )
                
                if not success:
                    user_hash = sanitize_user_id_for_log(normalized_user_id)
                    logger.warning(f"[CRYSTAL_DAM] Redis add failed - {user_hash}")
                    self._stats["redis_failures"] = self._stats.get("redis_failures", 0) + 1
                    
                    # FALLBACK: Process immediately with just this content
                    await self._process_immediate([dam_content], tokens, words, normalized_user_id)
                    self._stats["fallback_processes"] = self._stats.get("fallback_processes", 0) + 1
                    return True
                
                # Calculate fullness percentages for visibility
                token_pct = (total_tokens / self.max_tokens * 100) if self.max_tokens > 0 else 0
                word_pct = (total_words / self.max_words * 100) if self.max_words > 0 else 0
                item_pct = (dam_size / self.max_items * 100) if self.max_items > 0 else 0
                
                logger.info(
                    f"[CRYSTAL_DAM] ✅ Content added - {sanitize_user_id_for_log(normalized_user_id)} | "
                    f"Dam fullness: {dam_size}/{self.max_items} items ({item_pct:.0f}%), "
                    f"{total_tokens}/{self.max_tokens}t ({token_pct:.0f}%), "
                    f"{total_words}/{self.max_words}w ({word_pct:.0f}%)"
                )
        
        except Exception as e:
            user_hash = sanitize_user_id_for_log(normalized_user_id)
            logger.error(f"[CRYSTAL_DAM] Add error - {user_hash}: {e}")
            
            # FALLBACK: Process immediately
            try:
                await self._process_immediate([dam_content], tokens, words, normalized_user_id)
                self._stats["fallback_processes"] = self._stats.get("fallback_processes", 0) + 1
                return True
            except Exception as fallback_error:
                user_hash = sanitize_user_id_for_log(normalized_user_id)
                logger.error(f"[CRYSTAL_DAM] Fallback failed - {user_hash}: {fallback_error}")
                return False
        
        # Update stats
        self._stats["total_added"] = self._stats.get("total_added", 0) + 1
        
        # Check if should trigger processing (pass through bulk_import_mode from content)
        await self._check_triggers(normalized_user_id, dam_size, total_tokens, total_words, dam_content.bulk_import_mode)
        
        return True

    async def _process_immediate(
        self,
        content_list: list,
        tokens: int,
        words: int,
        user_id: str
    ):
        """
        Immediate processing fallback when Redis unavailable.
        
        Args:
            content_list: List of DamContent objects to process
            tokens: Total token count
            words: Total word count
            user_id: User identifier
        """
        logger.warning(
            f"[CRYSTAL_DAM] ⚠️ FALLBACK: Immediate processing - {sanitize_user_id_for_log(user_id)} | "
            f"Redis unavailable, enqueuing {len(content_list)} items to job queue"
        )
        
        # Enqueue to job queue instead of direct processing
        job_id = await trigger_shard_extraction(
            user_id=user_id,
            batch_content=content_list,
            enable_formation_check=True,
            validate_convex_ids=True
        )
        
        if job_id:
            user_hash = sanitize_user_id_for_log(user_id)
            logger.info(f"[CRYSTAL_DAM] ✅ Fallback job enqueued - {user_hash}, job_id: {job_id}")
        else:
            user_hash = sanitize_user_id_for_log(user_id)
            logger.error(f"[CRYSTAL_DAM] ❌ Failed to enqueue fallback job - {user_hash}")
        
        update_stats_after_processing(self._stats, len(content_list), tokens, words)

    async def _check_triggers(self, user_id: str, dam_size: int, total_tokens: int, total_words: int, bulk_import_mode: bool = False):
        """
        Check if dam should trigger processing.
        
        Args:
            user_id: User identifier
            dam_size: Current number of items in dam
            total_tokens: Current token count
            total_words: Current word count
            bulk_import_mode: If True, use higher thresholds (multiplied by bulk_import_multiplier)
        """
        # Apply multiplier for bulk import mode (ChatGPT imports, etc.)
        if bulk_import_mode:
            effective_max_tokens = int(self.max_tokens * self.bulk_import_multiplier)
            effective_max_words = int(self.max_words * self.bulk_import_multiplier)
            effective_max_items = int(self.max_items * self.bulk_import_multiplier)
            mode_label = "BULK_IMPORT"
        else:
            effective_max_tokens = self.max_tokens
            effective_max_words = self.max_words
            effective_max_items = self.max_items
            mode_label = "NORMAL"
        
        should_trigger, trigger_reason = determine_trigger_reason(
            total_tokens, effective_max_tokens,
            total_words, effective_max_words,
            dam_size, effective_max_items
        )
        
        if should_trigger:
            if bulk_import_mode:
                self._stats["bulk_import_triggers"] = self._stats.get("bulk_import_triggers", 0) + 1
            
            logger.info(
                f"[CRYSTAL_DAM] 🚨 TRIGGER ACTIVATED [{mode_label}] - {sanitize_user_id_for_log(user_id)} | "
                f"Reason: {trigger_reason} | "
                f"Dam: {dam_size} items, {total_tokens}t, {total_words}w | "
                f"Thresholds: {effective_max_tokens}t/{effective_max_words}w/{effective_max_items}i"
            )
            try:
                await self._process_user_dam(user_id)
                user_hash = sanitize_user_id_for_log(user_id)
                logger.info(f"[CRYSTAL_DAM] ✅ Trigger processing complete [{mode_label}] - {user_hash}")
            except Exception as e:
                user_hash = sanitize_user_id_for_log(user_id)
                logger.error(f"[CRYSTAL_DAM] ❌ Trigger processing failed - {user_hash}: {e}", exc_info=True)
                raise
        else:
            # Calculate how close to thresholds
            token_pct = (total_tokens / effective_max_tokens * 100) if effective_max_tokens > 0 else 0
            word_pct = (total_words / effective_max_words * 100) if effective_max_words > 0 else 0
            item_pct = (dam_size / effective_max_items * 100) if effective_max_items > 0 else 0
            
            logger.info(
                f"[CRYSTAL_DAM] ⏳ No trigger yet [{mode_label}] - {sanitize_user_id_for_log(user_id)} | "
                f"Waiting: {dam_size}/{effective_max_items}i ({item_pct:.0f}%), "
                f"{total_tokens}/{effective_max_tokens}t ({token_pct:.0f}%), "
                f"{total_words}/{effective_max_words}w ({word_pct:.0f}%)"
            )

    async def _process_user_dam(self, user_id: str):
        """
        Process user's dam with distributed locking.
        
        Args:
            user_id: User identifier
        """
        resource_key = f"dam_processing:{user_id}"
        start_time = time.time()
        user_hash = sanitize_user_id_for_log(user_id)
        
        logger.info(f"[CRYSTAL_DAM] 🔨 STARTING DAM PROCESSING - {user_hash}")
        
        try:
            async with self._lock_manager.timed_lock(
                resource_key,
                timeout_seconds=300,
                owner_id=f"crystal_dam_{user_id}",
                operation_name="DAM PROCESSING"
            ):
                logger.info(f"[CRYSTAL_DAM] 🔒 Lock acquired for processing - {user_hash}")
                
                # Check size
                dam_size = await self._storage.get_dam_size(user_id)
                logger.info(f"[CRYSTAL_DAM] Dam size check - {user_hash}: {dam_size} items")
                
                if dam_size == 0:
                    logger.info(f"[CRYSTAL_DAM] ⚠️ Empty dam, nothing to process - {user_hash}")
                    return
                
                # Clear atomically
                logger.info(f"[CRYSTAL_DAM] Clearing dam from Redis - {user_hash}")
                batch_content, batch_tokens, batch_words, clear_success = await self._storage.clear_dam_with_counters(user_id)
                
                if not clear_success or not batch_content:
                    logger.warning(f"[CRYSTAL_DAM] ❌ Clear failed - {user_hash}")
                    return
                
                # Check if this is bulk import mode (prevents formation job explosion)
                # If ANY content in batch is bulk_import_mode, disable formation auto-trigger
                is_bulk_import = any(
                    getattr(item, 'bulk_import_mode', False) 
                    for item in batch_content
                )
                mode_label = "[BULK_IMPORT]" if is_bulk_import else "[NORMAL]"
                
                logger.info(
                    f"[CRYSTAL_DAM] 📦 PROCESSING BATCH {mode_label} - {user_hash} | "
                    f"{len(batch_content)} items, {batch_tokens} tokens, {batch_words} words"
                )
                
                try:
                    # Enqueue to job queue for async processing
                    # DEPRIORITIZED: Crystal dam updates are background work
                    from app.background_jobs.types.job_types import JobPriority
                    job_id = await trigger_shard_extraction(
                        user_id=user_id,
                        batch_content=batch_content,
                        priority=JobPriority.LOW,  # DEPRIORITIZED: Crystal dam updates are background work
                        validate_convex_ids=True
                    )
                    
                    duration = time.time() - start_time
                    if job_id:
                        logger.info(
                            f"[CRYSTAL_DAM] ✅ JOB ENQUEUED {mode_label} - {user_hash} | "
                            f"Enqueued {len(batch_content)} items in {duration:.1f}s | "
                            f"job_id: {job_id}"
                        )
                        # Note: Frontend now queries background_jobs table directly to track jobs
                    else:
                        logger.error(
                            f"[CRYSTAL_DAM] ❌ JOB ENQUEUE FAILED - {user_hash} | "
                            f"Failed to enqueue {len(batch_content)} items"
                        )
                    
                    update_stats_after_processing(self._stats, len(batch_content), batch_tokens, batch_words)
          
                except Exception as e:
                    duration = time.time() - start_time
                    is_recoverable = self._is_recoverable_error(e)
                    
                    logger.error(
                        f"[CRYSTAL_DAM] ❌ PROCESSING FAILED - {user_hash} | "
                        f"Error: {str(e)} | "
                        f"Recoverable: {is_recoverable} | "
                        f"Duration: {duration:.1f}s",
                        exc_info=True
                    )
                    
                    # Restore content for recoverable errors
                    if self.max_items > 1 and is_recoverable:
                        logger.info(f"[CRYSTAL_DAM] ♻️ Attempting to restore content - {user_hash}")
                        restore_success = await self._storage.restore_content_with_counters(
                            user_id, batch_content, batch_tokens, batch_words
                        )
                        if restore_success:
                            logger.info(f"[CRYSTAL_DAM] ✅ Content restored to Redis - {user_hash}")
                        else:
                            logger.error(f"[CRYSTAL_DAM] ❌ Content restore failed - {user_hash}")
                    
                    raise
                    
        except Exception as e:
            duration = time.time() - start_time
            user_hash = sanitize_user_id_for_log(user_id)
            logger.error(f"[CRYSTAL_DAM] Process error - {user_hash} ({duration:.1f}s): {e}", exc_info=True)
            raise

    async def get_dam_status(self, user_id: str) -> Dict:
        """
        Get comprehensive dam status for user.
        
        Args:
            user_id: User identifier
            
        Returns:
            Status dictionary with dam size, counters, and processing state
        """
        dam_content = await self._storage.get_dam_content(user_id)
        total_tokens, total_words = await self._storage.get_counters(user_id)
        dam_size = len(dam_content)
        
        oldest_timestamp = min((c.timestamp for c in dam_content), default=None)
        oldest_content_age = (time.time() - oldest_timestamp) if oldest_timestamp else None
        
        dam_items = [
            {
                "source": item.source.value,
                "source_id": item.source_id,
                "timestamp": item.timestamp,
                "content_preview": item.content[:100] + "..." if len(item.content) > 100 else item.content
            }
            for item in dam_content
        ]
        
        trigger_status = get_trigger_status(
            total_tokens, self.max_tokens,
            total_words, self.max_words,
            dam_size, self.max_items
        )
        fullness_metrics = get_dam_fullness_metrics(
            total_tokens, self.max_tokens,
            total_words, self.max_words,
            dam_size, self.max_items
        )
        
        processing_status = self._status_helper.get_processing_status(user_id)
        
        return {
            "user_id": user_id,
            "dam_size": dam_size,
            "total_tokens": total_tokens,
            "total_words": total_words,
            "oldest_timestamp": oldest_timestamp,
            "oldest_content_age": oldest_content_age,
            "dam_items": dam_items,
            "token_threshold": self.max_tokens,
            "word_threshold": self.max_words,
            "item_threshold": self.max_items,
            **trigger_status,
            **fullness_metrics,
            "processing": processing_status["is_processing"],
            "processing_lock_info": processing_status["lock_status"]
        }

    async def get_system_stats(self) -> Dict:
        """
        Get overall system statistics.
        
        Returns:
            System stats including totals, active dams, and configuration
        """
        lock_metrics = self._lock_manager.get_metrics()
        active_users = await self._storage.get_all_active_users()
        
        return {
            **self._stats,
            "active_dams": len(active_users),
            "distributed_lock_metrics": lock_metrics,
            "storage_backend": "Redis",
            "config": {
                "max_tokens": self.max_tokens,
                "max_words": self.max_words,
                "max_items": self.max_items,
                "min_content_length": self.min_content_length,
                "fallback_process_size": self.fallback_process_size
            }
        }

    async def force_process_user(self, user_id: str) -> bool:
        """
        Manually trigger processing for user's dam.
        
        Args:
            user_id: User identifier
            
        Returns:
            True if processing was triggered, False if dam was empty
        """
        dam_size = await self._storage.get_dam_size(user_id)
        if dam_size > 0:
            await self._process_user_dam(user_id)
            return True
        return False

    async def clear_user_dam(self, user_id: str) -> Dict:
        """
        Clear user's dam and return what was cleared.
        
        Args:
            user_id: User identifier
            
        Returns:
            Dict with items_cleared, tokens_cleared, words_cleared
        """
        user_hash = sanitize_user_id_for_log(user_id)
        logger.info(f"[CRYSTAL_DAM] Manual clear - {user_hash}")
        
        cleared_content, tokens_cleared, words_cleared, success = await self._storage.clear_dam_with_counters(user_id)
        
        if success:
            logger.info(
                f"[CRYSTAL_DAM] Cleared - {user_hash} | "
                f"{len(cleared_content)}i, {tokens_cleared}t, {words_cleared}w"
            )
        else:
            logger.warning(f"[CRYSTAL_DAM] Clear failed - {user_hash}")
        
        return {
            "items_cleared": len(cleared_content),
            "tokens_cleared": tokens_cleared,
            "words_cleared": words_cleared
        }

    async def log_dam_status(self, user_id: str, context: str = "STATUS_CHECK"):
        """Log current dam status for debugging."""
        status = await self.get_dam_status(user_id)
        fullness_metrics = MetricsBuilder.build_fullness_metrics(
            status, self.max_tokens, self.max_words, self.max_items
        )
        log_dam_fullness(user_id, fullness_metrics, context)
    
    async def get_lock_contention_info(self) -> Dict:
        """Get lock contention and performance metrics."""
        return self._lock_manager.get_metrics()
    
    async def cleanup_expired_locks(self):
        """Clean up expired locks."""
        await self._lock_manager.cleanup_expired_locks()
    
    def get_processing_status(self, user_id: str) -> Dict:
        """Get detailed processing status for user."""
        processing_status = self._status_helper.get_processing_status(user_id)
        return {
            "user_id": user_id,
            **processing_status,
            "lock_details": processing_status["lock_status"],
        }
    
    async def _trigger_chaos_generation_delayed(self, user_id: str, batch_content: List[Any]):
        """
        Trigger chaos generation 5 minutes after dam overflow.
        
        Args:
            user_id: User ID
            batch_content: Content that triggered the dam overflow
        """
        try:
            from app.background_jobs.job_trigger import trigger_background_job
            from app.background_jobs.types.job_types import JobType, JobPriority
            
            # Extract user message from batch content for context
            user_message = "crystal dam overflow"
            if batch_content:
                # Try to get a meaningful user message from the content
                first_item = batch_content[0]
                if hasattr(first_item, 'content') and first_item.content:
                    # Truncate to reasonable length
                    user_message = first_item.content[:200] + "..." if len(first_item.content) > 200 else first_item.content
                elif isinstance(first_item, dict) and first_item.get('content'):
                    user_message = first_item['content'][:200] + "..." if len(first_item['content']) > 200 else first_item['content']
            
            # Create trigger context
            trigger_context = {
                "user_message": user_message,
                "dam_overflow": True,
                "batch_size": len(batch_content),
                "trigger_source": "crystal_dam_overflow",
                "timestamp": time.time()
            }
            
            # Trigger chaos generation with 5 minute delay (300 seconds)
            job_id = await trigger_background_job(
                job_type=JobType.CHAOS_GENERATION,
                user_id=user_id,
                payload={
                    "user_message": user_message,
                    "trigger_context": trigger_context,
                    "arm_count": 3  # Generate 3 chaos insights
                },
                priority=JobPriority.LOW,  # Low priority since it's not critical
                delay_seconds=300  # 5 minutes delay
            )
            
            if job_id:
                user_hash = sanitize_user_id_for_log(user_id)
                logger.info(f"[CRYSTAL_DAM] ✅ Chaos generation scheduled for user {user_hash} | job_id: {job_id} | delay: 5min")
            else:
                user_hash = sanitize_user_id_for_log(user_id)
                logger.warning(f"[CRYSTAL_DAM] ⚠️ Failed to schedule chaos generation for user {user_hash}")
                
        except Exception as e:
            user_hash = sanitize_user_id_for_log(user_id)
            logger.error(f"[CRYSTAL_DAM] ❌ Chaos generation scheduling error for user {user_hash}: {e}", exc_info=True)
            raise


# Global instance
crystal_dam = CrystalDam()
