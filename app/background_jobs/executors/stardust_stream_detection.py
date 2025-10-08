"""
Stardust Stream Detection Executor

🌟 Real-time stardust detection from newly created shards.
Fast, code-based pattern matching (< 5ms per shard).
Zero LLM calls.
"""

import logging
from typing import Dict, Any

from app.background_jobs.executors import register_executor
from app.background_jobs.types.job_types import JobType

logger = logging.getLogger(__name__)


@register_executor(JobType.STARDUST_STREAM_DETECTION)
async def execute_stardust_stream_detection(user_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    """
    Execute stream-based stardust detection on newly created shards.
    
    Fast, code-based pattern matching (< 5ms per shard).
    Creates embryonic stardust with low confidence (0.1-0.3).
    Zero LLM calls.
    
    Args:
        user_id: User ID
        payload: {
            shard_ids: List[str],  # Newly created shards to analyze
            trigger_source: str
        }
    
    Returns:
        {
            stardust_detected: int,
            stardust_ids: List[str],
            shard_count: int
        }
    """
    from app.agents.stardust_system.stardust_stream_detector import stardust_stream_detector
    from app.convex_toolkit.api.crystal_convex import get_shards_by_ids
    from app.convex_toolkit.api.stardust_convex import create_stardust
    from app.models.crystal_models import CrystalShard
    
    shard_ids = payload.get("shard_ids", [])
    trigger_source = payload.get("trigger_source", "shard_creation")
    
    if not shard_ids:
        logger.info(f"[EXECUTOR:STARDUST_STREAM] No shards to analyze for user {user_id}")
        return {
            "stardust_detected": 0,
            "stardust_ids": [],
            "shard_count": 0
        }
    
    logger.info(
        f"🌟 [EXECUTOR:STARDUST_STREAM] Analyzing {len(shard_ids)} shards "
        f"for user {user_id} (trigger: {trigger_source})"
    )
    
    try:
        # Fetch shards from Convex
        shards_response = await get_shards_by_ids(user_id, shard_ids)
        if not shards_response.get("success"):
            logger.warning(
                f"⚠️ [EXECUTOR:STARDUST_STREAM] Failed to fetch shards: "
                f"{shards_response.get('error')}"
            )
            return {
                "stardust_detected": 0,
                "stardust_ids": [],
                "shard_count": len(shard_ids),
                "error": "Failed to fetch shards"
            }
        
        # Parse shards into models
        shards_data = shards_response.get("data", [])
        if not shards_data:
            logger.info(f"[EXECUTOR:STARDUST_STREAM] No shards found for user {user_id}")
            return {
                "stardust_detected": 0,
                "stardust_ids": [],
                "shard_count": len(shard_ids)
            }
        
        shards = [CrystalShard(**shard) for shard in shards_data]
        
        # Run stream detector (fast, code-based)
        stardust_candidates = await stardust_stream_detector.detect_from_shards(
            shards=shards,
            user_id=user_id
        )
        
        # Save detected stardust to database
        stardust_ids = []
        for stardust_data in stardust_candidates:
            try:
                result = await create_stardust(user_id, stardust_data)
                if result.get("success"):
                    stardust_id = result.get("data")
                    if stardust_id:
                        stardust_ids.append(stardust_id)
                        logger.info(
                            f"✅ [EXECUTOR:STARDUST_STREAM] Created embryonic stardust: "
                            f"'{stardust_data.get('name')}' (ID: {stardust_id})"
                        )
                else:
                    logger.warning(
                        f"⚠️ [EXECUTOR:STARDUST_STREAM] Failed to save stardust: "
                        f"{result.get('error')}"
                    )
            except Exception as save_error:
                logger.warning(
                    f"⚠️ [EXECUTOR:STARDUST_STREAM] Error saving stardust: {str(save_error)}"
                )
        
        logger.info(
            f"✅ [EXECUTOR:STARDUST_STREAM] Completed for user {user_id}: "
            f"{len(stardust_ids)} embryonic stardust created from {len(shards)} shards"
        )
        
        return {
            "stardust_detected": len(stardust_ids),
            "stardust_ids": stardust_ids,
            "shard_count": len(shards),
            "trigger_source": trigger_source
        }
        
    except Exception as e:
        logger.error(
            f"❌ [EXECUTOR:STARDUST_STREAM] Detection failed for user {user_id}: {e}",
            exc_info=True
        )
        return {
            "stardust_detected": 0,
            "stardust_ids": [],
            "shard_count": len(shard_ids),
            "error": str(e)
        }

