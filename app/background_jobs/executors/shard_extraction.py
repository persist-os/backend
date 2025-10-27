"""
Shard Extraction Executor - Uses Unified Intelligence System

Processes content into crystal shards using the unified system.
"""

import logging
from typing import Dict, Any

from app.background_jobs.executors import register_executor
from app.background_jobs.types.job_types import JobType

logger = logging.getLogger(__name__)


@register_executor(JobType.SHARD_EXTRACTION)
async def execute_shard_extraction(user_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    """
    Execute shard extraction using unified intelligence system.
    
    Args:
        user_id: User ID
        payload: {
            content: str,
            source_type: str,
            enable_formation_check: bool,
            enable_stardust_extraction: bool
        }
    
    Returns:
        {shards_created: int, shard_ids: list, success: bool}
    """
    from app.agents.unified_intelligence.unified_intelligence_system import process_intelligence
    
    content = payload.get("content", "")
    source_type = payload.get("source_type", "chat")
    enable_formation_check = payload.get("enable_formation_check", True)
    enable_stardust_extraction = payload.get("enable_stardust_extraction", True)
    
    logger.info(f"[EXECUTOR:SHARD] Extracting shards for user {user_id}")
    
    try:
        # Use unified system to process shards and stardust together (dual-species)
        results = await process_intelligence(
            user_id=user_id,
            content=content,
            entity_types=["shard"],  # This handles both shards and stardust
            source_type=source_type,
            enable_formation_check=enable_formation_check,
            enable_stardust_extraction=enable_stardust_extraction
        )
        
        shards = results.get("shard", [])
        shard_ids = [shard.get("_id") for shard in shards if shard.get("_id")]
        
        logger.info(f"[EXECUTOR:SHARD] Created {len(shard_ids)} dual-species entities for user {user_id}")
        
        return {
            "shards_created": len(shard_ids),
            "shard_ids": shard_ids,
            "success": True
        }
        
    except Exception as e:
        logger.error(f"[EXECUTOR:SHARD] Shard extraction failed: {e}", exc_info=True)
        return {
            "shards_created": 0,
            "shard_ids": [],
            "success": False,
            "error": str(e)
        }
