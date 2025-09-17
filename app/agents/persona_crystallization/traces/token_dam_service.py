"""
Token Dam Service for Persona Crystallization System.

This service manages the accumulation of conversation messages and tokens,
triggering processing when token limits are reached. Integrates with token
estimation utilities, conversation summaries, and Convex storage operations.

IMPORTANT: This service operates with in-memory storage only. Convex integration
is implemented as placeholder logging calls. For production persistence, implement
actual Convex API calls using patterns in app.convex_toolkit.api.* modules.
"""

import logging
import time
import threading
from typing import Dict, List, Any, Optional, Set

from app.agents.persona_crystallization.utils.token_estimation_utils import (
    estimate_tokens_with_fallback,
    get_token_limit,
    log_token_usage
)
from .token_dam_models import (
    DamState, DamMetrics, DamStatus, TokenDamError,
    update_dam_metrics, calculate_error_rate, estimate_memory_usage
)
from .token_dam_state_utils import (
    get_or_create_dam_state, validate_message_structure,
    manage_message_retention, update_dam_status_based_on_tokens,
    should_trigger_processing, create_processing_history_entry,
    reset_dam_accumulation_state
)
from .token_dam_processing_utils import (
    trigger_dam_processing_async, handle_conversation_end_async
)

# Configure logging
logger = logging.getLogger(__name__)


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
        self.max_message_retention = 1000
        self.checkpoint_interval = 300
        self.error_threshold = 5
        self.processing_timeout = 120
        
        # State management
        self._dam_states: Dict[str, DamState] = {}
        self._state_lock = threading.RLock()
        self._metrics = DamMetrics()
        self._active_processing: Set[str] = set()
        
        # Background monitoring
        self._monitoring_enabled = True
        self._last_cleanup = time.time()
        self._cleanup_interval = 3600
        
        self.logger.info(f"🪣 TokenDamService initialized: {self.default_token_limit} token limit")
    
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
                dam_state = get_or_create_dam_state(
                    self._dam_states, conversation_id, self.default_token_limit
                )
                
                # Update user_id if provided
                if user_id and not dam_state.user_id:
                    dam_state.user_id = user_id
                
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
                manage_message_retention(dam_state, self.max_message_retention)
                
                # Update status based on token accumulation
                update_dam_status_based_on_tokens(dam_state)
                
                # Auto-trigger processing when threshold is reached
                if dam_state.status == DamStatus.THRESHOLD_REACHED:
                    try:
                        trigger_result = await trigger_dam_processing_async(
                            conversation_id=conversation_id,
                            user_id=user_id or "unknown",
                            dam_state=dam_state,
                            active_processing=self._active_processing,
                            summaries=None,
                            force_process=False,
                            trigger_reason="token_limit_reached"
                        )
                        trace_info = trigger_result.get('trace_extraction', {})
                        traces_count = trace_info.get('traces_count', 0)
                        self.logger.info(f"Auto-triggered dam processing for {conversation_id}: "
                                       f"success={trigger_result.get('success', False)}, "
                                       f"traces_extracted={traces_count}")
                    except Exception as e:
                        self.logger.error(f"Failed to auto-trigger dam processing for {conversation_id}: {str(e)}")
                        dam_state.status = DamStatus.ACCUMULATING
                
                # Note: Dam state not stored to Convex - using in-memory only
                # Trace extraction and storage handled by trace_extraction_service
                
                # Update metrics
                update_dam_metrics(self._metrics, 1, token_estimation.tokens)
                
                progress_pct = (dam_state.accumulated_tokens / dam_state.token_limit) * 100 if dam_state.token_limit > 0 else 0
                
                self.logger.info(f"🪣 {conversation_id}: {dam_state.accumulated_tokens}/{dam_state.token_limit} tokens ({progress_pct:.1f}%), {dam_state.message_count} msgs")
                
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
                
                return should_trigger_processing(dam_state, self._active_processing)
                
        except Exception as e:
            self.logger.error(f"Error evaluating dam trigger for {conversation_id}: {str(e)}")
            return False
    
    async def trigger_dam_processing(
        self,
        conversation_id: str,
        user_id: str,
        summaries: Optional[List[Dict[str, Any]]] = None,
        force_process: bool = False,
        trigger_reason: str = "token_limit_reached"
    ) -> Dict[str, Any]:
        """
        Trigger dam processing for the conversation when threshold is reached.
        
        Args:
            conversation_id: Unique identifier for the conversation
            user_id: User identifier for the conversation
            summaries: Optional list of conversation summaries for context
            force_process: If True, process even if below threshold (for conversation end)
            trigger_reason: Reason for triggering (for logging and history)
            
        Returns:
            Dictionary containing processing results
        """
        with self._state_lock:
            dam_state = self._dam_states.get(conversation_id)
            
            if not dam_state:
                return {
                    "success": False,
                    "conversation_id": conversation_id,
                    "tokens_processed": 0,
                    "messages_processed": 0,
                    "errors": ["Dam state not found"]
                }
        
        result = await trigger_dam_processing_async(
            conversation_id=conversation_id,
            user_id=user_id,
            dam_state=dam_state,
            active_processing=self._active_processing,
            summaries=summaries,
            force_process=force_process,
            trigger_reason=trigger_reason
        )
        
        # Update metrics on successful processing
        if result.get("success", False):
            self._metrics.triggers_count += 1
            self._metrics.last_trigger_timestamp = time.time()
            
            # Calculate accumulation time
            accumulation_time = result.get("accumulation_time", 0)
            if self._metrics.triggers_count == 1:
                self._metrics.average_accumulation_time = accumulation_time
            else:
                # Running average
                self._metrics.average_accumulation_time = (
                    (self._metrics.average_accumulation_time * (self._metrics.triggers_count - 1) + 
                     accumulation_time) / self._metrics.triggers_count
                )
        
        return result
    
    async def handle_conversation_end(
        self,
        conversation_id: str,
        user_id: str,
        summaries: Optional[List[Dict[str, Any]]] = None
    ) -> Dict[str, Any]:
        """
        Handle conversation ending by processing any accumulated messages regardless of token count.
        
        This ensures no conversation is left unprocessed, even if it doesn't reach the token threshold.
        
        Args:
            conversation_id: Unique identifier for the conversation
            user_id: User identifier for the conversation
            summaries: Optional list of conversation summaries for context
            
        Returns:
            Dictionary containing processing results
        """
        try:
            with self._state_lock:
                dam_state = self._dam_states.get(conversation_id)
                
                if not dam_state:
                    self.logger.debug(f"No dam state found for conversation {conversation_id} on end")
                    return {
                        "success": False,
                        "conversation_id": conversation_id,
                        "error": "No dam state found",
                        "tokens_processed": 0,
                        "messages_processed": 0
                    }
            
            return await handle_conversation_end_async(
                conversation_id=conversation_id,
                user_id=user_id,
                dam_state=dam_state,
                active_processing=self._active_processing,
                summaries=summaries
            )
            
        except Exception as e:
            error_msg = f"Error handling conversation end for {conversation_id}: {str(e)}"
            self.logger.error(error_msg, exc_info=True)
            return {
                "success": False,
                "conversation_id": conversation_id,
                "error": error_msg,
                "tokens_processed": 0,
                "messages_processed": 0
            }
    
    async def reset_dam_state(self, conversation_id: str, trigger_reason: str = "token_limit_reached") -> None:
        """
        Reset the dam state for a conversation after successful processing.
        
        Args:
            conversation_id: Unique identifier for the conversation
            trigger_reason: Reason for the reset (passed through from processing)
        """
        try:
            with self._state_lock:
                if conversation_id in self._dam_states:
                    dam_state = self._dam_states[conversation_id]
                    
                    # Record processing history
                    history_entry = create_processing_history_entry(dam_state, trigger_reason)
                    dam_state.processing_history.append(history_entry)
                    
                    # Keep only last 10 history entries
                    if len(dam_state.processing_history) > 10:
                        dam_state.processing_history = dam_state.processing_history[-10:]
                    
                    # Reset accumulation state
                    reset_dam_accumulation_state(dam_state)
                    
                    self.logger.info(f"Reset dam state for conversation {conversation_id}")
                    
                    # Note: Dam state not stored to Convex - using in-memory only
                    # State persistence handled through trace extraction results
                else:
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
    
    async def get_all_dams_status(self, user_id: Optional[str] = None) -> Dict[str, Any]:
        """Get status of all dams, optionally filtered by user."""
        try:
            with self._state_lock:
                dam_statuses = []
                
                for conversation_id, dam_state in self._dam_states.items():
                    if user_id and dam_state.user_id != user_id:
                        continue
                    
                    progress_percentage = min(
                        (dam_state.accumulated_tokens / dam_state.token_limit) * 100, 100.0
                    ) if dam_state.token_limit > 0 else 0.0
                    
                    dam_status = {
                        "conversation_id": conversation_id,
                        "user_id": dam_state.user_id,
                        "status": dam_state.status.value,
                        "accumulated_tokens": dam_state.accumulated_tokens,
                        "token_limit": dam_state.token_limit,
                        "progress_percentage": round(progress_percentage, 2),
                        "message_count": dam_state.message_count,
                        "time_since_last_message": round(time.time() - dam_state.last_message_timestamp, 2),
                        "is_processing": conversation_id in self._active_processing
                    }
                    dam_statuses.append(dam_status)
                
                return {
                    "dams": dam_statuses,
                    "total_dams": len(dam_statuses),
                    "user_filter": user_id
                }
                
        except Exception as e:
            self.logger.error(f"Error getting all dams status: {str(e)}")
            return {
                "dams": [],
                "total_dams": 0,
                "error": str(e)
            }

    async def get_dam_status(self, conversation_id: str) -> Dict[str, Any]:
        """Get the current status and metrics for a conversation's dam."""
        try:
            with self._state_lock:
                dam_state = self._dam_states.get(conversation_id)
                
                if not dam_state:
                    return {
                        "conversation_id": conversation_id,
                        "exists": False,
                        "status": "not_found"
                    }
                
                progress_percentage = min(
                    (dam_state.accumulated_tokens / dam_state.token_limit) * 100, 100.0
                ) if dam_state.token_limit > 0 else 0.0
                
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
        """Get overall service metrics and health information."""
        try:
            with self._state_lock:
                current_time = time.time()
                error_rate = calculate_error_rate(self._dam_states)
                memory_usage = estimate_memory_usage(self._dam_states)
                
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
    
    async def cleanup_stale_states(self, max_age_hours: int = 24, process_before_cleanup: bool = True) -> int:
        """Clean up stale dam states that haven't been active recently."""
        try:
            current_time = time.time()
            max_age_seconds = max_age_hours * 3600
            cleanup_count = 0
            processed_count = 0
            
            with self._state_lock:
                stale_conversations = []
                
                for conversation_id, dam_state in self._dam_states.items():
                    if conversation_id in self._active_processing:
                        continue
                    
                    if (current_time - dam_state.last_message_timestamp) > max_age_seconds:
                        stale_conversations.append((conversation_id, dam_state))
            
            # Process any accumulated content before cleanup
            if process_before_cleanup:
                for conversation_id, dam_state in stale_conversations:
                    if dam_state.accumulated_tokens > 0 and dam_state.message_count > 0:
                        try:
                            self.logger.info(f"Processing stale conversation {conversation_id} before cleanup: "
                                           f"{dam_state.accumulated_tokens} tokens, "
                                           f"{dam_state.message_count} messages")
                            
                            result = await self.handle_conversation_end(
                                conversation_id=conversation_id,
                                user_id=dam_state.user_id or "cleanup_process",
                                summaries=None
                            )
                            
                            if result.get("success", False):
                                processed_count += 1
                                self.logger.info(f"Successfully processed stale conversation {conversation_id}")
                            else:
                                self.logger.warning(f"Failed to process stale conversation {conversation_id}")
                                
                        except Exception as e:
                            self.logger.error(f"Error processing stale conversation {conversation_id}: {str(e)}")
            
            # Remove stale states
            with self._state_lock:
                for conversation_id, _ in stale_conversations:
                    if conversation_id in self._dam_states:
                        del self._dam_states[conversation_id]
                        cleanup_count += 1
                        self.logger.debug(f"Cleaned up stale dam state: {conversation_id}")
            
            if cleanup_count > 0:
                self.logger.info(f"Cleaned up {cleanup_count} stale dam states, processed {processed_count} before cleanup")
            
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
