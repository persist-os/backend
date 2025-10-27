"""
Shard Extraction Executor & Hook

Processes content batches into crystal shards and triggers downstream jobs.
"""

import logging
from typing import Dict, Any, List, Tuple

from app.background_jobs.executors import register_executor, register_hook
from app.background_jobs.types.job_types import JobType

logger = logging.getLogger(__name__)


@register_executor(JobType.SHARD_EXTRACTION)
async def execute_shard_extraction(user_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    """
    Execute shard extraction from batch content.
    
    Args:
        user_id: User ID
        payload: {
            batch_content: List[Dict], 
            batch_size: int,
            validate_convex_ids: bool
        }
    
    Returns:
        {shards_created: int, shard_ids: list}
    """
    from app.agents.persona_crystallization.crystal_dam.dual_species_processor import (
        process_batch_to_dual_species_unified
    )
    
    batch_content = payload.get("batch_content", [])
    validate_convex_ids = payload.get("validate_convex_ids", True)
    
    logger.info(f"[EXECUTOR:SHARD] Extracting shards for user {user_id}, batch_size={len(batch_content)}")
    
    # Process batch through dual species processor
    result = await process_batch_to_dual_species_unified(
        user_id=user_id,
        batch_content=batch_content,
        return_format="tuples",
        enable_formation_check=True,  # ✅ ENABLE formation check after shard creation
        validate_convex_ids=validate_convex_ids,
        enable_stardust_extraction=True
    )
    
    # Extract shards from the result
    shard_results = result["shards"]
    shard_ids = [convex_id for convex_id, _ in shard_results if convex_id]
    
    logger.info(f"[EXECUTOR:SHARD] Created {len(shard_ids)} shards for user {user_id}")
    
    return {
        "shards_created": len(shard_ids),
        "shard_ids": shard_ids,
    }
