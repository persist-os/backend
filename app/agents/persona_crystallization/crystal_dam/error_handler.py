"""
Error handling utilities for crystal dam operations.
"""
import logging
from typing import List, Dict
from collections import deque
from app.models.crystal_dam_models import DamContent
from .dam_storage import restore_user_counters

logger = logging.getLogger(__name__)

RECOVERABLE_ERRORS = ['network', 'timeout', 'connection', 'service unavailable']


def is_recoverable_error(error: Exception) -> bool:
    """Check if error is recoverable based on error message."""
    error_msg = str(error).lower()
    return any(recoverable in error_msg for recoverable in RECOVERABLE_ERRORS)


def handle_processing_error(
    error: Exception,
    user_id: str,
    batch_content: List[DamContent],
    batch_tokens: int,
    batch_words: int,
    max_items: int,
    user_dam: deque,
    token_counts: Dict[str, int],
    word_counts: Dict[str, int],
    user_lock
) -> None:
    """Handle processing errors with recovery logic."""
    logger.error(f"Error processing dam for user {user_id}: {str(error)}", exc_info=True)
    
    # Don't re-add in debug mode (max_items=1) to prevent infinite loops
    if max_items <= 1:
        logger.error(f"Debug mode: discarding failed batch of {len(batch_content)} items for user {user_id}")
        return
    
    if is_recoverable_error(error):
        logger.warning(f"Recoverable error: re-adding {len(batch_content)} items for user {user_id}")
        with user_lock:
            user_dam.extendleft(reversed(batch_content))
            restore_user_counters(token_counts, word_counts, user_id, batch_tokens, batch_words)
    else:
        logger.error(f"Non-recoverable error: discarding {len(batch_content)} items for user {user_id}")
