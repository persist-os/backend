"""
Batch processing utilities for crystal dam.
Primarily used for robust shard generation and formation eligibility check.
Features:
- Robust formation eligibility check with exponential backoff and fallback scheduling
- Unified batch processing function that handles all shard generation scenarios
- Task monitoring and metrics tracking
- Fallback scheduling mechanism
- Task status monitoring
- Comprehensive error handling and logging
- Performance monitoring and statistics
"""
import asyncio
import logging
import time
from typing import List, Tuple, Dict, Any, Optional, Union
from enum import Enum
from app.models.crystal_dam_models import DamContent
from app.agents.persona_crystallization.shard_formation.shard_agent import process_batch_to_shards
from .dam_storage import combine_content_text, create_batch_metadata
from app.agents.shared_services.timer_manager import TimerManager
from .processing_utils import FormationCheckUtility, ShardDictConverter
from collections import Counter

logger = logging.getLogger(__name__)

# Global timer manager for fallback scheduling
_fallback_timer_manager = TimerManager()

# Maximum words per shard extraction call to prevent JSON generation issues
MAX_WORDS_PER_SHARD_EXTRACTION = 30000  # Conservative limit for reliable JSON generation

# Maximum shards per extraction call to prevent JSON generation failures
MAX_SHARDS_PER_EXTRACTION = 10  # Hard limit - LLM struggles with larger JSON arrays


def extract_context_from_batch(batch_content: List[DamContent]) -> Dict[str, Optional[str]]:
    """
    Extract project/widget/conversation context from batch content.
    Uses majority/consensus if multiple contexts exist.
    
    Args:
        batch_content: List of DamContent objects
        
    Returns:
        Dict with project_id, widget_id, conversation_id (or None if no consensus)
    """
    if not batch_content:
        return {"project_id": None, "widget_id": None, "conversation_id": None}
    
    # Collect all context values
    project_ids = [item.project_id for item in batch_content if item.project_id]
    widget_ids = [item.widget_id for item in batch_content if item.widget_id]
    conversation_ids = [item.conversation_id for item in batch_content if item.conversation_id]
    
    # Use most common context (or None if no consensus)
    most_common_project = Counter(project_ids).most_common(1)[0][0] if project_ids else None
    most_common_widget = Counter(widget_ids).most_common(1)[0][0] if widget_ids else None
    most_common_conversation = Counter(conversation_ids).most_common(1)[0][0] if conversation_ids else None
    
    return {
        "project_id": most_common_project,
        "widget_id": most_common_widget,
        "conversation_id": most_common_conversation
    }


def extract_source_ids_from_batch(batch_content: List[DamContent]) -> List[str]:
    """
    Extract all source IDs from batch content for shard linkage.
    
    Args:
        batch_content: List of DamContent objects
        
    Returns:
        List of unique source IDs (conversation_id, note_id, etc.)
    """
    if not batch_content:
        return []
    
    # Collect all source IDs, filtering out None values
    source_ids = [item.source_id for item in batch_content if item.source_id]
    
    # Log warning if we have content but no source IDs (this should never happen)
    if batch_content and not source_ids:
        logger.warning(
            f"[BATCH_PROCESSOR] ⚠️ CRITICAL: {len(batch_content)} items in batch but NO source IDs found! "
            f"This will result in shards with blank sourceIds. Items: {[item.source.value for item in batch_content]}"
        )
    
    # Return unique source IDs (preserve order)
    unique_source_ids = []
    seen = set()
    for source_id in source_ids:
        if source_id not in seen:
            unique_source_ids.append(source_id)
            seen.add(source_id)
    
    logger.info(f"[BATCH_PROCESSOR] ✅ Extracted {len(unique_source_ids)} unique source IDs from {len(batch_content)} items")
    return unique_source_ids


class TaskStatus(Enum):
    """Task execution status for monitoring."""
    PENDING = "pending"
    RUNNING = "running" 
    COMPLETED = "completed"
    FAILED = "failed"
    RETRYING = "retrying"  # Task failed but will retry with backoff
    CANCELLED = "cancelled"
    SCHEDULED_FALLBACK = "scheduled_fallback"  # All retries failed, scheduled for later execution


class TaskMonitor:
    """Monitors task execution status and metrics."""
    
    def __init__(self):
        self._task_status: Dict[str, Dict[str, Any]] = {}
        self._failure_metrics: Dict[str, int] = {
            "total_failures": 0,
            "retry_failures": 0,
            "fallback_scheduled": 0
        }
    
    def track_task(self, task_id: str, user_id: str, status: TaskStatus) -> None:
        """Track task status with timestamp."""
        # Preserve existing attempt count when updating status (critical for retry logic)
        self._task_status[task_id] = {
            "user_id": user_id,
            "status": status.value,
            "timestamp": time.time(),
            "attempts": self._task_status.get(task_id, {}).get("attempts", 0)
        }
        
        # Update failure metrics for system health monitoring
        if status == TaskStatus.FAILED:
            self._failure_metrics["total_failures"] = self._failure_metrics.get("total_failures", 0) + 1
        elif status == TaskStatus.RETRYING:
            self._failure_metrics["retry_failures"] = self._failure_metrics.get("retry_failures", 0) + 1
        elif status == TaskStatus.SCHEDULED_FALLBACK:
            self._failure_metrics["fallback_scheduled"] = self._failure_metrics.get("fallback_scheduled", 0) + 1
    
    def increment_attempts(self, task_id: str) -> int:
        """Increment and return attempt count for a task."""
        if task_id in self._task_status:
            self._task_status[task_id]["attempts"] = self._task_status[task_id].get("attempts", 0) + 1
            return self._task_status[task_id]["attempts"]
        return 1
    
    def get_task_status(self, task_id: str) -> Optional[Dict[str, Any]]:
        """Get current task status."""
        return self._task_status.get(task_id)
    
    def get_failure_metrics(self) -> Dict[str, int]:
        """Get failure metrics for monitoring."""
        return self._failure_metrics.copy()


# Global task monitor
_task_monitor = TaskMonitor()


async def robust_formation_eligibility_check(user_id: str) -> Dict[str, Any]:
    """
    Robust wrapper for formation eligibility check with comprehensive error handling.
    
    Features:
    - Retry logic with exponential backoff (3 attempts)
    - Full exception logging with context
    - Failure metrics tracking
    - Fallback scheduling mechanism
    - Task status monitoring
    
    Args:
        user_id: User ID to check formation eligibility for
        
    Returns:
        Dict containing task execution status and results
    """
    task_id = f"formation_check_{user_id}_{int(time.time())}"
    max_retries = 3
    base_delay = 2.0  # Base delay in seconds
    fallback_delay = 300  # 5 minutes fallback delay
    check_start_time = time.time()
    
    _task_monitor.track_task(task_id, user_id, TaskStatus.PENDING)
    
    logger.info(f"[FORMATION_CHECK] 🚀 START - user: {user_id}, task_id: {task_id}, max_retries: {max_retries}")
    
    for attempt in range(1, max_retries + 1):
        attempt_start_time = time.time()
        
        try:
            _task_monitor.track_task(task_id, user_id, TaskStatus.RUNNING)
            attempt_count = _task_monitor.increment_attempts(task_id)
            
            # Apply exponential backoff: 2s, 4s, 8s delays for retries
            if attempt > 1:
                _task_monitor.track_task(task_id, user_id, TaskStatus.RETRYING)
                delay = base_delay * (2 ** (attempt - 2))  # Exponential backoff: 2^0, 2^1, 2^2
                logger.info(f"[FORMATION_CHECK] ⏳ Retry backoff - user: {user_id}, attempt: {attempt}/{max_retries}, delay: {delay}s")
                await asyncio.sleep(delay)
            
            logger.info(f"[FORMATION_CHECK] 🔍 Checking eligibility - user: {user_id}, attempt: {attempt}/{max_retries}, attempt_count: {attempt_count}")
            
            result = await FormationCheckUtility.check_formation_eligibility(user_id)
            
            attempt_duration = time.time() - attempt_start_time
            
            # Success - log and track completion
            _task_monitor.track_task(task_id, user_id, TaskStatus.COMPLETED)
            
            if result.get("triggered", False):
                logger.info(
                    f"[FORMATION_CHECK] ✅ FORMATION_TRIGGERED - user: {user_id}, "
                    f"attempt: {attempt}, duration: {attempt_duration:.2f}s, result: {result}"
                )
            else:
                logger.info(
                    f"[FORMATION_CHECK] ℹ️ NOT_TRIGGERED - user: {user_id}, "
                    f"attempt: {attempt}, duration: {attempt_duration:.2f}s, reason: {result.get('reason', 'unknown')}"
                )
            
            total_duration = time.time() - check_start_time
            logger.info(f"[FORMATION_CHECK] ✅ COMPLETE - user: {user_id}, total_duration: {total_duration:.2f}s, attempts: {attempt}")
            
            return {
                "status": "success",
                "task_id": task_id,
                "attempts": attempt_count,
                "result": result,
                "user_id": user_id
            }
            
        except asyncio.CancelledError:
            attempt_duration = time.time() - attempt_start_time
            logger.warning(
                f"[FORMATION_CHECK] ⚠️ CANCELLED - user: {user_id}, "
                f"attempt: {attempt}/{max_retries}, duration: {attempt_duration:.2f}s"
            )
            _task_monitor.track_task(task_id, user_id, TaskStatus.CANCELLED)
            
            # Graceful recovery: if cancelled early, try to continue with next attempt
            if attempt < max_retries:
                recovery_delay = min(2 ** attempt, 30)  # Exponential backoff with 30s cap
                logger.info(
                    f"[FORMATION_CHECK] 🔄 Graceful recovery - user: {user_id}, "
                    f"next_attempt: {attempt + 1}, recovery_delay: {recovery_delay}s"
                )
                await asyncio.sleep(recovery_delay)
                continue
            
            # Final cancellation - re-raise to propagate up the call stack
            total_duration = time.time() - check_start_time
            logger.error(
                f"[FORMATION_CHECK] ❌ FINAL_CANCELLATION - user: {user_id}, "
                f"attempts: {attempt}, total_duration: {total_duration:.2f}s"
            )
            raise  # Re-raise cancellation
            
        except Exception as e:
            attempt_duration = time.time() - attempt_start_time
            error_context = {
                "user_id": user_id,
                "task_id": task_id,
                "attempt": attempt,
                "max_retries": max_retries,
                "error_type": type(e).__name__,
                "error_message": str(e),
                "attempt_duration": f"{attempt_duration:.2f}s"
            }
            
            logger.error(
                f"[FORMATION_CHECK] ❌ ERROR - user: {user_id}, "
                f"attempt: {attempt}/{max_retries}, error: {str(e)}, "
                f"error_type: {type(e).__name__}, duration: {attempt_duration:.2f}s",
                extra={"error_context": error_context},
                exc_info=True
            )
            
            # Last attempt failed - schedule fallback execution for later
            if attempt == max_retries:
                total_duration = time.time() - check_start_time
                logger.error(
                    f"[FORMATION_CHECK] 💥 ALL_RETRIES_FAILED - user: {user_id}, "
                    f"total_attempts: {max_retries}, total_duration: {total_duration:.2f}s, "
                    f"scheduling_fallback: {fallback_delay}s"
                )
                
                # Schedule fallback using timer manager
                _task_monitor.track_task(task_id, user_id, TaskStatus.SCHEDULED_FALLBACK)
                
                try:
                    fallback_user_id = f"fallback_{user_id}_{task_id}"
                    logger.info(f"[FORMATION_CHECK] ⏰ Creating fallback timer - user: {user_id}, fallback_user_id: {fallback_user_id}")
                    
                    # Create unique fallback user_id to avoid conflicts with main timer
                    _fallback_timer_manager.start_timer(
                        user_id=fallback_user_id,
                        wait_seconds=fallback_delay,
                        callback=lambda _: _fallback_formation_check(user_id, task_id)
                    )
                    
                    logger.info(
                        f"[FORMATION_CHECK] ✅ Fallback scheduled - user: {user_id}, "
                        f"fallback_user_id: {fallback_user_id}, delay: {fallback_delay}s"
                    )
                    
                except Exception as fallback_error:
                    logger.error(
                        f"[FORMATION_CHECK] 🚨 FALLBACK_SCHEDULING_FAILED - user: {user_id}, "
                        f"error: {fallback_error}, error_type: {type(fallback_error).__name__}",
                        exc_info=True
                    )
                
                # Mark as failed after scheduling fallback
                _task_monitor.track_task(task_id, user_id, TaskStatus.FAILED)
                
                return {
                    "status": "failed_with_fallback",
                    "task_id": task_id,
                    "attempts": max_retries,
                    "error": str(e),
                    "fallback_scheduled": True,
                    "fallback_delay": fallback_delay,
                    "user_id": user_id
                }
    
    # This should never be reached due to the logic above, but included for completeness
    total_duration = time.time() - check_start_time
    logger.error(
        f"[FORMATION_CHECK] ❌ UNEXPECTED_END - user: {user_id}, "
        f"attempts: {max_retries}, total_duration: {total_duration:.2f}s"
    )
    _task_monitor.track_task(task_id, user_id, TaskStatus.FAILED)
    return {
        "status": "failed",
        "task_id": task_id,
        "attempts": max_retries,
        "user_id": user_id
    }


async def _fallback_formation_check(user_id: str, original_task_id: str) -> None:
    """
    Fallback formation eligibility check executed after delay.
    
    Args:
        user_id: User ID to check
        original_task_id: Original task ID for tracking
    """
    fallback_task_id = f"fallback_{original_task_id}"
    fallback_start_time = time.time()
    
    try:
        logger.info(
            f"[FALLBACK_CHECK] ⏰ START - user: {user_id}, "
            f"fallback_task_id: {fallback_task_id}, original_task_id: {original_task_id}"
        )
        
        result = await FormationCheckUtility.check_formation_eligibility(user_id)
        
        fallback_duration = time.time() - fallback_start_time
        
        if result.get("triggered", False):
            logger.info(
                f"[FALLBACK_CHECK] ✅ FORMATION_TRIGGERED - user: {user_id}, "
                f"duration: {fallback_duration:.2f}s, result: {result}"
            )
        else:
            logger.info(
                f"[FALLBACK_CHECK] ℹ️ NOT_TRIGGERED - user: {user_id}, "
                f"duration: {fallback_duration:.2f}s, reason: {result.get('reason', 'unknown')}"
            )
        
        logger.info(f"[FALLBACK_CHECK] ✅ COMPLETE - user: {user_id}, duration: {fallback_duration:.2f}s")
            
    except Exception as e:
        fallback_duration = time.time() - fallback_start_time
        logger.error(
            f"[FALLBACK_CHECK] ❌ ERROR - user: {user_id}, "
            f"error: {str(e)}, error_type: {type(e).__name__}, "
            f"duration: {fallback_duration:.2f}s",
            extra={"fallback_task_id": fallback_task_id, "original_task_id": original_task_id},
            exc_info=True
        )


def get_task_status(task_id: str) -> Optional[Dict[str, Any]]:
    """Get status of a specific task."""
    return _task_monitor.get_task_status(task_id)


def get_failure_metrics() -> Dict[str, int]:
    """Get failure metrics for monitoring."""
    return _task_monitor.get_failure_metrics()


async def process_batch_to_shards_unified(
    user_id: str,
    batch_content: Union[List[Dict], List[DamContent]],
    return_format: str = "tuples",
    enable_formation_check: bool = True,
    validate_convex_ids: bool = True
) -> Union[Dict[str, Any], List[Tuple[str, Any]]]:
    """
    UNIFIED batch processing function that handles all shard generation scenarios.
    
    This is the unified function that replaces all legacy batch processing functions.
    
    Args:
        user_id: User identifier
        batch_content: Either List[Dict] or List[DamContent] to process
        return_format: "dict" for success/error dict, "tuples" for List[Tuple[str, shard]]
        enable_formation_check: Whether to trigger formation eligibility check after processing
        validate_convex_ids: Whether to validate all shards were saved with valid Convex IDs
        
    Returns:
        Dict with success/error info OR List of (convex_id, shard) tuples based on return_format
        
    Raises:
        ValueError: If validate_convex_ids=True and any shard fails to save
    """
    processing_start = time.time()
    
    try:
        logger.info(f"[BATCH_PROCESSOR] 🔨 START - user: {user_id}, batch_size: {len(batch_content)}, return_format: {return_format}, enable_formation_check: {enable_formation_check}, validate_convex_ids: {validate_convex_ids}")
        
        # Handle different input types and convert to text
        content_type = "dict" if batch_content and isinstance(batch_content[0], dict) else "DamContent"
        logger.debug(f"[BATCH_PROCESSOR] 📋 Content type detected - user: {user_id}, type: {content_type}")
        
        # Extract context for project/widget linkage and source IDs for shard linkage
        context = {"project_id": None, "widget_id": None, "conversation_id": None}
        source_ids = []
        
        if batch_content and isinstance(batch_content[0], dict):
            # Raw dict content - extract 'content' field or stringify entire dict
            logger.debug(f"[BATCH_PROCESSOR] 🔄 Processing dict content - user: {user_id}")
            combined_text = "\n\n".join([
                content.get('content', str(content)) 
                for content in batch_content
            ])
            
            # Extract source IDs from serialized dict content (CRITICAL FIX)
            source_ids = [item.get('source_id') for item in batch_content if item.get('source_id')]
            logger.info(f"[BATCH_PROCESSOR] 🏷️ Source IDs extracted from dicts - user: {user_id}, source_ids: {source_ids}")
            
            # Extract context from serialized dict content
            context = {
                "project_id": batch_content[0].get('project_id') if batch_content else None,
                "widget_id": batch_content[0].get('widget_id') if batch_content else None,
                "conversation_id": batch_content[0].get('conversation_id') if batch_content else None
            }
            
            # Create simple metadata for raw dict content
            batch_metadata = {
                "batch_size": len(batch_content),
                "processed_at": time.time(),
                "user_id": user_id
            }
        else:
            # DamContent objects - use specialized functions for proper extraction
            logger.debug(f"[BATCH_PROCESSOR] 🔄 Processing DamContent objects - user: {user_id}")
            combined_text = combine_content_text(batch_content)
            batch_metadata = create_batch_metadata(batch_content)
            
            # Extract context from DamContent objects
            context = extract_context_from_batch(batch_content)
            source_ids = extract_source_ids_from_batch(batch_content)
            logger.info(f"[BATCH_PROCESSOR] 🏷️ Context extracted - user: {user_id}, context: {context}, source_ids: {source_ids}")
        
        text_length = len(combined_text)
        word_count = len(combined_text.split())
        logger.info(f"[BATCH_PROCESSOR] 📝 Content prepared - user: {user_id}, text_length: {text_length}, words: {word_count}, metadata: {batch_metadata}")
        
        # Check if we need to chunk this batch to prevent JSON generation issues
        if word_count > MAX_WORDS_PER_SHARD_EXTRACTION:
            logger.warning(
                f"[BATCH_PROCESSOR] ⚠️ LARGE BATCH - user: {user_id}, words: {word_count}, "
                f"limit: {MAX_WORDS_PER_SHARD_EXTRACTION}. Chunking for reliable processing..."
            )
            
            # Split batch_content into chunks (preserving item boundaries)
            chunk_size = max(1, len(batch_content) // ((word_count // MAX_WORDS_PER_SHARD_EXTRACTION) + 1))
            chunks = [batch_content[i:i + chunk_size] for i in range(0, len(batch_content), chunk_size)]
            
            logger.info(f"[BATCH_PROCESSOR] 🔪 Split into {len(chunks)} chunks - user: {user_id}, chunk_size: ~{chunk_size} items")
            
            all_shard_tuples = []
            shard_agent_start = time.time()
            
            for chunk_idx, chunk in enumerate(chunks, 1):
                # Prepare chunk text
                if chunk and isinstance(chunk[0], dict):
                    chunk_text = "\n\n".join([c.get('content', str(c)) for c in chunk])
                else:
                    chunk_text = combine_content_text(chunk)
                
                chunk_words = len(chunk_text.split())
                formatted_chunk = f"BATCH METADATA: {batch_metadata} (chunk {chunk_idx}/{len(chunks)})\n\n{chunk_text}"
                
                logger.info(
                    f"[BATCH_PROCESSOR] 🧠 Processing chunk {chunk_idx}/{len(chunks)} - "
                    f"user: {user_id}, items: {len(chunk)}, words: {chunk_words}"
                )
                
                # Extract source from first item's metadata for proper tagging
                chunk_source = None
                if chunk and not isinstance(chunk[0], dict):
                    # DamContent objects - extract source from metadata
                    first_item = chunk[0]
                    if hasattr(first_item, 'metadata') and first_item.metadata:
                        chunk_source = first_item.metadata.get('source')
                
                # Process chunk
                chunk_results = await process_batch_to_shards(
                    user_id=user_id,
                    batch_content=formatted_chunk,
                    source=chunk_source,  # Pass through source metadata (e.g. "chatgpt_import")
                    source_ids=source_ids,  # Pass through source IDs for shard linkage
                    project_id=context["project_id"],
                    widget_id=context["widget_id"],
                    conversation_id=context["conversation_id"]
                )
                
                all_shard_tuples.extend(chunk_results)
                logger.info(f"[BATCH_PROCESSOR] ✅ Chunk {chunk_idx}/{len(chunks)} complete - shards: {len(chunk_results)}")
            
            shard_tuples = all_shard_tuples
            shard_agent_duration = time.time() - shard_agent_start
            logger.info(
                f"[BATCH_PROCESSOR] ✅ ALL CHUNKS COMPLETE - user: {user_id}, "
                f"total_shards: {len(shard_tuples)}, duration: {shard_agent_duration:.2f}s"
            )
        else:
            # Normal processing for reasonable batch sizes
            formatted_content = f"BATCH METADATA: {batch_metadata}\n\n{combined_text}"
            logger.debug(f"[BATCH_PROCESSOR] ✅ Content formatted - user: {user_id}, total_length: {len(formatted_content)}")
            
            # Extract source from first item's metadata for proper tagging
            batch_source = None
            if batch_content and not isinstance(batch_content[0], dict):
                # DamContent objects - extract source from metadata
                first_item = batch_content[0]
                if hasattr(first_item, 'metadata') and first_item.metadata:
                    batch_source = first_item.metadata.get('source')
            
            # Process through shard agent with context
            logger.info(f"[BATCH_PROCESSOR] 🚀 Calling shard agent - user: {user_id}, source: {batch_source}, context: {context}")
            shard_agent_start = time.time()
            
            shard_tuples = await process_batch_to_shards(
                user_id=user_id,
                batch_content=formatted_content,
                source=batch_source,  # Pass through source metadata (e.g. "chatgpt_import")
                source_ids=source_ids,  # Pass through source IDs for shard linkage
                project_id=context["project_id"],
                widget_id=context["widget_id"],
                conversation_id=context["conversation_id"]
            )
            
            shard_agent_duration = time.time() - shard_agent_start
            logger.info(f"[BATCH_PROCESSOR] ✅ Shard agent complete - user: {user_id}, shards_generated: {len(shard_tuples)}, duration: {shard_agent_duration:.2f}s")
        
        # Validate Convex IDs if requested - fail fast if any shard wasn't saved
        if validate_convex_ids:
            logger.debug(f"[BATCH_PROCESSOR] 🔍 Validating Convex IDs - user: {user_id}, validate_convex_ids: {validate_convex_ids}")
            for i, (convex_id, shard) in enumerate(shard_tuples):
                if not convex_id:
                    error_msg = f"Shard {i} was not saved properly - no Convex ID returned"
                    logger.error(f"[BATCH_PROCESSOR] ❌ VALIDATION_FAILED - user: {user_id}, {error_msg}")
                    raise ValueError(error_msg)
            logger.debug(f"[BATCH_PROCESSOR] ✅ All Convex IDs validated - user: {user_id}")
        
        # Filter out shards without Convex IDs (when validation is disabled)
        valid_shards = []
        invalid_count = 0
        for i, (convex_id, shard) in enumerate(shard_tuples):
            if convex_id:
                valid_shards.append((convex_id, shard))
                logger.debug(f"[BATCH_PROCESSOR] ✅ Valid shard {i} - user: {user_id}, convex_id: {convex_id}")
            else:
                invalid_count += 1
                logger.warning(f"[BATCH_PROCESSOR] ⚠️ Invalid shard {i} - user: {user_id}, no Convex ID")
        
        success_count = len(valid_shards)
        logger.info(f"[BATCH_PROCESSOR] 📊 Shard validation complete - user: {user_id}, valid: {success_count}, invalid: {invalid_count}, total: {len(shard_tuples)}")
     
        # Trigger formation eligibility check if enabled and we have successful shards
        if enable_formation_check and success_count > 0:
            logger.info(f"[BATCH_PROCESSOR] 🔄 Starting formation eligibility check - user: {user_id}, success_count: {success_count}")
            
            # Embeddings are now guaranteed to be available due to shard creation synchronization
            logger.info(f"[BATCH_PROCESSOR] ✅ Shards created with embeddings - triggering formation...")
            
            # Enqueue formation job to async queue (non-blocking)
            try:
                from app.background_jobs.job_triggers import trigger_crystal_formation
                
                # Fire-and-forget - enqueue job without awaiting
                asyncio.create_task(
                    trigger_crystal_formation(
                        user_id=user_id,
                        trigger_source="dam"
                    )
                )
                logger.info(f"[BATCH_PROCESSOR] ✅ Formation job enqueued after embedding delay - user: {user_id}")
            except Exception as e:
                logger.error(f"[BATCH_PROCESSOR] ❌ Failed to enqueue formation job - user: {user_id}, error: {e}")
                
        elif enable_formation_check and success_count == 0:
            logger.warning(f"[BATCH_PROCESSOR] ⚠️ Formation check skipped - user: {user_id}, reason: no successful shards, success_count: {success_count}")
        else:
            logger.debug(f"[BATCH_PROCESSOR] ℹ️ Formation check disabled - user: {user_id}, enable_formation_check: {enable_formation_check}")
        
        processing_duration = time.time() - processing_start
        
        # Return in requested format - dict for API responses, tuples for internal use
        if return_format == "dict":
            logger.debug(f"[BATCH_PROCESSOR] 📤 Converting to dict format - user: {user_id}")
            # Convert shards to dict format for API responses
            shard_dicts = ShardDictConverter.shards_to_dicts(valid_shards, user_id)
            
            result = {
                "success": True,
                "shards": shard_dicts,
                "shard_count": success_count,
                "processed_items": len(batch_content)
            }
            logger.info(f"[BATCH_PROCESSOR] ✅ COMPLETE (dict) - user: {user_id}, duration: {processing_duration:.2f}s, shard_count: {success_count}")
            return result
        else:
            logger.info(f"[BATCH_PROCESSOR] ✅ COMPLETE (tuples) - user: {user_id}, duration: {processing_duration:.2f}s, shard_count: {success_count}")
            # Return raw tuples format for internal processing
            return valid_shards
        
    except Exception as e:
        processing_duration = time.time() - processing_start
        logger.error(
            f"[BATCH_PROCESSOR] ❌ ERROR - user: {user_id}, "
            f"error: {str(e)}, error_type: {type(e).__name__}, "
            f"duration: {processing_duration:.2f}s",
            exc_info=True
        )
        
        if return_format == "dict":
            # Return error dict for API responses
            return {
                "success": False,
                "error": str(e),
                "shards": [],
                "shard_count": 0
            }
        else:
            # For tuple format, re-raise the exception to propagate up
            raise


def get_active_fallback_timers() -> int:
    """Get count of active fallback timers for monitoring."""
    return _fallback_timer_manager.get_active_count()


def get_task_monitoring_summary() -> Dict[str, Any]:
    """
    Get comprehensive task monitoring summary for system health checks.
    
    Returns:
        Dict containing task metrics, failure counts, and active timers
    """
    failure_metrics = get_failure_metrics()
    active_timers = get_active_fallback_timers()
    
    # Aggregate all monitoring data for health dashboard
    return {
        "failure_metrics": failure_metrics,
        "active_fallback_timers": active_timers,
        "total_tasks_tracked": len(_task_monitor._task_status),
        "monitoring_enabled": True
    }


def update_stats_after_processing(
    stats: dict,
    batch_size: int,
    batch_tokens: int,
    batch_words: int
) -> None:
    """Update statistics after successful processing."""
    # Increment all cumulative counters for performance monitoring
    stats["total_processed"] = stats.get("total_processed", 0) + batch_size
    stats["total_tokens_processed"] = stats.get("total_tokens_processed", 0) + batch_tokens
    stats["total_words_processed"] = stats.get("total_words_processed", 0) + batch_words
    stats["total_batches"] = stats.get("total_batches", 0) + 1
