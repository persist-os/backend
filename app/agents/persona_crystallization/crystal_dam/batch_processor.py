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

logger = logging.getLogger(__name__)

# Global timer manager for fallback scheduling
_fallback_timer_manager = TimerManager()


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
            self._failure_metrics["total_failures"] += 1
        elif status == TaskStatus.RETRYING:
            self._failure_metrics["retry_failures"] += 1
        elif status == TaskStatus.SCHEDULED_FALLBACK:
            self._failure_metrics["fallback_scheduled"] += 1
    
    def increment_attempts(self, task_id: str) -> int:
        """Increment and return attempt count for a task."""
        if task_id in self._task_status:
            self._task_status[task_id]["attempts"] += 1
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
    
    _task_monitor.track_task(task_id, user_id, TaskStatus.PENDING)
    
    logger.info(f"🚀 [ROBUST TASK] Starting formation eligibility check for user {user_id} (task_id: {task_id})")
    
    for attempt in range(1, max_retries + 1):
        try:
            _task_monitor.track_task(task_id, user_id, TaskStatus.RUNNING)
            attempt_count = _task_monitor.increment_attempts(task_id)
            
            # Apply exponential backoff: 2s, 4s, 8s delays for retries
            if attempt > 1:
                _task_monitor.track_task(task_id, user_id, TaskStatus.RETRYING)
                delay = base_delay * (2 ** (attempt - 2))  # Exponential backoff: 2^0, 2^1, 2^2
                logger.info(f"🔄 [ROBUST TASK] Retry attempt {attempt}/{max_retries} for user {user_id} after {delay}s delay")
                await asyncio.sleep(delay)
            
            logger.info(f"🔍 [ROBUST TASK] Checking formation eligibility for user {user_id} (attempt {attempt}/{max_retries})")
            
            result = await FormationCheckUtility.check_formation_eligibility(user_id)
            
            # Success - log and track completion
            _task_monitor.track_task(task_id, user_id, TaskStatus.COMPLETED)
            
            if result.get("triggered", False):
                logger.info(f"✅ [ROBUST TASK] Formation triggered for user {user_id} on attempt {attempt}")
            else:
                logger.debug(f"ℹ️ [ROBUST TASK] Formation not triggered for user {user_id}: {result.get('reason', 'unknown')}")
            
            return {
                "status": "success",
                "task_id": task_id,
                "attempts": attempt_count,
                "result": result,
                "user_id": user_id
            }
            
        except asyncio.CancelledError:
            logger.warning(f"⚠️ [ROBUST TASK] Formation eligibility check cancelled for user {user_id} (attempt {attempt})")
            _task_monitor.track_task(task_id, user_id, TaskStatus.CANCELLED)
            
            # Graceful recovery: if cancelled early, try to continue with next attempt
            if attempt < max_retries:
                logger.info(f"🔄 [ROBUST TASK] Attempting graceful recovery from cancellation for user {user_id}")
                await asyncio.sleep(min(2 ** attempt, 30))  # Exponential backoff with 30s cap
                continue
            
            # Final cancellation - re-raise to propagate up the call stack
            logger.error(f"❌ [ROBUST TASK] Final cancellation for user {user_id} after {attempt} attempts")
            raise  # Re-raise cancellation
            
        except Exception as e:
            error_context = {
                "user_id": user_id,
                "task_id": task_id,
                "attempt": attempt,
                "max_retries": max_retries,
                "error_type": type(e).__name__,
                "error_message": str(e)
            }
            
            logger.error(
                f"❌ [ROBUST TASK] Error in formation eligibility check for user {user_id} "
                f"(attempt {attempt}/{max_retries}): {str(e)}",
                extra={"error_context": error_context},
                exc_info=True
            )
            
            # Last attempt failed - schedule fallback execution for later
            if attempt == max_retries:
                logger.error(
                    f"💥 [ROBUST TASK] All retry attempts failed for user {user_id}. "
                    f"Scheduling fallback check in {fallback_delay} seconds"
                )
                
                # Schedule fallback using timer manager
                _task_monitor.track_task(task_id, user_id, TaskStatus.SCHEDULED_FALLBACK)
                
                try:
                    # Create unique fallback user_id to avoid conflicts with main timer
                    _fallback_timer_manager.start_timer(
                        user_id=f"fallback_{user_id}_{task_id}",
                        wait_seconds=fallback_delay,
                        callback=lambda _: _fallback_formation_check(user_id, task_id)
                    )
                    
                    logger.info(f"⏰ [ROBUST TASK] Fallback scheduled for user {user_id} in {fallback_delay}s")
                    
                except Exception as fallback_error:
                    logger.error(
                        f"🚨 [ROBUST TASK] Failed to schedule fallback for user {user_id}: {fallback_error}",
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
    
    try:
        logger.info(f"⏰ [FALLBACK TASK] Executing delayed formation eligibility check for user {user_id}")
        
        result = await FormationCheckUtility.check_formation_eligibility(user_id)
        
        if result.get("triggered", False):
            logger.info(f"✅ [FALLBACK TASK] Formation triggered for user {user_id} via fallback")
        else:
            logger.debug(f"ℹ️ [FALLBACK TASK] Formation not triggered for user {user_id} via fallback: {result.get('reason', 'unknown')}")
            
    except Exception as e:
        logger.error(
            f"❌ [FALLBACK TASK] Error in fallback formation eligibility check for user {user_id}: {str(e)}",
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
    try:
        logger.info(f"🔨 [BATCH PROCESSOR] Starting unified shard generation for user {user_id}")
        logger.info(f"🔨 [BATCH PROCESSOR] Processing {len(batch_content)} content items")
        
        # Handle different input types and convert to text
        if batch_content and isinstance(batch_content[0], dict):
            # Raw dict content - extract 'content' field or stringify entire dict
            combined_text = "\n\n".join([
                content.get('content', str(content)) 
                for content in batch_content
            ])
            
            # Create simple metadata for raw dict content
            batch_metadata = {
                "batch_size": len(batch_content),
                "processed_at": time.time(),
                "user_id": user_id
            }
        else:
            # DamContent objects - use specialized functions for proper extraction
            combined_text = combine_content_text(batch_content)
            batch_metadata = create_batch_metadata(batch_content)
        
        # Format content with metadata
        formatted_content = f"BATCH METADATA: {batch_metadata}\n\n{combined_text}"
        
        # Process through shard agent
        shard_tuples = await process_batch_to_shards(user_id, formatted_content)
        
        # Validate Convex IDs if requested - fail fast if any shard wasn't saved
        if validate_convex_ids:
            for i, (convex_id, shard) in enumerate(shard_tuples):
                if not convex_id:
                    raise ValueError(f"Shard {i} was not saved properly - no Convex ID returned")
        
        # Filter out shards without Convex IDs (when validation is disabled)
        valid_shards = []
        for convex_id, shard in shard_tuples:
            if convex_id:
                valid_shards.append((convex_id, shard))
            else:
                logger.warning(f"⚠️ [BATCH PROCESSOR] Shard was not saved properly - no Convex ID returned")
        
        success_count = len(valid_shards)
        logger.info(f"✅ [BATCH PROCESSOR] Created {success_count} shards from {len(batch_content)} content items")
     
        # Trigger formation eligibility check if enabled and we have successful shards
        if enable_formation_check and success_count > 0:
            # Fire-and-forget task - don't await to avoid blocking batch processing
            task = asyncio.create_task(robust_formation_eligibility_check(user_id))
            
            # Add task completion monitoring for debugging
            def task_completion_callback(completed_task):
                """Handle task completion and any errors."""
                try:
                    if completed_task.exception():
                        logger.error(f"❌ [BATCH PROCESSOR] Formation eligibility task failed for user {user_id}: {completed_task.exception()}")
                    else:
                        logger.debug(f"✅ [BATCH PROCESSOR] Formation eligibility task completed successfully for user {user_id}")
                except Exception as e:
                    logger.error(f"❌ [BATCH PROCESSOR] Error in task completion callback for user {user_id}: {e}")
            
            task.add_done_callback(task_completion_callback)
            logger.debug(f"🔄 [BATCH PROCESSOR] Started robust formation eligibility check task for user {user_id}")
        
        # Return in requested format - dict for API responses, tuples for internal use
        if return_format == "dict":
            # Convert shards to dict format for API responses
            shard_dicts = ShardDictConverter.shards_to_dicts(valid_shards, user_id)
            
            return {
                "success": True,
                "shards": shard_dicts,
                "shard_count": success_count,
                "processed_items": len(batch_content)
            }
        else:
            # Return raw tuples format for internal processing
            return valid_shards
        
    except Exception as e:
        logger.error(f"❌ [BATCH PROCESSOR] Error in unified shard generation: {str(e)}")
        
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
    stats["total_processed"] += batch_size
    stats["total_tokens_processed"] += batch_tokens
    stats["total_words_processed"] += batch_words
    stats["total_batches"] += 1
