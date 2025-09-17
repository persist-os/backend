"""
Token Dam State Management Utilities for Persona Crystallization System.

This module provides utilities for managing token dam state, validation,
and context building operations, extracted from the main service for modularity.
"""

import logging
import time
from typing import Dict, List, Any, Optional

from app.agents.persona_crystallization.utils.summary_integration_utils import (
    build_sliding_window_context,
    ProcessingContext,
    ConversationSummary,
    Message,
    create_conversation_summary_from_dict
)
from .token_dam_models import DamState, DamStatus, create_dam_state

# Configure logging
logger = logging.getLogger(__name__)


def get_or_create_dam_state(
    dam_states: Dict[str, DamState], 
    conversation_id: str,
    default_token_limit: int
) -> DamState:
    """Get existing dam state or create a new one."""
    if conversation_id not in dam_states:
        dam_states[conversation_id] = create_dam_state(
            conversation_id=conversation_id,
            token_limit=default_token_limit
        )
        logger.info(f"🆕 Created new dam state for conversation {conversation_id} with token limit {default_token_limit}")
    
    return dam_states[conversation_id]


def validate_message_structure(message: Dict[str, Any]) -> bool:
    """Validate message format and content."""
    if not isinstance(message, dict):
        logger.debug(f"Message validation failed: not a dict, got {type(message)}")
        return False
    
    if 'content' not in message:
        logger.debug(f"Message validation failed: missing 'content' field")
        return False
    
    content = message.get('content')
    if not isinstance(content, str):
        logger.debug(f"Message validation failed: content is not a string, got {type(content)}")
        return False
    
    if not content.strip():
        logger.debug(f"Message validation failed: content is empty after strip")
        return False
    
    return True


async def build_processing_context(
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
        
        logger.debug(f"Built processing context with {context.total_tokens} tokens")
        return context
        
    except Exception as e:
        logger.error(f"Error building processing context: {str(e)}")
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


def manage_message_retention(dam_state: DamState, max_message_retention: int) -> int:
    """Manage memory by limiting retained messages."""
    if len(dam_state.accumulated_messages) > max_message_retention:
        removed_count = len(dam_state.accumulated_messages) - max_message_retention
        dam_state.accumulated_messages = dam_state.accumulated_messages[removed_count:]
        logger.warning(f"Trimmed {removed_count} old messages from dam {dam_state.conversation_id}")
        return removed_count
    return 0


def update_dam_status_based_on_tokens(dam_state: DamState) -> None:
    """Update dam status based on current token accumulation."""
    if dam_state.accumulated_tokens >= dam_state.token_limit:
        dam_state.status = DamStatus.THRESHOLD_REACHED
        logger.info(f"Token threshold reached for conversation {dam_state.conversation_id}: "
                   f"{dam_state.accumulated_tokens} >= {dam_state.token_limit}")
    elif dam_state.accumulated_tokens > 0:
        dam_state.status = DamStatus.ACCUMULATING
        logger.debug(f"Accumulating tokens for conversation {dam_state.conversation_id}: "
                    f"{dam_state.accumulated_tokens}/{dam_state.token_limit}")
    else:
        dam_state.status = DamStatus.EMPTY


def should_trigger_processing(dam_state: DamState, active_processing: set) -> bool:
    """Determine if dam should trigger processing."""
    conversation_id = dam_state.conversation_id
    
    # Check if already processing
    if conversation_id in active_processing:
        logger.debug(f"Conversation {conversation_id} already processing")
        return False
    
    # Check token threshold
    should_trigger = (
        dam_state.status == DamStatus.THRESHOLD_REACHED and
        dam_state.accumulated_tokens >= dam_state.token_limit and
        dam_state.message_count > 0
    )
    
    if should_trigger:
        logger.info(f"🪣 ✅ TRIGGER {conversation_id}: {dam_state.accumulated_tokens} tokens >= {dam_state.token_limit}")
    else:
        logger.debug(f"🪣 ❌ No trigger {conversation_id}: {dam_state.accumulated_tokens} tokens < {dam_state.token_limit}")
    
    return should_trigger


def create_processing_history_entry(dam_state: DamState, trigger_reason: str) -> Dict[str, Any]:
    """Create processing history entry for dam state."""
    return {
        "timestamp": time.time(),
        "tokens_processed": dam_state.accumulated_tokens,
        "messages_processed": dam_state.message_count,
        "trigger_reason": trigger_reason
    }


def reset_dam_accumulation_state(dam_state: DamState) -> None:
    """Reset the accumulation state of a dam after processing."""
    dam_state.accumulated_tokens = 0
    dam_state.accumulated_messages.clear()
    dam_state.message_count = 0
    dam_state.last_checkpoint = time.time()
    dam_state.status = DamStatus.EMPTY
    dam_state.error_count = 0
    dam_state.last_error = None
