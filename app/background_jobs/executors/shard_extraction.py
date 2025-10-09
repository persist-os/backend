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
    
    ASYNC function - calls async shard processing.
    
    Args:
        user_id: User ID
        payload: {
            batch_content: List[Dict], 
            batch_size: int,
            enable_formation_check: bool,
            validate_convex_ids: bool
        }
    
    Returns:
        {shards_created: int, shard_ids: list, should_trigger_formation: bool}
    """
    from app.agents.persona_crystallization.crystal_dam.batch_processor import (
        process_batch_to_shards_unified
    )
    
    batch_content = payload.get("batch_content", [])
    enable_formation_check = payload.get("enable_formation_check", False)
    validate_convex_ids = payload.get("validate_convex_ids", True)
    
    logger.info(f"[EXECUTOR:SHARD] Extracting shards for user {user_id}, batch_size={len(batch_content)}, enable_formation_check={enable_formation_check}")
    
    # Process batch through unified processor (async)
    # Returns List[Tuple[str, shard]] - we just need the IDs
    # Note: We pass enable_formation_check=False here to avoid double-triggering
    # (batch processor has its own trigger logic). We handle triggering in the post-hook.
    results: List[Tuple[str, Any]] = await process_batch_to_shards_unified(
        user_id=user_id,
        batch_content=batch_content,
        return_format="tuples",
        enable_formation_check=False,  # Avoid double-trigger; we handle in post-hook
        validate_convex_ids=validate_convex_ids
    )
    
    shard_ids = [convex_id for convex_id, _ in results if convex_id]
    
    # Determine if formation should trigger based on the flag from the payload
    # This allows the dam to control when formation happens (disabled for bulk imports)
    should_trigger = enable_formation_check and len(shard_ids) > 0
    
    logger.info(
        f"[EXECUTOR:SHARD] Created {len(shard_ids)} shards for user {user_id}, "
        f"trigger_formation={should_trigger}"
    )
    
    return {
        "shards_created": len(shard_ids),
        "shard_ids": shard_ids,
        "should_trigger_formation": should_trigger,
    }


@register_hook(JobType.SHARD_EXTRACTION)
async def shard_extraction_hook(user_id: str, result: Dict[str, Any]):
    """
    After shard extraction: Trigger stardust detection AND formation if threshold met.
    
    Uses generic trigger function for clean, concise code.
    """
    from app.background_jobs.job_trigger import trigger_background_job
    from app.background_jobs.types.job_types import JobPriority
    
    # Trigger formation if threshold met
    if result.get("should_trigger_formation", False):
        try:
            # Publish briefing event for dam overflow/threshold reached
            try:
                from app.convex_toolkit.api import briefing_room_convex
                
                await briefing_room_convex.publish_system_intelligence_briefing(
                    user_id=user_id,
                    alert_type="dam_threshold_reached",
                    title="Crystal Dam Ready for Formation",
                    description=f"Your crystal dam has accumulated {result.get('shards_created', 0)} new shards and is ready to form new patterns. Formation process starting automatically.",
                    priority="high",
                    metadata={
                        "shards_created": result.get('shards_created', 0),
                        "shard_ids": result.get('shard_ids', [])[:10],  # First 10 IDs only
                        "trigger_source": "shard_extraction",
                    }
                )
                logger.info(f"📢 [BRIEFING] Published dam threshold briefing for user {user_id}")
            except Exception as briefing_error:
                logger.warning(f"⚠️ [BRIEFING] Failed to publish dam briefing (non-critical): {briefing_error}")
            
            formation_job_id = await trigger_background_job(
                job_type=JobType.CRYSTAL_FORMATION,
                user_id=user_id,
                payload={"trigger_source": "shard_extraction"},
                priority=JobPriority.NORMAL
            )
            
            if formation_job_id:
                logger.info(
                    f"[HOOK:SHARD] Enqueued formation job {formation_job_id} for user {user_id}"
                )
        except Exception as e:
            logger.error(f"❌ [HOOK:SHARD] Failed to trigger formation: {e}")

