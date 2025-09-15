"""
Storage utilities for insight crystallization.

This module contains utilities for storing and updating crystallized insights
in Convex with robust error handling and retry logic.
"""

import asyncio
import logging
from typing import Optional, Dict, Any
from app.models.persona_crystallization import CrystallizedInsight
from app.convex_toolkit.api.persona_crystallization_convex import (
    store_crystallized_insights, ConvexStorageError
)
from app.convex_toolkit.api.base import call_convex_api


logger = logging.getLogger(__name__)


class CrystallizationStorageError(Exception):
    """Custom exception for crystallization storage errors with context"""
    def __init__(self, message: str, operation: str, insight_id: Optional[str] = None, 
                 original_error: Optional[Exception] = None, recoverable: bool = True):
        super().__init__(message)
        self.operation = operation
        self.insight_id = insight_id
        self.original_error = original_error
        self.recoverable = recoverable


async def store_insight_with_retry(
    insight: CrystallizedInsight,
    max_attempts: int = 3,
    backoff_factor: float = 2.0
) -> Dict[str, Any]:
    """
    Store a new crystallized insight in Convex with robust error handling.
    
    Args:
        insight: The insight to store
        max_attempts: Maximum number of retry attempts
        backoff_factor: Exponential backoff factor for retries
        
    Returns:
        Dictionary with success status and any error messages
        
    Raises:
        CrystallizationStorageError: If storage fails after all attempts
    """
    operation = "store_insight"
    logger.info(f"Storing new insight {insight.insight_id} for user {insight.user_id}")
    
    attempt = 0
    last_error = None
    
    while attempt < max_attempts:
        attempt += 1
        try:
            # Use enhanced Convex service for storing insights
            result = await store_crystallized_insights(
                user_id=insight.user_id,
                insights=[insight]
            )
            
            if result.get("success", False):
                logger.info(f"Successfully stored insight {insight.insight_id} on attempt {attempt}")
                return {"success": True, "insight_id": insight.insight_id}
            else:
                error_msg = result.get("message", "Unknown error storing insight")
                last_error = error_msg
                
        except ConvexStorageError as e:
            last_error = f"ConvexStorageError: {str(e)}"
            # Check if error is recoverable
            if _is_recoverable_error(str(e)):
                logger.warning(f"Recoverable error on attempt {attempt}/{max_attempts}: {last_error}")
                if attempt < max_attempts:
                    await asyncio.sleep(min(backoff_factor ** attempt, 10))
                    continue
            else:
                # Non-recoverable error, don't retry
                break
                
        except Exception as e:
            last_error = f"Unexpected error: {str(e)}"
            logger.error(f"Unexpected error storing insight {insight.insight_id}: {str(e)}", exc_info=True)
            break
    
    # All attempts failed
    recoverable = _is_recoverable_error(last_error) if last_error else False
    
    raise CrystallizationStorageError(
        f"Failed to store insight {insight.insight_id} after {max_attempts} attempts: {last_error}",
        operation=operation,
        insight_id=insight.insight_id,
        recoverable=recoverable
    )


async def update_insight_with_retry(
    insight: CrystallizedInsight,
    max_attempts: int = 3,
    backoff_factor: float = 2.0
) -> Dict[str, Any]:
    """
    Update an existing crystallized insight in Convex with robust error handling.
    
    Args:
        insight: The insight to update
        max_attempts: Maximum number of retry attempts
        backoff_factor: Exponential backoff factor for retries
        
    Returns:
        Dictionary with success status and any error messages
        
    Raises:
        CrystallizationStorageError: If update fails after all attempts
    """
    operation = "update_insight"
    logger.info(f"Updating insight {insight.insight_id} for user {insight.user_id}")
    
    attempt = 0
    last_error = None
    
    while attempt < max_attempts:
        attempt += 1
        try:
            # Convert insight to dict for API call
            insight_data = insight.dict()
            
            # Use the generic mutation method for updating insights
            await call_convex_api(
                path=f"api/persona-crystallization/insights/{insight.insight_id}",
                method="PUT",
                args=insight_data,
                timeout=30
            )
            
            logger.info(f"Successfully updated insight {insight.insight_id} on attempt {attempt}")
            return {"success": True, "insight_id": insight.insight_id}
            
        except ConvexStorageError as e:
            last_error = f"ConvexStorageError: {str(e)}"
            # Check if error is recoverable
            if _is_recoverable_error(str(e)):
                logger.warning(f"Recoverable error on attempt {attempt}/{max_attempts}: {last_error}")
                if attempt < max_attempts:
                    await asyncio.sleep(min(backoff_factor ** attempt, 10))
                    continue
            else:
                # Non-recoverable error, don't retry
                break
                
        except Exception as e:
            last_error = f"Unexpected error: {str(e)}"
            logger.error(f"Unexpected error updating insight {insight.insight_id}: {str(e)}", exc_info=True)
            break
    
    # All attempts failed
    recoverable = _is_recoverable_error(last_error) if last_error else False
    
    raise CrystallizationStorageError(
        f"Failed to update insight {insight.insight_id} after {max_attempts} attempts: {last_error}",
        operation=operation,
        insight_id=insight.insight_id,
        recoverable=recoverable
    )


def _is_recoverable_error(error_message: str) -> bool:
    """
    Determine if an error is recoverable and worth retrying.
    
    Args:
        error_message: The error message to analyze
        
    Returns:
        True if the error is recoverable, False otherwise
    """
    if not error_message:
        return False
        
    error_lower = error_message.lower()
    recoverable_indicators = [
        "timeout",
        "connection",
        "rate limit",
        "temporary",
        "retry",
        "network"
    ]
    
    return any(indicator in error_lower for indicator in recoverable_indicators)


async def batch_store_insights(
    insights: list[CrystallizedInsight],
    max_attempts: int = 3,
    batch_size: int = 10
) -> Dict[str, Any]:
    """
    Store multiple insights in batches with error handling.
    
    Args:
        insights: List of insights to store
        max_attempts: Maximum retry attempts per insight
        batch_size: Number of insights to process in each batch
        
    Returns:
        Dictionary with success/failure statistics
    """
    results = {
        "total": len(insights),
        "successful": 0,
        "failed": 0,
        "errors": []
    }
    
    # Process insights in batches
    for i in range(0, len(insights), batch_size):
        batch = insights[i:i + batch_size]
        
        for insight in batch:
            try:
                await store_insight_with_retry(insight, max_attempts)
                results["successful"] += 1
            except CrystallizationStorageError as e:
                results["failed"] += 1
                results["errors"].append({
                    "insight_id": insight.insight_id,
                    "error": str(e),
                    "recoverable": e.recoverable
                })
                logger.error(f"Failed to store insight {insight.insight_id}: {str(e)}")
    
    return results


async def verify_insight_storage(insight_id: str, user_id: str) -> bool:
    """
    Verify that an insight was successfully stored.
    
    Args:
        insight_id: ID of the insight to verify
        user_id: User ID who owns the insight
        
    Returns:
        True if insight exists in storage, False otherwise
    """
    try:
        # Use existing get_user_insights to verify storage
        from app.convex_toolkit.api.persona_crystallization_convex import get_user_insights
        
        insights = await get_user_insights(user_id)
        return any(insight.insight_id == insight_id for insight in insights)
        
    except Exception as e:
        logger.warning(f"Error verifying insight storage for {insight_id}: {str(e)}")
        return False
