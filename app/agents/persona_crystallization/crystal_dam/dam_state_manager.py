"""
Dam State Manager: Atomic operations for managing dam content and counters together.
Eliminates repeated operation pairs by providing unified state management.

Atomic operations are critical for ensuring data consistency and preventing race conditions. The difference between normal operations and atomic operations is that atomic operations are guaranteed to be executed in a single thread, while normal operations are not.
"""
import logging
from typing import Dict, List, Optional, Tuple
from collections import deque
from app.models.crystal_dam_models import DamContent
from .dam_storage import (
    add_content_to_dam, clear_dam_contents, get_dam_size,
    update_user_counters, reset_user_counters, get_user_counters,
    get_oldest_timestamp, calculate_content_age, get_dam_items_summary
)

logger = logging.getLogger(__name__)


class DamStateManager:
    """
    Manages atomic dam state operations combining storage and counter management.
    Eliminates the need for repeated operation pairs throughout the codebase.
    """
    
    def __init__(self, user_dams: Dict[str, deque], token_counts: Dict[str, int], 
                 word_counts: Dict[str, int]):
        """Initialize with references to the storage structures."""
        self._user_dams = user_dams
        self._token_counts = token_counts
        self._word_counts = word_counts
    
    def add_content_with_counters(self, user_id: str, content: DamContent, 
                                tokens: int, words: int) -> Tuple[int, int, int]:
        """
        Atomically add content to dam and update counters.
        
        Returns:
            Tuple of (new_dam_size, total_tokens, total_words)
        """
        logger.debug(f"[DAM_STATE] 📦 Adding content - user: {user_id}, content_tokens: {tokens}, content_words: {words}")
        
        dam_size = add_content_to_dam(self._user_dams[user_id], content)
        logger.debug(f"[DAM_STATE] ✅ Content added to dam - user: {user_id}, new_dam_size: {dam_size}")
        
        update_user_counters(self._token_counts, self._word_counts, user_id, tokens, words)
        total_tokens, total_words = get_user_counters(self._token_counts, self._word_counts, user_id)
        
        logger.info(f"[DAM_STATE] ✅ Content added with counters - user: {user_id}, dam_size: {dam_size}, total_tokens: {total_tokens}, total_words: {total_words}")
        return dam_size, total_tokens, total_words
    
    def clear_dam_with_counters(self, user_id: str) -> Tuple[List[DamContent], int, int]:
        """
        Atomically clear dam contents and reset counters.
        
        Returns:
            Tuple of (cleared_content, tokens_cleared, words_cleared)
        """
        logger.info(f"[DAM_STATE] 🗑️ CLEAR_DAM START - user: {user_id}")
        
        batch_content = clear_dam_contents(self._user_dams[user_id])
        logger.debug(f"[DAM_STATE] ✅ Dam contents cleared - user: {user_id}, items_cleared: {len(batch_content)}")
        
        tokens_cleared, words_cleared = reset_user_counters(self._token_counts, self._word_counts, user_id)
        logger.debug(f"[DAM_STATE] ✅ Counters reset - user: {user_id}, tokens_cleared: {tokens_cleared}, words_cleared: {words_cleared}")
        
        logger.info(f"[DAM_STATE] ✅ CLEAR_DAM COMPLETE - user: {user_id}, items: {len(batch_content)}, tokens: {tokens_cleared}, words: {words_cleared}")
        return batch_content, tokens_cleared, words_cleared
    
    def get_dam_state(self, user_id: str) -> Tuple[int, int, int]:
        """
        Get complete dam state including size and counters.
        
        Returns:
            Tuple of (dam_size, total_tokens, total_words)
        """
        dam_size = get_dam_size(self._user_dams[user_id])
        total_tokens, total_words = get_user_counters(self._token_counts, self._word_counts, user_id)
        
        return dam_size, total_tokens, total_words
    
    def get_comprehensive_status(self, user_id: str) -> Dict:
        """
        Get comprehensive dam status including metadata.
        
        Returns:
            Dictionary with all dam state information
        """
        dam_size = get_dam_size(self._user_dams[user_id])
        total_tokens, total_words = get_user_counters(self._token_counts, self._word_counts, user_id)
        oldest_timestamp = get_oldest_timestamp(self._user_dams[user_id])
        dam_items = get_dam_items_summary(self._user_dams[user_id])
        
        return {
            "dam_size": dam_size,
            "total_tokens": total_tokens,
            "total_words": total_words,
            "oldest_timestamp": oldest_timestamp,
            "oldest_content_age": calculate_content_age(oldest_timestamp),
            "dam_items": dam_items
        }
    
    def restore_content_with_counters(self, user_id: str, content_list: List[DamContent], 
                                    tokens: int, words: int) -> Tuple[int, int, int]:
        """
        Atomically restore content to dam and update counters (for error recovery).
        
        Returns:
            Tuple of (new_dam_size, total_tokens, total_words)
        """
        logger.info(f"[DAM_STATE] ♻️ RESTORE_CONTENT START - user: {user_id}, items_to_restore: {len(content_list)}, tokens: {tokens}, words: {words}")
        
        # Add all content back to the dam
        for i, content in enumerate(content_list):
            add_content_to_dam(self._user_dams[user_id], content)
            logger.debug(f"[DAM_STATE] 📦 Restored content item {i+1}/{len(content_list)} - user: {user_id}")
        
        logger.debug(f"[DAM_STATE] ✅ All content restored to dam - user: {user_id}")
        
        # Update counters
        update_user_counters(self._token_counts, self._word_counts, user_id, tokens, words)
        logger.debug(f"[DAM_STATE] ✅ Counters updated - user: {user_id}, added_tokens: {tokens}, added_words: {words}")
        
        # Get final state
        dam_size = get_dam_size(self._user_dams[user_id])
        total_tokens, total_words = get_user_counters(self._token_counts, self._word_counts, user_id)
        
        logger.info(f"[DAM_STATE] ✅ RESTORE_CONTENT COMPLETE - user: {user_id}, items: {len(content_list)}, final_dam_size: {dam_size}, final_tokens: {total_tokens}, final_words: {total_words}")
        return dam_size, total_tokens, total_words
    
    def has_content(self, user_id: str) -> bool:
        """Check if user has any content in dam."""
        return get_dam_size(self._user_dams[user_id]) > 0
    
