"""
Batch processing utilities for crystal dam.
"""
import logging
from typing import List, Tuple
from app.models.crystal_dam_models import DamContent
from app.agents.persona_crystallization.shard_formation.shard_agent import process_batch_to_shards
from .dam_storage import combine_content_text, create_batch_metadata

logger = logging.getLogger(__name__)


async def process_batch_to_shards_with_validation(
    user_id: str, 
    batch_content: List[DamContent]
) -> List[Tuple[str, any]]:
    """Process batch content to shards with validation."""
    combined_content = combine_content_text(batch_content)
    batch_metadata = create_batch_metadata(batch_content)
    
    formatted_content = f"BATCH METADATA: {batch_metadata}\n\n{combined_content}"
    
    shards = await process_batch_to_shards(user_id, formatted_content)
    
    # Validate all shards were saved
    for i, (convex_id, shard) in enumerate(shards):
        if not convex_id:
            raise ValueError(f"Shard {i} was not saved properly - no Convex ID returned")
    
    return shards


def update_stats_after_processing(
    stats: dict,
    batch_size: int,
    batch_tokens: int,
    batch_words: int
) -> None:
    """Update statistics after successful processing."""
    stats["total_processed"] += batch_size
    stats["total_tokens_processed"] += batch_tokens
    stats["total_words_processed"] += batch_words
    stats["total_batches"] += 1
