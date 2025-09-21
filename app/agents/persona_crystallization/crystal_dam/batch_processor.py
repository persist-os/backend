"""
Batch processing utilities for crystal dam.
"""
import asyncio
import logging
import time
from typing import List, Tuple, Dict, Any, Optional
from enum import Enum
from app.models.crystal_dam_models import DamContent
from app.agents.persona_crystallization.shard_formation.shard_agent import process_batch_to_shards
from .dam_storage import combine_content_text, create_batch_metadata
from .timer_manager import TimerManager

logger = logging.getLogger(__name__)

# Global timer manager for fallback scheduling
_fallback_timer_manager = TimerManager()


class TaskStatus(Enum):
    """Task execution status for monitoring."""
    PENDING = "pending"
    RUNNING = "running" 
    COMPLETED = "completed"
    FAILED = "failed"
    RETRYING = "retrying"
    SCHEDULED_FALLBACK = "scheduled_fallback"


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
        self._task_status[task_id] = {
            "user_id": user_id,
            "status": status.value,
            "timestamp": time.time(),
            "attempts": self._task_status.get(task_id, {}).get("attempts", 0)
        }
        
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
            
            if attempt > 1:
                _task_monitor.track_task(task_id, user_id, TaskStatus.RETRYING)
                delay = base_delay * (2 ** (attempt - 2))  # Exponential backoff
                logger.info(f"🔄 [ROBUST TASK] Retry attempt {attempt}/{max_retries} for user {user_id} after {delay}s delay")
                await asyncio.sleep(delay)
            
            # Import here to avoid circular imports
            from app.agents.persona_crystallization.formation_orchestrator import formation_orchestrator
            
            logger.info(f"🔍 [ROBUST TASK] Checking formation eligibility for user {user_id} (attempt {attempt}/{max_retries})")
            
            # Add a small delay to ensure shards are fully saved before checking
            await asyncio.sleep(2.0)
            
            result = await formation_orchestrator.check_and_trigger_formation(user_id)
            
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
            _task_monitor.track_task(task_id, user_id, TaskStatus.FAILED)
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
            
            # If this is the last attempt, implement fallback
            if attempt == max_retries:
                logger.error(
                    f"💥 [ROBUST TASK] All retry attempts failed for user {user_id}. "
                    f"Scheduling fallback check in {fallback_delay} seconds"
                )
                
                # Schedule fallback using timer manager
                _task_monitor.track_task(task_id, user_id, TaskStatus.SCHEDULED_FALLBACK)
                
                try:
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
        
        # Import here to avoid circular imports
        from app.agents.persona_crystallization.formation_orchestrator import formation_orchestrator
        
        result = await formation_orchestrator.check_and_trigger_formation(user_id)
        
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


async def process_batch_to_shards_with_validation(
    user_id: str, 
    batch_content: List[DamContent]
) -> List[Tuple[str, any]]:
    """Process batch content to shards with validation."""
    combined_content = combine_content_text(batch_content)
    batch_metadata = create_batch_metadata(batch_content)
    
    formatted_content = f"BATCH METADATA: {batch_metadata}\n\n{combined_content}"
    
    shards = await process_batch_to_shards(user_id, formatted_content)
    
    # Validate all shards were saved
    for i, (convex_id, shard) in enumerate(shards):
        if not convex_id:
            raise ValueError(f"Shard {i} was not saved properly - no Convex ID returned")
    
    # After successful shard generation, check if user is eligible for crystal formation
    # Using robust error handling with retry logic and fallback scheduling
    task = asyncio.create_task(robust_formation_eligibility_check(user_id))
    
    # Add task completion monitoring to prevent fire-and-forget issues
    def task_completion_callback(completed_task):
        """Handle task completion and any errors."""
        try:
            if completed_task.exception():
                logger.error(f"❌ [BATCH PROCESSOR] Formation eligibility task failed for user {user_id}: {completed_task.exception()}")
                # Task monitor already handles failure tracking in robust_formation_eligibility_check
            else:
                logger.debug(f"✅ [BATCH PROCESSOR] Formation eligibility task completed successfully for user {user_id}")
        except Exception as e:
            logger.error(f"❌ [BATCH PROCESSOR] Error in task completion callback for user {user_id}: {e}")
    
    task.add_done_callback(task_completion_callback)
    
    logger.debug(f"🔄 [BATCH PROCESSOR] Started robust formation eligibility check task for user {user_id} with monitoring")
    
    return shards


async def check_formation_eligibility_after_shards(user_id: str):
    """
    DEPRECATED: Use robust_formation_eligibility_check instead.
    
    Legacy function kept for backward compatibility.
    Check if user is eligible for crystal formation after generating new shards.
    This runs asynchronously to avoid blocking the dam processing.
    """
    logger.warning(f"⚠️ [DEPRECATED] Using legacy check_formation_eligibility_after_shards for user {user_id}. Consider using robust_formation_eligibility_check instead.")
    
    try:
        # Import here to avoid circular imports
        from app.agents.persona_crystallization.formation_orchestrator import formation_orchestrator
        
        logger.info(f"🔍 [DAM PROCESSOR] Checking formation eligibility for user {user_id} after shard generation")
        
        # Add a small delay to ensure shards are fully saved before checking
        await asyncio.sleep(2.0)
        
        result = await formation_orchestrator.check_and_trigger_formation(user_id)
        
        if result.get("triggered", False):
            logger.info(f"✅ [DAM PROCESSOR] Formation triggered for user {user_id}")
        else:
            logger.debug(f"ℹ️ [DAM PROCESSOR] Formation not triggered for user {user_id}: {result.get('reason', 'unknown')}")
            
    except Exception as e:
        logger.error(f"❌ [DAM PROCESSOR] Error checking formation eligibility for user {user_id}: {str(e)}")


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
    stats["total_processed"] += batch_size
    stats["total_tokens_processed"] += batch_tokens
    stats["total_words_processed"] += batch_words
    stats["total_batches"] += 1
