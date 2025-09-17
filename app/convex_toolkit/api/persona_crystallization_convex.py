"""
Convex API integration for Persona Crystallization System.

This module provides functions to store traces and insights in Convex backend
with enhanced error handling, transaction safety, and retry mechanisms.
"""

import asyncio
import logging
import time
from typing import List, Dict, Any, Optional, Set, Tuple
from dataclasses import dataclass, field

from .base import call_convex_api, call_convex_api_custom_query
from app.models.persona_crystallization import PersonaTrace, CrystallizedInsight

logger = logging.getLogger(__name__)


@dataclass
class StorageTransaction:
    """Context for managing transactional storage operations"""
    transaction_id: str
    user_id: str
    stored_trace_ids: Set[str] = field(default_factory=set)
    stored_insight_ids: Set[str] = field(default_factory=set)
    failed_operations: List[Dict[str, Any]] = field(default_factory=list)
    start_time: float = field(default_factory=time.time)
    
    def record_stored_trace(self, trace_id: str) -> None:
        """Record a successfully stored trace"""
        self.stored_trace_ids.add(trace_id)
    
    def record_stored_insight(self, insight_id: str) -> None:
        """Record a successfully stored insight"""
        self.stored_insight_ids.add(insight_id)
    
    def record_failure(self, operation: str, item_id: str, error: str) -> None:
        """Record a failed operation"""
        self.failed_operations.append({
            "operation": operation,
            "item_id": item_id,
            "error": error,
            "timestamp": time.time()
        })


class ConvexStorageError(Exception):
    """Custom exception for Convex storage errors"""
    def __init__(self, message: str, operation: str, item_id: Optional[str] = None,
                 recoverable: bool = True, original_error: Optional[Exception] = None):
        super().__init__(message)
        self.operation = operation
        self.item_id = item_id
        self.recoverable = recoverable
        self.original_error = original_error
        self.timestamp = time.time()


async def _retry_with_exponential_backoff(
    operation_func,
    operation_name: str,
    max_retries: int = 3,
    base_delay: float = 1.0,
    max_delay: float = 30.0,
    jitter: bool = True
) -> Any:
    """Retry operation with exponential backoff and jitter"""
    
    last_exception = None
    
    for attempt in range(max_retries + 1):
        try:
            return await operation_func()
        except Exception as e:
            last_exception = e
            
            # Check if error is retryable
            error_str = str(e).lower()
            is_retryable = any(keyword in error_str for keyword in [
                'timeout', 'connection', 'rate limit', 'server error', '503', '502', '504'
            ])
            
            if not is_retryable or attempt >= max_retries:
                logger.error(f"{operation_name} failed after {attempt + 1} attempts: {e}")
                raise e
            
            # Calculate delay with exponential backoff
            delay = min(base_delay * (2 ** attempt), max_delay)
            
            # Add jitter to prevent thundering herd
            if jitter:
                import random
                delay *= (0.5 + random.random() * 0.5)
            
            logger.warning(f"{operation_name} attempt {attempt + 1} failed: {e}. Retrying in {delay:.2f}s")
            await asyncio.sleep(delay)
    
    # Should never reach here, but just in case
    raise last_exception


async def store_persona_traces_atomic(
    user_id: str,
    conversation_id: str,
    traces: List[PersonaTrace],
    transaction: Optional[StorageTransaction] = None
) -> Dict[str, Any]:
    """
    Store persona traces in Convex backend with atomic transaction support.
    
    Args:
        user_id: User identifier
        conversation_id: Conversation identifier
        traces: List of PersonaTrace objects to store
        transaction: Optional transaction context for rollback
        
    Returns:
        Dict containing storage result
        
    Raises:
        ConvexStorageError: If storage fails after retries
    """
    if not traces:
        return {"success": True, "message": "No traces to store", "stored_count": 0}
    
    logger.info(f"Storing {len(traces)} traces for user {user_id}, conversation {conversation_id}")
    
    # Convert traces to simplified format expected by Convex
    convex_traces = []
    for trace in traces:
        try:
            # Create the content object that contains all backend-generated metadata
            trace_content = {
                "trace_id": trace.trace_id,
                "trace_type": trace.trace_type.value,
                "verbatim_quote": trace.verbatim_quote,
                "extracted_insight": trace.extracted_insight,
                "context": trace.context,
                "temporal_weight": trace.temporal_weight,
                "preference_strength": trace.preference_strength,
                "metadata": {
                    "conversation_id": trace.metadata.conversation_id,
                    "message_timestamp": trace.metadata.message_timestamp,
                    "extraction_timestamp": trace.metadata.extraction_timestamp,
                    "linguistic_markers": trace.metadata.linguistic_markers,
                    "context_length": trace.metadata.context_length,
                    "user_id": trace.metadata.user_id
                }
            }
            
            # Simplified trace format for Convex (matches schema)
            convex_trace = {
                "userId": user_id,  # Note: userId, not user_id
                "content": trace_content,  # All backend data goes in content
                "timestamp": trace.metadata.extraction_timestamp or int(time.time() * 1000),
                "confidence": max(0.0, min(1.0, trace.confidence))  # Clamp to 0-1
            }
            convex_traces.append(convex_trace)
            
            # Record in transaction if provided
            if transaction:
                transaction.record_stored_trace(trace.trace_id)
                
        except Exception as e:
            error_msg = f"Failed to serialize trace {trace.trace_id}: {str(e)}"
            logger.error(error_msg)
            if transaction:
                transaction.record_failure("serialize_trace", trace.trace_id, error_msg)
            raise ConvexStorageError(
                error_msg,
                operation="serialize_traces",
                item_id=trace.trace_id,
                recoverable=False,
                original_error=e
            )
    
    # Define the storage operation
    async def store_operation():
        # Use the HTTP endpoint we just added
        function_name = "api/persona-crystallization/store-traces"
        # Simplified payload format - just the traces array
        payload = {
            "traces": convex_traces
        }
        
        logger.warning(f"⚠️  [CONVEX-API] Calling {function_name} with payload: traces_count={len(convex_traces)}")
        result = await call_convex_api(function_name, method="POST", args=payload)
        logger.warning(f"⚠️  [CONVEX-API] Response from {function_name}: {result}")
        
        if not result.get("success", False):
            error_msg = result.get("message", "Unknown error storing traces")
            raise ConvexStorageError(
                error_msg,
                operation="store_traces",
                item_id=f"batch_{len(traces)}_traces",
                recoverable=True
            )
        
        return result
    
    # Execute with retry logic
    try:
        result = await _retry_with_exponential_backoff(
            store_operation,
            f"store_traces_user_{user_id}"
        )
        
        logger.info(f"Successfully stored {len(traces)} traces for user {user_id}")
        return result
        
    except ConvexStorageError:
        raise
    except Exception as e:
        error_msg = f"Unexpected error storing traces: {str(e)}"
        logger.error(error_msg, exc_info=True)
        if transaction:
            for trace in traces:
                transaction.record_failure("store_trace", trace.trace_id, error_msg)
        
        raise ConvexStorageError(
            error_msg,
            operation="store_traces",
            recoverable=False,
            original_error=e
        )


# Backward compatibility wrapper
async def store_persona_traces(
    user_id: str,
    conversation_id: str,
    traces: List[PersonaTrace]
) -> Dict[str, Any]:
    """Backward compatibility wrapper for store_persona_traces_atomic"""
    return await store_persona_traces_atomic(user_id, conversation_id, traces)


async def store_crystallized_insights_atomic(
    user_id: str,
    insights: List[CrystallizedInsight],
    transaction: Optional[StorageTransaction] = None
) -> Dict[str, Any]:
    """
    Store crystallized insights in Convex backend with atomic transaction support.
    
    Args:
        user_id: User identifier
        insights: List of CrystallizedInsight objects to store
        transaction: Optional transaction context for rollback
        
    Returns:
        Dict containing storage result
        
    Raises:
        ConvexStorageError: If storage fails after retries
    """
    if not insights:
        return {"success": True, "message": "No insights to store", "stored_count": 0}
    
    logger.info(f"Storing {len(insights)} insights for user {user_id}")
    
    # Convert insights to simplified format expected by Convex
    convex_insights = []
    for insight in insights:
        try:
            # Determine category from insight_type if available, or derive from content
            category = getattr(insight, 'insight_type', 'general')
            if hasattr(insight, 'insight_type') and insight.insight_type:
                category = str(insight.insight_type)
            
            # Convert supporting traces to string format for now (will be mapped to IDs in Convex)
            source_ids = []
            if hasattr(insight, 'supporting_traces') and insight.supporting_traces:
                source_ids = [str(trace_id) for trace_id in insight.supporting_traces]
            
            # Simplified insight format for Convex (matches schema)
            convex_insight = {
                "userId": user_id,  # Note: userId, not user_id
                "content": insight.crystallized_insight,  # The main insight text
                "category": category,
                "timestamp": insight.last_updated or insight.creation_timestamp or int(time.time() * 1000),
                "confidence": max(0.0, min(1.0, insight.confidence)),  # Clamp to 0-1
                "sources": source_ids,  # Will be converted to trace IDs in Convex
                # Evolution tracking (optional for new insights)
                "version": getattr(insight, 'version', 1),
                "evolutionCount": len(getattr(insight, 'evolution_history', [])),
                # Optional evolution reason for updates
                "evolutionReason": f"Backend update: {category} insight evolved"
            }
            
            convex_insights.append(convex_insight)
            
            # Record in transaction if provided
            if transaction:
                transaction.record_stored_insight(insight.insight_id)
                
        except Exception as e:
            error_msg = f"Failed to serialize insight {insight.insight_id}: {str(e)}"
            logger.error(error_msg)
            if transaction:
                transaction.record_failure("serialize_insight", insight.insight_id, error_msg)
            raise ConvexStorageError(
                error_msg,
                operation="serialize_insights",
                item_id=insight.insight_id,
                recoverable=False,
                original_error=e
            )
    
    # Define the storage operation
    async def store_operation():
        # Use the HTTP endpoint we just added
        function_name = "api/persona-crystallization/store-insights"
        # Simplified payload format - just the insights array
        payload = {
            "insights": convex_insights
        }
        
        logger.warning(f"⚠️  [CONVEX-API] Calling {function_name} with payload: insights_count={len(convex_insights)}")
        # Debug: Log the actual structure being sent
        if convex_insights:
            sample_insight = convex_insights[0]
            logger.warning(f"⚠️  [CONVEX-API] Sample insight structure: {list(sample_insight.keys())}")
            logger.warning(f"⚠️  [CONVEX-API] Sample insight content preview: {sample_insight.get('content', '')[:100]}...")
        result = await call_convex_api(function_name, method="POST", args=payload)
        logger.warning(f"⚠️  [CONVEX-API] Response from {function_name}: {result}")
        
        if not result.get("success", False):
            error_msg = result.get("message", "Unknown error storing insights")
            raise ConvexStorageError(
                error_msg,
                operation="store_insights",
                item_id=f"batch_{len(insights)}_insights",
                recoverable=True
            )
        
        return result
    
    # Execute with retry logic
    try:
        result = await _retry_with_exponential_backoff(
            store_operation,
            f"store_insights_user_{user_id}"
        )
        
        logger.info(f"Successfully stored {len(insights)} insights for user {user_id}")
        return result
        
    except ConvexStorageError:
        raise
    except Exception as e:
        error_msg = f"Unexpected error storing insights: {str(e)}"
        logger.error(error_msg, exc_info=True)
        if transaction:
            for insight in insights:
                transaction.record_failure("store_insight", insight.insight_id, error_msg)
        
        raise ConvexStorageError(
            error_msg,
            operation="store_insights",
            recoverable=False,
            original_error=e
        )


# Backward compatibility wrapper
async def store_crystallized_insights(
    user_id: str,
    insights: List[CrystallizedInsight]
) -> Dict[str, Any]:
    """Backward compatibility wrapper for store_crystallized_insights_atomic"""
    return await store_crystallized_insights_atomic(user_id, insights)


async def get_user_traces(
    user_id: str,
    limit: int = 100,
    conversation_id: Optional[str] = None,
    trace_ids: Optional[List[str]] = None
) -> Dict[str, Any]:
    """
    Retrieve persona traces for a user from Convex backend with retry logic.
    
    Args:
        user_id: User identifier
        limit: Maximum number of traces to retrieve (ignored if trace_ids provided)
        conversation_id: Optional conversation filter
        trace_ids: Optional list of specific trace IDs to retrieve
        
    Returns:
        Dict containing traces data
        
    Raises:
        ConvexStorageError: If retrieval fails after retries
    """
    logger.debug(f"Retrieving traces for user {user_id} (limit: {limit}, trace_ids: {len(trace_ids) if trace_ids else 0})")
    
    async def get_operation():
        # Use the HTTP endpoint for queries 
        function_name = "api/persona-crystallization/get-traces"
        
        # Simple parameter mapping to match Convex HTTP endpoint expectations
        params = {
            "userId": user_id,  # Note: userId, not user_id
            "limit": limit
        }
        
        # Add optional parameters if provided
        if trace_ids and len(trace_ids) > 0:
            # For specific trace IDs, we'll need to handle this differently
            # For now, just log a warning and proceed with normal query
            logger.warning(f"⚠️  [CONVEX-API] Specific trace IDs requested but not yet supported: {trace_ids}")
        
        if conversation_id:
            # Note: The current Convex endpoint doesn't support conversation filtering
            # Log this for future implementation
            logger.warning(f"⚠️  [CONVEX-API] Conversation filtering requested but not supported: {conversation_id}")
        
        logger.warning(f"⚠️  [CONVEX-API] Calling {function_name} with params: {params}")
        result = await call_convex_api(function_name, method="GET", args=params)
   
        if not result.get("success", False):
            error_msg = result.get("message", "Unknown error retrieving traces")
            raise ConvexStorageError(
                error_msg,
                operation="get_traces",
                item_id=user_id,
                recoverable=True
            )
        
        return result
    
    try:
        return await _retry_with_exponential_backoff(
            get_operation,
            f"get_traces_user_{user_id}",
            max_retries=2  # Fewer retries for read operations
        )
    except ConvexStorageError:
        raise
    except Exception as e:
        error_msg = f"Unexpected error retrieving traces: {str(e)}"
        logger.error(error_msg, exc_info=True)
        raise ConvexStorageError(
            error_msg,
            operation="get_traces",
            item_id=user_id,
            recoverable=False,
            original_error=e
        )


async def get_user_insights(
    user_id: str,
    min_confidence: float = 0.0,
    limit: int = 100
) -> Dict[str, Any]:
    """
    Retrieve crystallized insights for a user from Convex backend with retry logic.
    
    Args:
        user_id: User identifier
        min_confidence: Minimum confidence threshold
        limit: Maximum number of insights to retrieve
        
    Returns:
        Dict containing insights data
        
    Raises:
        ConvexStorageError: If retrieval fails after retries
    """
    logger.debug(f"Retrieving insights for user {user_id} (min_confidence: {min_confidence}, limit: {limit})")
    
    async def get_operation():
        # Use the HTTP endpoint for queries 
        function_name = "api/persona-crystallization/get-insights"
        params = {
            "userId": user_id,  # Note: userId, not user_id
            "minConfidence": min_confidence,  # Note: minConfidence, not min_confidence
            "limit": limit
        }
        
        logger.warning(f"⚠️  [CONVEX-API] Calling {function_name} with params: {params}")
        result = await call_convex_api(function_name, method="GET", args=params)
        logger.warning(f"⚠️  [CONVEX-API] Response from {function_name}: {result}")
        
        if not result.get("success", False):
            error_msg = result.get("message", "Unknown error retrieving insights")
            raise ConvexStorageError(
                error_msg,
                operation="get_insights",
                item_id=user_id,
                recoverable=True
            )
        
        return result
    
    try:
        return await _retry_with_exponential_backoff(
            get_operation,
            f"get_insights_user_{user_id}",
            max_retries=2  # Fewer retries for read operations
        )
    except ConvexStorageError:
        raise
    except Exception as e:
        error_msg = f"Unexpected error retrieving insights: {str(e)}"
        logger.error(error_msg, exc_info=True)
        raise ConvexStorageError(
            error_msg,
            operation="get_insights",
            item_id=user_id,
            recoverable=False,
            original_error=e
        )
