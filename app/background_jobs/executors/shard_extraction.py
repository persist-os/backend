"""
Shard Extraction Executor - Uses Unified Intelligence System

Processes content into crystal shards using the unified system.
"""

import logging
from typing import Dict, Any

from app.background_jobs.executors import register_executor
from app.background_jobs.types.job_types import JobType
from app.utility.log_sanitizer import sanitize_user_id_for_log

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
    
    # Handle both single content and batch content formats
    batch_content = payload.get("batch_content", [])
    content = payload.get("content", "")
    source_type = payload.get("source_type", "chat")
    enable_formation_check = payload.get("enable_formation_check", True)
    enable_stardust_extraction = payload.get("enable_stardust_extraction", True)
    
    # If we have batch content, combine it into a single content string
    if batch_content:
        # Combine all content from the batch
        content_parts = []
        for item in batch_content:
            if isinstance(item, dict) and "content" in item:
                content_parts.append(item["content"])
            elif isinstance(item, str):
                content_parts.append(item)
        
        content = "\n\n".join(content_parts)
        source_type = "note"  # Batch content is typically from notes
        logger.info(f"[EXECUTOR:SHARD] 🔍 Batch content: {len(batch_content)} items")
    
    user_hash = sanitize_user_id_for_log(user_id)
    logger.info(f"[EXECUTOR:SHARD] Extracting shards for user {user_hash}")
    logger.info(f"[EXECUTOR:SHARD] 🔍 Content received: {content[:200]}...")
    logger.info(f"[EXECUTOR:SHARD] 🔍 Content length: {len(content)} characters")
    logger.info(f"[EXECUTOR:SHARD] 🔍 Source type: {source_type}")
    
    try:
        # ALWAYS use dual-species processing - never just shards
        # Force enable stardust extraction for all shard processing
        results = await process_intelligence(
            user_id=user_id,
            content=content,
            entity_types=["shard"],  # This handles both shards and stardust
            source_type=source_type,
            enable_formation_check=enable_formation_check,
            enable_stardust_extraction=True  # ALWAYS enable stardust extraction
        )
        
        shards = results.get("shard", [])
        # Results contain string IDs directly (from FactoryResult.created_ids), not dictionaries
        if not shards:
            shard_ids = []
        elif isinstance(shards[0], str):
            # New format: list of string IDs
            shard_ids = [shard_id for shard_id in shards if shard_id and isinstance(shard_id, str)]
        elif isinstance(shards[0], dict):
            # Legacy format: list of dictionaries with _id fields (backward compatibility)
            shard_ids = [shard.get("_id") for shard in shards if isinstance(shard, dict) and shard.get("_id")]
        else:
            shard_ids = []
        
        logger.info(f"[EXECUTOR:SHARD] Created {len(shard_ids)} dual-species entities for user {user_hash}")
        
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
