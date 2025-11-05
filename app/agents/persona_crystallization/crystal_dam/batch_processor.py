"""
Batch processing utilities for crystal dam.
Primarily used for robust shard generation and formation eligibility check.
Features:
- Robust formation eligibility check with exponential backoff and fallback scheduling
- Unified batch processing function that handles all shard generation scenarios
- Task monitoring and metrics tracking
- Fallback scheduling mechanism
- Task status monitoring
- Comprehensive error handling and logging
- Performance monitoring and statistics
"""
import asyncio
import logging
import time
from typing import List, Tuple, Dict, Any, Optional, Union
from app.models.crystal_dam_models import DamContent
# TimerManager removed - was only used for formation check fallbacks
# FormationCheckUtility removed - cognitive fields now per-conversation
from collections import Counter

logger = logging.getLogger(__name__)

# Maximum words per shard extraction call to prevent JSON generation issues
MAX_WORDS_PER_SHARD_EXTRACTION = 30000  # Conservative limit for reliable JSON generation

# Maximum shards per extraction call to prevent JSON generation failures
MAX_SHARDS_PER_EXTRACTION = 10  # Hard limit - LLM struggles with larger JSON arrays


def extract_context_from_batch(batch_content: List[DamContent]) -> Dict[str, Optional[str]]:
    """
    Extract project/widget/conversation context from batch content.
    Uses majority/consensus if multiple contexts exist.
    
    Args:
        batch_content: List of DamContent objects
        
    Returns:
        Dict with project_id, widget_id, conversation_id (or None if no consensus)
    """
    if not batch_content:
        return {"project_id": None, "widget_id": None, "conversation_id": None}
    
    # Collect all context values
    project_ids = [item.project_id for item in batch_content if item.project_id]
    widget_ids = [item.widget_id for item in batch_content if item.widget_id]
    conversation_ids = [item.conversation_id for item in batch_content if item.conversation_id]
    
    # Use most common context (or None if no consensus)
    most_common_project = Counter(project_ids).most_common(1)[0][0] if project_ids else None
    most_common_widget = Counter(widget_ids).most_common(1)[0][0] if widget_ids else None
    most_common_conversation = Counter(conversation_ids).most_common(1)[0][0] if conversation_ids else None
    
    return {
        "project_id": most_common_project,
        "widget_id": most_common_widget,
        "conversation_id": most_common_conversation
    }


def extract_source_ids_from_batch(batch_content: List[DamContent]) -> List[str]:
    """
    Extract all source IDs from batch content for shard linkage.
    
    Args:
        batch_content: List of DamContent objects
        
    Returns:
        List of unique source IDs (conversation_id, note_id, etc.)
    """
    if not batch_content:
        return []
    
    # Collect all source IDs, filtering out None values
    source_ids = [item.source_id for item in batch_content if item.source_id]
    
    # Log warning if we have content but no source IDs (this should never happen)
    if batch_content and not source_ids:
        logger.warning(
            f"[BATCH_PROCESSOR] ⚠️ CRITICAL: {len(batch_content)} items in batch but NO source IDs found! "
            f"This will result in shards with blank sourceIds. Items: {[item.source.value for item in batch_content]}"
        )
    
    # Return unique source IDs (preserve order)
    unique_source_ids = []
    seen = set()
    for source_id in source_ids:
        if source_id not in seen:
            unique_source_ids.append(source_id)
            seen.add(source_id)
    
    logger.info(f"[BATCH_PROCESSOR] ✅ Extracted {len(unique_source_ids)} unique source IDs from {len(batch_content)} items")
    return unique_source_ids


# REMOVED: TaskStatus, TaskMonitor, and all formation check monitoring code
# Cognitive fields are now per-conversation, created automatically on conversation start.
# Crystal dam only creates shards/stardust, not cognitive fields.


def update_stats_after_processing(
    stats: dict,
    batch_size: int,
    batch_tokens: int,
    batch_words: int
) -> None:
    """Update statistics after successful processing."""
    # Increment all cumulative counters for performance monitoring
    stats["total_processed"] = stats.get("total_processed", 0) + batch_size
    stats["total_tokens_processed"] = stats.get("total_tokens_processed", 0) + batch_tokens
    stats["total_words_processed"] = stats.get("total_words_processed", 0) + batch_words
    stats["total_batches"] = stats.get("total_batches", 0) + 1
