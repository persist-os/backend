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
    from app.agents.persona_crystallization.crystal_dam.batch_processor import (
        process_batch_to_shards_unified
    )
    
    batch_content = payload.get("batch_content", [])
    validate_convex_ids = payload.get("validate_convex_ids", True)
    
    logger.info(f"[EXECUTOR:SHARD] Extracting shards for user {user_id}, batch_size={len(batch_content)}")
    
    # Process batch through unified processor
    results: List[Tuple[str, Any]] = await process_batch_to_shards_unified(
        user_id=user_id,
        batch_content=batch_content,
        return_format="tuples",
        enable_formation_check=False,
        validate_convex_ids=validate_convex_ids
    )
    
    shard_ids = [convex_id for convex_id, _ in results if convex_id]
    
    logger.info(f"[EXECUTOR:SHARD] Created {len(shard_ids)} shards for user {user_id}")
    
    return {
        "shards_created": len(shard_ids),
        "shard_ids": shard_ids,
    }


@register_hook(JobType.SHARD_EXTRACTION)
async def shard_extraction_hook(user_id: str, result: Dict[str, Any]):
    """
    After shard extraction: Check if formation threshold met (activity-based trigger).
    
    Uses MAB to learn optimal timing - no time-based scheduling needed.
    """
    from app.agents.persona_crystallization.crystal_formation.formation_orchestrator import formation_orchestrator
    
    if result.get("shards_created", 0) > 0:
        try:
            logger.info(f"[HOOK:SHARD] Checking formation eligibility for {user_id}")
            await formation_orchestrator.check_and_trigger_formation(user_id)
        except Exception as e:
            logger.error(f"[HOOK:SHARD] Formation check failed: {e}", exc_info=True)
