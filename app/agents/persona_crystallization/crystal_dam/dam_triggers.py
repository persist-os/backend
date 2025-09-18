"""
Dam trigger utilities for determining when content should be processed.
Each function has a single, focused responsibility.
"""
import logging
from typing import Dict, Tuple

logger = logging.getLogger(__name__)


def check_token_trigger(current_tokens: int, max_tokens: int) -> bool:
    """Check if token threshold has been reached."""
    return current_tokens >= max_tokens


def check_word_trigger(current_words: int, max_words: int) -> bool:
    """Check if word threshold has been reached."""
    return current_words >= max_words


def check_item_trigger(current_items: int, max_items: int) -> bool:
    """Check if item count threshold has been reached."""
    return current_items >= max_items


def determine_trigger_reason(
    current_tokens: int, max_tokens: int,
    current_words: int, max_words: int,
    current_items: int, max_items: int
) -> Tuple[bool, str]:
    """
    Determine if any trigger condition is met and return the reason.
    
    Returns:
        Tuple of (should_trigger, reason)
    """
    if check_token_trigger(current_tokens, max_tokens):
        return True, f"Token trigger: {current_tokens} >= {max_tokens}"
    
    if check_word_trigger(current_words, max_words):
        return True, f"Word trigger: {current_words} >= {max_words}"
    
    if check_item_trigger(current_items, max_items):
        return True, f"Item count safety trigger: {current_items} >= {max_items}"
    
    return False, "No trigger conditions met"


def log_trigger_event(user_id: str, reason: str):
    """Log when a trigger event occurs."""
    logger.info(f"Trigger hit for user {user_id}: {reason}")


def log_timer_start(user_id: str, current_tokens: int, current_words: int, current_items: int):
    """Log when a timer is started for a user."""
    logger.debug(f"Starting timer for user {user_id} - current: {current_tokens} tokens, {current_words} words, {current_items} items")


def calculate_progress_percentage(current: int, maximum: int) -> float:
    """Calculate progress percentage towards a threshold."""
    if maximum <= 0:
        return 0.0
    return min(100.0, (current / maximum) * 100.0)


def format_progress_string(current: int, maximum: int) -> str:
    """Format a progress string with current/max and percentage."""
    percentage = calculate_progress_percentage(current, maximum)
    return f"{current}/{maximum} ({percentage:.1f}%)"


def get_trigger_status(
    current_tokens: int, max_tokens: int,
    current_words: int, max_words: int,
    current_items: int, max_items: int
) -> Dict[str, str]:
    """Get formatted trigger status for all thresholds."""
    return {
        "token_progress": format_progress_string(current_tokens, max_tokens),
        "word_progress": format_progress_string(current_words, max_words),
        "item_progress": format_progress_string(current_items, max_items)
    }
