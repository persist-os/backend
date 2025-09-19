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


def get_dam_fullness_metrics(
    current_tokens: int, max_tokens: int,
    current_words: int, max_words: int,
    current_items: int, max_items: int
) -> Dict[str, any]:
    """
    Get comprehensive dam fullness metrics with detailed percentages and status.
    
    Returns:
        Dict with detailed fullness information including percentages, ratios, and status
    """
    # Calculate percentages
    token_percentage = calculate_progress_percentage(current_tokens, max_tokens)
    word_percentage = calculate_progress_percentage(current_words, max_words)
    item_percentage = calculate_progress_percentage(current_items, max_items)
    
    # Calculate overall fullness (average of all metrics)
    overall_percentage = (token_percentage + word_percentage + item_percentage) / 3.0
    
    # Determine fullness status
    if overall_percentage >= 100:
        fullness_status = "FULL - Processing triggered"
    elif overall_percentage >= 80:
        fullness_status = "CRITICAL - Near capacity"
    elif overall_percentage >= 60:
        fullness_status = "HIGH - Approaching limits"
    elif overall_percentage >= 40:
        fullness_status = "MODERATE - Building up"
    elif overall_percentage >= 20:
        fullness_status = "LOW - Early accumulation"
    else:
        fullness_status = "MINIMAL - Just starting"
    
    # Calculate remaining capacity
    remaining_tokens = max(0, max_tokens - current_tokens)
    remaining_words = max(0, max_words - current_words)
    remaining_items = max(0, max_items - current_items)
    
    # Calculate ratios
    token_ratio = current_tokens / max_tokens if max_tokens > 0 else 0
    word_ratio = current_words / max_words if max_words > 0 else 0
    item_ratio = current_items / max_items if max_items > 0 else 0
    
    return {
        # Current values
        "current_tokens": current_tokens,
        "current_words": current_words,
        "current_items": current_items,
        
        # Maximum thresholds
        "max_tokens": max_tokens,
        "max_words": max_words,
        "max_items": max_items,
        
        # Percentages
        "token_percentage": round(token_percentage, 2),
        "word_percentage": round(word_percentage, 2),
        "item_percentage": round(item_percentage, 2),
        "overall_percentage": round(overall_percentage, 2),
        
        # Ratios (0.0 to 1.0)
        "token_ratio": round(token_ratio, 3),
        "word_ratio": round(word_ratio, 3),
        "item_ratio": round(item_ratio, 3),
        
        # Remaining capacity
        "remaining_tokens": remaining_tokens,
        "remaining_words": remaining_words,
        "remaining_items": remaining_items,
        
        # Status
        "fullness_status": fullness_status,
        "is_full": overall_percentage >= 100,
        "is_critical": overall_percentage >= 80,
        "is_high": overall_percentage >= 60,
        
        # Formatted strings
        "token_progress": format_progress_string(current_tokens, max_tokens),
        "word_progress": format_progress_string(current_words, max_words),
        "item_progress": format_progress_string(current_items, max_items),
        "overall_progress": f"{overall_percentage:.1f}%"
    }


def log_dam_fullness(user_id: str, fullness_metrics: Dict[str, any], context: str = ""):
    """
    Log comprehensive dam fullness information.
    
    Args:
        user_id: User identifier
        fullness_metrics: Metrics from get_dam_fullness_metrics()
        context: Additional context for the log message
    """
    context_prefix = f"[{context}] " if context else ""
    
    logger.info(
        f"🏔️ {context_prefix}DAM STATUS for user {user_id}: "
        f"{fullness_metrics['fullness_status']} "
        f"({fullness_metrics['overall_progress']}) - "
        f"Tokens: {fullness_metrics['token_progress']}, "
        f"Words: {fullness_metrics['word_progress']}, "
        f"Items: {fullness_metrics['item_progress']}"
    )
    
    # Log detailed breakdown for critical/high states
    if fullness_metrics['is_critical']:
        logger.warning(
            f"⚠️ DAM CRITICAL for user {user_id}: "
            f"Token ratio: {fullness_metrics['token_ratio']:.3f}, "
            f"Word ratio: {fullness_metrics['word_ratio']:.3f}, "
            f"Item ratio: {fullness_metrics['item_ratio']:.3f} - "
            f"Remaining: {fullness_metrics['remaining_tokens']} tokens, "
            f"{fullness_metrics['remaining_words']} words, "
            f"{fullness_metrics['remaining_items']} items"
        )
