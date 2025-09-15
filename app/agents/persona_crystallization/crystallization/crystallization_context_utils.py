"""
Context tracking and rollback utilities for insight crystallization.

This module contains utilities for tracking operations and handling rollbacks
during the crystallization process.
"""

import time
import logging
from typing import List, Dict, Any
from dataclasses import dataclass, field
from app.convex_toolkit.api.base import call_convex_api


logger = logging.getLogger(__name__)


@dataclass
class CrystallizationContext:
    """Context for tracking operations and rollback state"""
    user_id: str
    operation_id: str
    stored_insights: List[str] = field(default_factory=list)
    updated_insights: List[str] = field(default_factory=list)
    failed_operations: List[Dict[str, Any]] = field(default_factory=list)
    start_time: float = field(default_factory=time.time)
    
    def add_stored_insight(self, insight_id: str) -> None:
        """Track a successfully stored insight for potential rollback"""
        self.stored_insights.append(insight_id)
    
    def add_updated_insight(self, insight_id: str) -> None:
        """Track a successfully updated insight for potential rollback"""
        self.updated_insights.append(insight_id)
    
    def add_failed_operation(self, operation: str, insight_id: str, error: str) -> None:
        """Track a failed operation for analysis and retry"""
        self.failed_operations.append({
            "operation": operation,
            "insight_id": insight_id,
            "error": error,
            "timestamp": time.time()
        })
    
    def get_operation_duration(self) -> float:
        """Get the duration of the current operation in seconds"""
        return time.time() - self.start_time
    
    def get_success_statistics(self) -> Dict[str, Any]:
        """Get statistics about successful operations"""
        total_successful = len(self.stored_insights) + len(self.updated_insights)
        total_failed = len(self.failed_operations)
        total_operations = total_successful + total_failed
        
        return {
            "total_operations": total_operations,
            "successful_operations": total_successful,
            "failed_operations": total_failed,
            "success_rate": total_successful / total_operations if total_operations > 0 else 0.0,
            "stored_insights": len(self.stored_insights),
            "updated_insights": len(self.updated_insights),
            "operation_duration": self.get_operation_duration()
        }


async def rollback_operations(context: CrystallizationContext, max_rollback_attempts: int = 3) -> bool:
    """
    Attempt to rollback operations that were successful but part of a failed batch.
    
    Args:
        context: The crystallization context with operation tracking
        max_rollback_attempts: Maximum number of rollback attempts per insight
        
    Returns:
        True if all rollbacks succeeded, False if any failed
    """
    rollback_success = True
    
    logger.warning(f"Attempting rollback for operation {context.operation_id}")
    
    # Rollback stored insights (delete them)
    for insight_id in context.stored_insights:
        success = await _rollback_stored_insight(
            insight_id, 
            context.user_id, 
            max_rollback_attempts
        )
        if not success:
            rollback_success = False
    
    # Note: For updated insights, we would need to store the previous state
    # This is a limitation of the current design - consider implementing
    # insight versioning for full rollback capability
    
    if context.updated_insights:
        logger.warning(
            f"Cannot fully rollback {len(context.updated_insights)} updated insights - "
            "consider implementing insight versioning"
        )
    
    return rollback_success


async def _rollback_stored_insight(insight_id: str, user_id: str, max_attempts: int) -> bool:
    """
    Rollback a single stored insight with retry logic.
    
    Args:
        insight_id: ID of the insight to rollback
        user_id: User ID who owns the insight
        max_attempts: Maximum number of rollback attempts
        
    Returns:
        True if rollback succeeded, False otherwise
    """
    for attempt in range(1, max_attempts + 1):
        try:
            await call_convex_api(
                path=f"api/persona-crystallization/insights/{insight_id}/delete",
                method="DELETE",
                args={"user_id": user_id},
                timeout=15
            )
            logger.info(f"Rolled back stored insight {insight_id} on attempt {attempt}")
            return True
            
        except Exception as e:
            logger.warning(f"Failed to rollback insight {insight_id} on attempt {attempt}: {str(e)}")
            if attempt == max_attempts:
                logger.error(f"Failed to rollback insight {insight_id} after {max_attempts} attempts")
                return False
    
    return False


def should_accept_partial_failure(
    context: CrystallizationContext, 
    partial_failure_threshold: float = 0.7
) -> bool:
    """
    Determine if partial failure is acceptable based on success rate.
    
    Args:
        context: The crystallization context with operation tracking
        partial_failure_threshold: Minimum success rate to accept partial failure
        
    Returns:
        True if partial failure is acceptable, False otherwise
    """
    stats = context.get_success_statistics()
    success_rate = stats["success_rate"]
    
    if success_rate >= partial_failure_threshold:
        logger.info(
            f"Accepting partial success: {stats['successful_operations']}/"
            f"{stats['total_operations']} operations succeeded ({success_rate:.2%})"
        )
        return True
    else:
        logger.warning(
            f"Partial failure below threshold: {stats['successful_operations']}/"
            f"{stats['total_operations']} operations succeeded ({success_rate:.2%})"
        )
        return False


async def handle_partial_failure(
    context: CrystallizationContext, 
    partial_failure_threshold: float = 0.7,
    max_rollback_attempts: int = 3
) -> bool:
    """
    Handle partial failure by determining if it's acceptable or if rollback is needed.
    
    Args:
        context: The crystallization context with operation tracking
        partial_failure_threshold: Minimum success rate to accept partial failure
        max_rollback_attempts: Maximum number of rollback attempts per insight
        
    Returns:
        True if the operation can continue (partial success accepted), False otherwise
    """
    if should_accept_partial_failure(context, partial_failure_threshold):
        return True
    
    # Attempt rollback
    rollback_success = await rollback_operations(context, max_rollback_attempts)
    if not rollback_success:
        logger.error(
            f"Rollback failed for operation {context.operation_id} - "
            "manual intervention may be required"
        )
    
    return False


def create_crystallization_context(user_id: str, operation_type: str = "crystallization") -> CrystallizationContext:
    """
    Create a new crystallization context for tracking operations.
    
    Args:
        user_id: ID of the user performing the operation
        operation_type: Type of operation being performed
        
    Returns:
        New CrystallizationContext instance
    """
    import uuid
    operation_id = f"{operation_type}_{user_id}_{uuid.uuid4().hex[:8]}"
    
    return CrystallizationContext(
        user_id=user_id,
        operation_id=operation_id
    )


def log_context_summary(context: CrystallizationContext) -> None:
    """
    Log a summary of the crystallization context for debugging.
    
    Args:
        context: The crystallization context to summarize
    """
    stats = context.get_success_statistics()
    
    logger.info(f"Context Summary for {context.operation_id}:")
    logger.info(f"  Duration: {stats['operation_duration']:.2f}s")
    logger.info(f"  Total Operations: {stats['total_operations']}")
    logger.info(f"  Successful: {stats['successful_operations']} ({stats['success_rate']:.2%})")
    logger.info(f"  Failed: {stats['failed_operations']}")
    logger.info(f"  Stored Insights: {stats['stored_insights']}")
    logger.info(f"  Updated Insights: {stats['updated_insights']}")
    
    if context.failed_operations:
        logger.warning("Failed Operations:")
        for failure in context.failed_operations:
            logger.warning(f"  {failure['operation']} - {failure['insight_id']}: {failure['error']}")
