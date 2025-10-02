"""
Dam storage utilities for managing user content collections.
Each function has a single, focused responsibility.

"""
import time
import logging
from typing import Dict, List, Optional
from collections import deque
from app.models.crystal_dam_models import DamContent

logger = logging.getLogger(__name__)


def add_content_to_dam(user_dam: deque, content: DamContent) -> int:
    """Add content to a user's dam and return new size."""
    user_dam.append(content)
    return len(user_dam)


def clear_dam_contents(user_dam: deque) -> List[DamContent]:
    """Clear dam and return all contents as a list."""
    contents = list(user_dam)
    user_dam.clear()
    return contents


def get_dam_size(user_dam: deque) -> int:
    """Get the current size of a dam."""
    return len(user_dam)


def get_oldest_timestamp(user_dam: deque) -> Optional[float]:
    """Get timestamp of oldest content in dam."""
    if not user_dam:
        return None
    return user_dam[0].timestamp


def calculate_content_age(timestamp: Optional[float]) -> Optional[float]:
    """Calculate age of content in seconds from timestamp."""
    if timestamp is None:
        return None
    return time.time() - timestamp


def update_user_counters(
    token_counts: Dict[str, int], 
    word_counts: Dict[str, int], 
    user_id: str, 
    tokens: int, 
    words: int
) -> None:
    """Update token and word counters for a user."""
    token_counts[user_id] += tokens
    word_counts[user_id] += words


def reset_user_counters(
    token_counts: Dict[str, int], 
    word_counts: Dict[str, int], 
    user_id: str
) -> tuple[int, int]:
    """Reset counters for a user and return previous values."""
    previous_tokens = token_counts[user_id]
    previous_words = word_counts[user_id]
    
    token_counts[user_id] = 0
    word_counts[user_id] = 0
    
    return previous_tokens, previous_words


def get_user_counters(
    token_counts: Dict[str, int], 
    word_counts: Dict[str, int], 
    user_id: str
) -> tuple[int, int]:
    """Get current token and word counts for a user."""
    return token_counts[user_id], word_counts[user_id]


def restore_user_counters(
    token_counts: Dict[str, int], 
    word_counts: Dict[str, int], 
    user_id: str, 
    tokens: int, 
    words: int
) -> None:
    """Restore token and word counters for a user (used in error recovery)."""
    token_counts[user_id] += tokens
    word_counts[user_id] += words


def create_dam_item_summary(content: DamContent) -> Dict:
    """Create a summary dictionary for a dam content item."""
    return {
        "source": content.source.value,
        "source_id": content.source_id,
        "timestamp": content.timestamp,
        "content_preview": (
            content.content[:100] + "..." 
            if len(content.content) > 100 
            else content.content
        )
    }


def get_dam_items_summary(user_dam: deque) -> List[Dict]:
    """Get summary information for all items in a dam."""
    return [create_dam_item_summary(item) for item in list(user_dam)]


def sort_content_by_timestamp(content_list: List[DamContent]) -> List[DamContent]:
    """Sort content list by timestamp in chronological order."""
    return sorted(content_list, key=lambda x: x.timestamp)


def combine_content_text(content_list: List[DamContent]) -> str:
    """Combine formatted content from multiple DamContent items."""
    sorted_content = sort_content_by_timestamp(content_list)
    return "\n\n".join([
        content.get_formatted_content() 
        for content in sorted_content
    ])


def create_batch_metadata(content_list: List[DamContent]) -> Dict:
    """Create metadata dictionary for a batch of content."""
    if not content_list:
        return {}
    
    sorted_content = sort_content_by_timestamp(content_list)
    
    return {
        "batch_size": len(content_list),
        "sources": [c.source.value for c in content_list],
        "time_span": sorted_content[-1].timestamp - sorted_content[0].timestamp,
        "processed_at": time.time()
    }
