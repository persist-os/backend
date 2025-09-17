"""
Token Dam Processing Utilities for Persona Crystallization System.

This module provides processing operations for token dam triggers,
conversation end handling, and processing result assembly.
"""

import logging
import time
from typing import Dict, List, Any, Optional, Set

from .token_dam_models import DamState, DamStatus, TokenDamError
from .token_dam_state_utils import (
    build_processing_context, create_processing_history_entry, 
    reset_dam_accumulation_state
)
from .trace_extraction_service import TraceExtractionService

# Configure logging
logger = logging.getLogger(__name__)


async def trigger_dam_processing_async(
    conversation_id: str,
    user_id: str,
    dam_state: DamState,
    active_processing: Set[str],
    summaries: Optional[List[Dict[str, Any]]] = None,
    force_process: bool = False,
    trigger_reason: str = "token_limit_reached"
) -> Dict[str, Any]:
    """
    Trigger dam processing for the conversation when threshold is reached.
    
    Args:
        conversation_id: Unique identifier for the conversation
        user_id: User identifier for the conversation
        dam_state: Current dam state
        active_processing: Set of conversations currently being processed
        summaries: Optional list of conversation summaries for context
        force_process: If True, process even if below threshold (for conversation end)
        trigger_reason: Reason for triggering (for logging and history)
        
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
        logger.info(f"🪣 🚀 Processing dam {conversation_id}: {trigger_reason}")
        
        # Mark as processing
        if conversation_id in active_processing:
            logger.warning(f"Processing already in progress for {conversation_id}")
            return {
                **processing_result,
                "errors": ["Processing already in progress for this conversation"]
            }
        
        active_processing.add(conversation_id)
        
        # Check if processing should proceed
        if not force_process and dam_state.status != DamStatus.THRESHOLD_REACHED:
            active_processing.discard(conversation_id)
            return {
                **processing_result,
                "errors": ["Dam not ready for processing - use force_process=True for conversation end"]
            }
        
        # Allow processing if forced (conversation end) even with accumulated tokens
        if force_process and dam_state.accumulated_tokens == 0:
            active_processing.discard(conversation_id)
            return {
                **processing_result,
                "errors": ["No tokens accumulated - nothing to process"]
            }
        
        # Update status
        dam_state.status = DamStatus.PROCESSING
        
        try:
            # Build processing context using summary integration utilities
            context = await build_processing_context(dam_state, summaries)
            processing_result["context_built"] = True
            
            # Capture values before reset
            tokens_processed = dam_state.accumulated_tokens
            messages_processed = dam_state.message_count
            
            # Trigger trace extraction from accumulated conversation data
            trace_extraction_result = await _trigger_trace_extraction(
                conversation_id=conversation_id,
                user_id=user_id,
                dam_state=dam_state,
                context=context
            )
            
            # Create processing history entry
            history_entry = create_processing_history_entry(dam_state, trigger_reason)
            dam_state.processing_history.append(history_entry)
            
            # Keep only last 10 history entries
            if len(dam_state.processing_history) > 10:
                dam_state.processing_history = dam_state.processing_history[-10:]
            
            # Reset dam state after successful trigger
            reset_dam_accumulation_state(dam_state)
            
            # Calculate accumulation time
            accumulation_time = time.time() - history_entry["timestamp"]
            
            processing_result.update({
                "success": True,
                "tokens_processed": tokens_processed,
                "messages_processed": messages_processed,
                "accumulation_time": accumulation_time,
                "context_tokens": context.total_tokens,
                "context_summary_tokens": context.summary_tokens,
                "context_message_tokens": context.message_tokens,
                "context_truncated": context.truncated,
                "trace_extraction": trace_extraction_result
            })
            
            logger.info(f"🪣 ✅ Processed {conversation_id}: {tokens_processed} tokens, {messages_processed} messages")
            
        finally:
            # Always remove from active processing
            active_processing.discard(conversation_id)
        
        return processing_result
        
    except Exception as e:
        error_msg = f"Error triggering dam processing for {conversation_id}: {str(e)}"
        logger.error(error_msg, exc_info=True)
        
        processing_result["errors"].append(error_msg)
        
        # Update error tracking
        dam_state.error_count += 1
        dam_state.last_error = error_msg
        dam_state.status = DamStatus.ERROR
        
        active_processing.discard(conversation_id)
        
        return processing_result


async def handle_conversation_end_async(
    conversation_id: str,
    user_id: str,
    dam_state: DamState,
    active_processing: Set[str],
    summaries: Optional[List[Dict[str, Any]]] = None
) -> Dict[str, Any]:
    """
    Handle conversation ending by processing any accumulated messages regardless of token count.
    
    This ensures no conversation is left unprocessed, even if it doesn't reach the token threshold.
    
    Args:
        conversation_id: Unique identifier for the conversation
        user_id: User identifier for the conversation
        dam_state: Current dam state
        active_processing: Set of conversations currently being processed
        summaries: Optional list of conversation summaries for context
        
    Returns:
        Dictionary containing processing results
    """
    try:
        # Check if there's anything to process
        if dam_state.accumulated_tokens == 0 or dam_state.message_count == 0:
            logger.debug(f"No content to process for conversation {conversation_id} on end")
            return {
                "success": True,
                "conversation_id": conversation_id,
                "tokens_processed": 0,
                "messages_processed": 0,
                "reason": "no_content_to_process"
            }
        
        logger.info(f"Processing conversation end for {conversation_id}: "
                   f"{dam_state.accumulated_tokens} tokens, "
                   f"{dam_state.message_count} messages")
        
        # Force processing with conversation end trigger
        result = await trigger_dam_processing_async(
            conversation_id=conversation_id,
            user_id=user_id,
            dam_state=dam_state,
            active_processing=active_processing,
            summaries=summaries,
            force_process=True,
            trigger_reason="conversation_ended"
        )
        
        if result.get("success", False):
            logger.info(f"Successfully processed conversation end for {conversation_id}")
        else:
            logger.warning(f"Failed to process conversation end for {conversation_id}: {result.get('errors', [])}")
        
        return result
        
    except Exception as e:
        error_msg = f"Error handling conversation end for {conversation_id}: {str(e)}"
        logger.error(error_msg, exc_info=True)
        return {
            "success": False,
            "conversation_id": conversation_id,
            "error": error_msg,
            "tokens_processed": 0,
            "messages_processed": 0
        }


def validate_processing_preconditions(
    dam_state: DamState,
    active_processing: Set[str],
    force_process: bool = False
) -> tuple[bool, List[str]]:
    """Validate preconditions for processing."""
    errors = []
    
    # Check if already processing
    if dam_state.conversation_id in active_processing:
        errors.append("Processing already in progress for this conversation")
    
    # Check if processing should proceed
    if not force_process and dam_state.status != DamStatus.THRESHOLD_REACHED:
        errors.append("Dam not ready for processing - use force_process=True for conversation end")
    
    # Check for content to process
    if force_process and dam_state.accumulated_tokens == 0:
        errors.append("No tokens accumulated - nothing to process")
    
    return len(errors) == 0, errors


async def _trigger_trace_extraction(
    conversation_id: str,
    user_id: str,
    dam_state: DamState,
    context: Any
) -> Dict[str, Any]:
    """
    Trigger trace extraction from accumulated conversation data.
    
    Args:
        conversation_id: Unique identifier for the conversation
        user_id: User identifier for the conversation
        dam_state: Current dam state with accumulated messages
        context: Processing context from build_processing_context
        
    Returns:
        Dictionary containing trace extraction results
    """
    try:
        # Initialize trace extraction service
        trace_service = TraceExtractionService()
        
        # Convert accumulated messages to conversation data format
        conversation_data = {
            "conversation_id": conversation_id,
            "messages": dam_state.accumulated_messages,
            "metadata": {
                "accumulated_tokens": dam_state.accumulated_tokens,
                "message_count": dam_state.message_count,
                "token_limit": dam_state.token_limit,
                "processing_timestamp": time.time()
            }
        }
        
        logger.info(f"🧠 Triggering trace extraction for {conversation_id}: "
                   f"{dam_state.message_count} messages, {dam_state.accumulated_tokens} tokens")
        
        # Extract traces from conversation (this will also store them to Convex)
        extraction_result = await trace_service.extract_traces_from_conversation(
            conversation_data=conversation_data,
            user_id=user_id,
            session_id=f"dam_trigger_{conversation_id}",
            store_to_convex=True  # Automatically store traces
        )
        
        if extraction_result.get("success", False):
            traces_count = extraction_result.get("traces_count", 0)
            logger.info(f"🧠 ✅ Trace extraction completed for {conversation_id}: "
                       f"{traces_count} traces extracted and stored")
        else:
            errors = extraction_result.get("errors", ["Unknown error"])
            logger.warning(f"🧠 ⚠️ Trace extraction failed for {conversation_id}: {'; '.join(errors)}")
        
        return extraction_result
        
    except Exception as e:
        error_msg = f"Error during trace extraction for {conversation_id}: {str(e)}"
        logger.error(error_msg, exc_info=True)
        return {
            "success": False,
            "error": error_msg,
            "traces_count": 0
        }


def create_processing_metadata(
    tokens_processed: int,
    messages_processed: int,
    accumulation_time: float,
    context_tokens: int,
    context_summary_tokens: int,
    context_message_tokens: int,
    context_truncated: bool
) -> Dict[str, Any]:
    """Create processing metadata for result."""
    return {
        "tokens_processed": tokens_processed,
        "messages_processed": messages_processed,
        "accumulation_time": accumulation_time,
        "context_tokens": context_tokens,
        "context_summary_tokens": context_summary_tokens,
        "context_message_tokens": context_message_tokens,
        "context_truncated": context_truncated,
        "processing_timestamp": time.time()
    }
