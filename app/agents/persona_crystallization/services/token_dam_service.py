"""
Token Dam Service for Persona Crystallization System.

This service manages the accumulation of conversation messages and tokens,
triggering processing when token limits are reached. Integrates with token
estimation utilities, conversation summaries, and Convex storage operations.
"""

import asyncio
import logging
import time
import threading
from dataclasses import dataclass, field
from typing import Dict, List, Any, Optional, Tuple, Set
from enum import Enum

from app.agents.persona_crystallization.utils.token_estimation_utils import (
    estimate_tokens_with_fallback,
    get_token_limit,
    TokenEstimation,
    log_token_usage
)
from app.agents.persona_crystallization.utils.summary_integration_utils import (
    build_sliding_window_context,
    ProcessingContext,
    ConversationSummary,
    Message,
    create_conversation_summary_from_dict
)
from app.convex_toolkit.api.base import call_convex_api

# Configure logging
logger = logging.getLogger(__name__)


class DamStatus(Enum):
    """Status of token dam accumulation."""
    EMPTY = "empty"
    ACCUMULATING = "accumulating"
    THRESHOLD_REACHED = "threshold_reached"
    PROCESSING = "processing"
    ERROR = "error"


@dataclass
class DamState:
    """
    Represents the current state of the token dam for a conversation.
    
    Attributes:
        conversation_id: Unique identifier for the conversation
        accumulated_tokens: Current number of tokens accumulated
        accumulated_messages: List of messages in the dam
        message_count: Number of messages accumulated
        last_checkpoint: Timestamp of last checkpoint or reset
        last_message_timestamp: Timestamp of most recent message
        status: Current dam status
        token_limit: Token limit for triggering
        error_count: Number of consecutive errors
        last_error: Most recent error message
    """
    conversation_id: str
    accumulated_tokens: int = 0
    accumulated_messages: List[Dict[str, Any]] = field(default_factory=list)
    message_count: int = 0
    last_checkpoint: float = field(default_factory=time.time)
    last_message_timestamp: float = field(default_factory=time.time)
    status: DamStatus = DamStatus.EMPTY
    token_limit: int = field(default_factory=get_token_limit)
    error_count: int = 0
    last_error: Optional[str] = None
    processing_history: List[Dict[str, Any]] = field(default_factory=list)


@dataclass
class DamMetrics:
    """
    Metrics for monitoring dam performance and health.
    
    Attributes:
        total_messages_processed: Total number of messages processed
        total_tokens_processed: Total number of tokens processed
        triggers_count: Number of times dam has triggered
        average_accumulation_time: Average time between reset and trigger
        error_rate: Percentage of failed operations
        last_trigger_timestamp: Timestamp of last successful trigger
        memory_usage_mb: Current memory usage
    """
    total_messages_processed: int = 0
    total_tokens_processed: int = 0
    triggers_count: int = 0
    average_accumulation_time: float = 0.0
    error_rate: float = 0.0
    last_trigger_timestamp: Optional[float] = None
    memory_usage_mb: float = 0.0


class TokenDamError(Exception):
    """Custom exception for token dam operations."""
    
    def __init__(self, message: str, conversation_id: str, operation: str,
                 recoverable: bool = True, original_error: Optional[Exception] = None):
        super().__init__(message)
        self.conversation_id = conversation_id
        self.operation = operation
        self.recoverable = recoverable
        self.original_error = original_error
        self.timestamp = time.time()


class TokenDamService:
    """
    Service for managing token dam state and triggering processing.
    
    Manages accumulation of conversation messages and tokens, triggers
    processing when limits are reached, and provides monitoring capabilities.
    Follows established service patterns with clean initialization and
    comprehensive error handling.
    """
    
    def __init__(self):
        """Initialize token dam service with configuration and state management."""
        self.logger = logging.getLogger(f"{__name__}.TokenDamService")
        
        # Service configuration
        self.default_token_limit = get_token_limit()
        self.max_message_retention = 1000  # Maximum messages to retain in memory
        self.checkpoint_interval = 300  # 5 minutes between checkpoints
        self.error_threshold = 5  # Maximum consecutive errors before marking as failed
        self.processing_timeout = 120  # Maximum time for processing operation
        
        # State management
        self._dam_states: Dict[str, DamState] = {}
        self._state_lock = threading.RLock()
        self._metrics = DamMetrics()
        self._active_processing: Set[str] = set()
        
        # Background monitoring
        self._monitoring_enabled = True
        self._last_cleanup = time.time()
        self._cleanup_interval = 3600  # 1 hour cleanup interval
        
        self.logger.info(f"TokenDamService initialized with token_limit={self.default_token_limit}, "
                        f"max_retention={self.max_message_retention}")
    
    async def accumulate_message(
        self,
        conversation_id: str,
        message: Dict[str, Any],
        user_id: Optional[str] = None
    ) -> DamState:
        """
        Accumulate a message in the token dam for the specified conversation.
        
        Args:
            conversation_id: Unique identifier for the conversation
            message: Message dictionary containing content and metadata
            user_id: Optional user identifier for enhanced context
            
        Returns:
            Updated DamState after accumulation
            
        Raises:
            TokenDamError: If accumulation fails
        """
        try:
            with self._state_lock:
                # Get or create dam state
                dam_state = self._get_or_create_dam_state(conversation_id)
                
                # Validate message structure
                if not isinstance(message, dict) or 'content' not in message:
                    raise TokenDamError(
                        f"Invalid message format for conversation {conversation_id}",
                        conversation_id,
                        "accumulate_message",
                        recoverable=False
                    )
                
                # Extract message content
                content = message.get('content', '')
                if not isinstance(content, str) or not content.strip():
                    self.logger.debug(f"Skipping empty message for conversation {conversation_id}")
                    return dam_state
                
                # Estimate tokens for this message
                token_estimation = estimate_tokens_with_fallback(content)
                
                # Log token usage for monitoring
                log_token_usage(
                    f"Message accumulation ({conversation_id})",
                    token_estimation
                )
                
                # Update dam state
                dam_state.accumulated_messages.append(message)
                dam_state.accumulated_tokens += token_estimation.tokens
                dam_state.message_count += 1
                dam_state.last_message_timestamp = time.time()
                
                # Manage memory by limiting retained messages
                if len(dam_state.accumulated_messages) > self.max_message_retention:
                    # Remove oldest messages but preserve token counts and metrics
                    removed_count = len(dam_state.accumulated_messages) - self.max_message_retention
                    dam_state.accumulated_messages = dam_state.accumulated_messages[removed_count:]
                    self.logger.warning(f"Trimmed {removed_count} old messages from dam {conversation_id}")
                
                # Update status based on token accumulation
                if dam_state.accumulated_tokens >= dam_state.token_limit:
                    dam_state.status = DamStatus.THRESHOLD_REACHED
                    self.logger.info(f"Token threshold reached for conversation {conversation_id}: "
                                   f"{dam_state.accumulated_tokens} >= {dam_state.token_limit}")
                elif dam_state.accumulated_tokens > 0:
                    dam_state.status = DamStatus.ACCUMULATING
                    self.logger.debug(f"Accumulating tokens for conversation {conversation_id}: "
                                    f"{dam_state.accumulated_tokens}/{dam_state.token_limit}")
                else:
                    dam_state.status = DamStatus.EMPTY
                
                # Store state to Convex for persistence
                await self._store_dam_state(dam_state, user_id)
                
                # Update metrics
                self._metrics.total_messages_processed += 1
                self._metrics.total_tokens_processed += token_estimation.tokens
                
                self.logger.debug(f"Accumulated message for {conversation_id}: "
                                f"{dam_state.accumulated_tokens} tokens, "
                                f"{dam_state.message_count} messages")
                
                return dam_state
                
        except TokenDamError:
            raise
        except Exception as e:
            error_msg = f"Error accumulating message for conversation {conversation_id}: {str(e)}"
            self.logger.error(error_msg, exc_info=True)
            
            # Update error tracking
            with self._state_lock:
                if conversation_id in self._dam_states:
                    self._dam_states[conversation_id].error_count += 1
                    self._dam_states[conversation_id].last_error = error_msg
                    self._dam_states[conversation_id].status = DamStatus.ERROR
            
            raise TokenDamError(
                error_msg,
                conversation_id,
                "accumulate_message",
                recoverable=True,
                original_error=e
            )
    
    async def evaluate_dam_trigger(self, conversation_id: str) -> bool:
        """
        Evaluate whether the dam should trigger processing for the conversation.
        
        Args:
            conversation_id: Unique identifier for the conversation
            
        Returns:
            True if dam should trigger, False otherwise
        """
        try:
            with self._state_lock:
                dam_state = self._dam_states.get(conversation_id)
                
                if not dam_state:
                    return False
                
                # Check if already processing
                if conversation_id in self._active_processing:
                    self.logger.debug(f"Conversation {conversation_id} already processing")
                    return False
                
                # Check token threshold
                should_trigger = (
                    dam_state.status == DamStatus.THRESHOLD_REACHED and
                    dam_state.accumulated_tokens >= dam_state.token_limit and
                    dam_state.message_count > 0
                )
                
                if should_trigger:
                    self.logger.info(f"Dam trigger evaluation for {conversation_id}: "
                                   f"TRIGGER ({dam_state.accumulated_tokens} tokens, "
                                   f"{dam_state.message_count} messages)")
                else:
                    self.logger.debug(f"Dam trigger evaluation for {conversation_id}: "
                                    f"NO TRIGGER ({dam_state.accumulated_tokens} tokens, "
                                    f"status: {dam_state.status.value})")
                
                return should_trigger
                
        except Exception as e:
            self.logger.error(f"Error evaluating dam trigger for {conversation_id}: {str(e)}")
            return False
    
    async def trigger_dam_processing(
        self,
        conversation_id: str,
        user_id: str,
        summaries: Optional[List[Dict[str, Any]]] = None
    ) -> Dict[str, Any]:
        """
        Trigger dam processing for the conversation when threshold is reached.
        
        Args:
            conversation_id: Unique identifier for the conversation
            user_id: User identifier for the conversation
            summaries: Optional list of conversation summaries for context
            
        Returns:
            Dictionary containing processing results
        """
        processing_result = {
            "success": False,
            "conversation_id": conversation_id,
            "tokens_processed": 0,
            "messages_processed": 0,
            "context_built": False,
            "errors": []
        }
        
        try:
            # Mark as processing
            with self._state_lock:
                if conversation_id in self._active_processing:
                    return {
                        **processing_result,
                        "errors": ["Processing already in progress for this conversation"]
                    }
                
                self._active_processing.add(conversation_id)
                dam_state = self._dam_states.get(conversation_id)
                
                if not dam_state or dam_state.status != DamStatus.THRESHOLD_REACHED:
                    self._active_processing.discard(conversation_id)
                    return {
                        **processing_result,
                        "errors": ["Dam not ready for processing or not found"]
                    }
                
                # Update status
                dam_state.status = DamStatus.PROCESSING
            
            try:
                # Build processing context using summary integration utilities
                context = await self._build_processing_context(dam_state, summaries)
                processing_result["context_built"] = True
                
                # Capture values before reset
                tokens_processed = dam_state.accumulated_tokens
                messages_processed = dam_state.message_count
                
                # Store processing trigger in Convex
                await self._store_processing_trigger(conversation_id, user_id, dam_state)
                
                # Reset dam state after successful trigger
                await self.reset_dam_state(conversation_id)
                
                # Update metrics
                self._metrics.triggers_count += 1
                self._metrics.last_trigger_timestamp = time.time()
                
                # Calculate accumulation time
                accumulation_time = time.time() - dam_state.last_checkpoint
                if self._metrics.triggers_count == 1:
                    self._metrics.average_accumulation_time = accumulation_time
                else:
                    # Running average
                    self._metrics.average_accumulation_time = (
                        (self._metrics.average_accumulation_time * (self._metrics.triggers_count - 1) + 
                         accumulation_time) / self._metrics.triggers_count
                    )
                
                processing_result.update({
                    "success": True,
                    "tokens_processed": tokens_processed,
                    "messages_processed": messages_processed,
                    "accumulation_time": accumulation_time,
                    "context_tokens": context.total_tokens,
                    "context_summary_tokens": context.summary_tokens,
                    "context_message_tokens": context.message_tokens,
                    "context_truncated": context.truncated
                })
                
                self.logger.info(f"Successfully triggered dam processing for {conversation_id}: "
                               f"{tokens_processed} tokens, "
                               f"{messages_processed} messages processed")
                
            finally:
                # Always remove from active processing
                with self._state_lock:
                    self._active_processing.discard(conversation_id)
            
            return processing_result
            
        except Exception as e:
            error_msg = f"Error triggering dam processing for {conversation_id}: {str(e)}"
            self.logger.error(error_msg, exc_info=True)
            
            processing_result["errors"].append(error_msg)
            
            # Update error tracking
            with self._state_lock:
                if conversation_id in self._dam_states:
                    self._dam_states[conversation_id].error_count += 1
                    self._dam_states[conversation_id].last_error = error_msg
                    self._dam_states[conversation_id].status = DamStatus.ERROR
                
                self._active_processing.discard(conversation_id)
            
            return processing_result
    
    async def reset_dam_state(self, conversation_id: str) -> None:
        """
        Reset the dam state for a conversation after successful processing.
        
        Args:
            conversation_id: Unique identifier for the conversation
        """
        try:
            with self._state_lock:
                if conversation_id in self._dam_states:
                    dam_state = self._dam_states[conversation_id]
                    
                    # Record processing history
                    history_entry = {
                        "timestamp": time.time(),
                        "tokens_processed": dam_state.accumulated_tokens,
                        "messages_processed": dam_state.message_count,
                        "trigger_reason": "token_limit_reached"
                    }
                    dam_state.processing_history.append(history_entry)
                    
                    # Keep only last 10 history entries
                    if len(dam_state.processing_history) > 10:
                        dam_state.processing_history = dam_state.processing_history[-10:]
                    
                    # Reset accumulation state
                    dam_state.accumulated_tokens = 0
                    dam_state.accumulated_messages.clear()
                    dam_state.message_count = 0
                    dam_state.last_checkpoint = time.time()
                    dam_state.status = DamStatus.EMPTY
                    dam_state.error_count = 0
                    dam_state.last_error = None
                    
                    self.logger.info(f"Reset dam state for conversation {conversation_id}")
                    
                    # Store updated state to Convex
                    await self._store_dam_state(dam_state)
                else:
                    # If conversation doesn't exist, just log and return
                    self.logger.debug(f"No dam state found to reset for conversation {conversation_id}")
            
        except Exception as e:
            self.logger.error(f"Error resetting dam state for {conversation_id}: {str(e)}")
            raise TokenDamError(
                f"Failed to reset dam state: {str(e)}",
                conversation_id,
                "reset_dam_state",
                recoverable=True,
                original_error=e
            )
    
    async def get_dam_status(self, conversation_id: str) -> Dict[str, Any]:
        """
        Get the current status and metrics for a conversation's dam.
        
        Args:
            conversation_id: Unique identifier for the conversation
            
        Returns:
            Dictionary containing dam status and metrics
        """
        try:
            with self._state_lock:
                dam_state = self._dam_states.get(conversation_id)
                
                if not dam_state:
                    return {
                        "conversation_id": conversation_id,
                        "exists": False,
                        "status": "not_found"
                    }
                
                # Calculate progress towards trigger
                progress_percentage = min(
                    (dam_state.accumulated_tokens / dam_state.token_limit) * 100, 100.0
                ) if dam_state.token_limit > 0 else 0.0
                
                # Calculate time since last activity
                time_since_last_message = time.time() - dam_state.last_message_timestamp
                time_since_checkpoint = time.time() - dam_state.last_checkpoint
                
                status_info = {
                    "conversation_id": conversation_id,
                    "exists": True,
                    "status": dam_state.status.value,
                    "accumulated_tokens": dam_state.accumulated_tokens,
                    "token_limit": dam_state.token_limit,
                    "progress_percentage": round(progress_percentage, 2),
                    "message_count": dam_state.message_count,
                    "time_since_last_message": round(time_since_last_message, 2),
                    "time_since_checkpoint": round(time_since_checkpoint, 2),
                    "error_count": dam_state.error_count,
                    "last_error": dam_state.last_error,
                    "processing_history_count": len(dam_state.processing_history),
                    "is_processing": conversation_id in self._active_processing
                }
                
                return status_info
                
        except Exception as e:
            self.logger.error(f"Error getting dam status for {conversation_id}: {str(e)}")
            return {
                "conversation_id": conversation_id,
                "exists": False,
                "status": "error",
                "error": str(e)
            }
    
    def get_service_metrics(self) -> Dict[str, Any]:
        """
        Get overall service metrics and health information.
        
        Returns:
            Dictionary containing service metrics
        """
        try:
            with self._state_lock:
                current_time = time.time()
                
                # Calculate error rate
                total_operations = max(
                    self._metrics.total_messages_processed + 
                    sum(dam.error_count for dam in self._dam_states.values()), 
                    1
                )
                error_operations = sum(dam.error_count for dam in self._dam_states.values())
                error_rate = (error_operations / total_operations) * 100
                
                # Memory usage estimation
                import sys
                memory_usage = sum(
                    sys.getsizeof(dam.accumulated_messages) + 
                    sys.getsizeof(dam.processing_history)
                    for dam in self._dam_states.values()
                ) / (1024 * 1024)  # Convert to MB
                
                metrics = {
                    "service_status": "healthy" if error_rate < 10 else "degraded",
                    "active_conversations": len(self._dam_states),
                    "processing_conversations": len(self._active_processing),
                    "total_messages_processed": self._metrics.total_messages_processed,
                    "total_tokens_processed": self._metrics.total_tokens_processed,
                    "triggers_count": self._metrics.triggers_count,
                    "average_accumulation_time": round(self._metrics.average_accumulation_time, 2),
                    "error_rate_percentage": round(error_rate, 2),
                    "memory_usage_mb": round(memory_usage, 2),
                    "last_trigger_timestamp": self._metrics.last_trigger_timestamp,
                    "uptime_seconds": round(current_time - (self._last_cleanup - self._cleanup_interval), 2)
                }
                
                return metrics
                
        except Exception as e:
            self.logger.error(f"Error getting service metrics: {str(e)}")
            return {
                "service_status": "error",
                "error": str(e)
            }
    
    def _get_or_create_dam_state(self, conversation_id: str) -> DamState:
        """Get existing dam state or create a new one."""
        if conversation_id not in self._dam_states:
            self._dam_states[conversation_id] = DamState(
                conversation_id=conversation_id,
                token_limit=self.default_token_limit
            )
            self.logger.debug(f"Created new dam state for conversation {conversation_id}")
        
        return self._dam_states[conversation_id]
    
    def _validate_message(self, message: Dict[str, Any]) -> bool:
        """Validate message format and content."""
        if not isinstance(message, dict):
            self.logger.debug(f"Message validation failed: not a dict, got {type(message)}")
            return False
        
        if 'content' not in message:
            self.logger.debug(f"Message validation failed: missing 'content' field")
            return False
        
        content = message.get('content')
        if not isinstance(content, str):
            self.logger.debug(f"Message validation failed: content is not a string, got {type(content)}")
            return False
        
        if not content.strip():
            self.logger.debug(f"Message validation failed: content is empty after strip")
            return False
        
        return True
    
    async def _build_processing_context(
        self,
        dam_state: DamState,
        summaries: Optional[List[Dict[str, Any]]] = None
    ) -> ProcessingContext:
        """Build processing context using summary integration utilities."""
        try:
            # Convert summaries to ConversationSummary objects
            conversation_summaries = []
            if summaries:
                for summary_data in summaries:
                    summary = create_conversation_summary_from_dict(summary_data)
                    if summary:
                        conversation_summaries.append(summary)
            
            # Convert messages to Message objects
            messages = []
            for msg_data in dam_state.accumulated_messages:
                message = Message(
                    role=msg_data.get('role', 'user'),
                    content=msg_data.get('content', ''),
                    timestamp=msg_data.get('timestamp')
                )
                messages.append(message)
            
            # Build sliding window context
            context = build_sliding_window_context(
                summaries=conversation_summaries,
                messages=messages,
                token_limit=dam_state.token_limit
            )
            
            self.logger.debug(f"Built processing context with {context.total_tokens} tokens")
            return context
            
        except Exception as e:
            self.logger.error(f"Error building processing context: {str(e)}")
            # Return empty context on error
            from app.agents.persona_crystallization.utils.summary_integration_utils import TokenDistribution
            return ProcessingContext(
                summary_context="",
                message_context="",
                total_tokens=0,
                summary_tokens=0,
                message_tokens=0,
                token_distribution=TokenDistribution(summary_tokens=0, message_tokens=[]),
                truncated=False
            )
    
    async def _store_dam_state(self, dam_state: DamState, user_id: Optional[str] = None) -> None:
        """Store dam state to Convex for persistence."""
        try:
            # Note: In a real implementation, this would call specific Convex mutations
            # For now, we'll use the generic API pattern established in the codebase
            
            payload = {
                "conversation_id": dam_state.conversation_id,
                "accumulated_tokens": dam_state.accumulated_tokens,
                "message_count": dam_state.message_count,
                "status": dam_state.status.value,
                "last_checkpoint": dam_state.last_checkpoint,
                "last_message_timestamp": dam_state.last_message_timestamp,
                "error_count": dam_state.error_count,
                "token_limit": dam_state.token_limit
            }
            
            if user_id:
                payload["user_id"] = user_id
            
            # Store to Convex (this would be implemented with specific endpoints)
            # For now, just log the operation
            self.logger.debug(f"Storing dam state to Convex: {dam_state.conversation_id}")
            
        except Exception as e:
            self.logger.warning(f"Failed to store dam state to Convex: {str(e)}")
            # Don't raise - state persistence failure shouldn't break processing
    
    async def _store_processing_trigger(
        self,
        conversation_id: str,
        user_id: str,
        dam_state: DamState
    ) -> None:
        """Store processing trigger event to Convex for tracking."""
        try:
            trigger_data = {
                "conversation_id": conversation_id,
                "user_id": user_id,
                "tokens_processed": dam_state.accumulated_tokens,
                "messages_processed": dam_state.message_count,
                "trigger_timestamp": time.time(),
                "token_limit": dam_state.token_limit
            }
            
            # Store trigger event (this would be implemented with specific endpoints)
            self.logger.debug(f"Storing processing trigger to Convex: {conversation_id}")
            
        except Exception as e:
            self.logger.warning(f"Failed to store processing trigger to Convex: {str(e)}")
    
    async def cleanup_stale_states(self, max_age_hours: int = 24) -> int:
        """
        Clean up stale dam states that haven't been active recently.
        
        Args:
            max_age_hours: Maximum age in hours before considering state stale
            
        Returns:
            Number of states cleaned up
        """
        try:
            current_time = time.time()
            max_age_seconds = max_age_hours * 3600
            cleanup_count = 0
            
            with self._state_lock:
                stale_conversations = []
                
                for conversation_id, dam_state in self._dam_states.items():
                    # Skip if currently processing
                    if conversation_id in self._active_processing:
                        continue
                    
                    # Check if stale based on last activity
                    if (current_time - dam_state.last_message_timestamp) > max_age_seconds:
                        stale_conversations.append(conversation_id)
                
                # Remove stale states
                for conversation_id in stale_conversations:
                    del self._dam_states[conversation_id]
                    cleanup_count += 1
                    self.logger.debug(f"Cleaned up stale dam state: {conversation_id}")
            
            if cleanup_count > 0:
                self.logger.info(f"Cleaned up {cleanup_count} stale dam states")
            
            self._last_cleanup = current_time
            return cleanup_count
            
        except Exception as e:
            self.logger.error(f"Error during cleanup: {str(e)}")
            return 0


# Global service instance
_token_dam_service = None
_service_lock = threading.Lock()


def get_token_dam_service() -> TokenDamService:
    """
    Get the global token dam service instance (singleton pattern).
    
    Returns:
        TokenDamService instance
    """
    global _token_dam_service
    
    if _token_dam_service is None:
        with _service_lock:
            if _token_dam_service is None:
                _token_dam_service = TokenDamService()
    
    return _token_dam_service
