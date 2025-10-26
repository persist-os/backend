"""
Shard Retry Executor

Processes failed shard creation attempts and retries them.
This ensures no data is ever lost from the crystal dam.
"""

import logging
from typing import Dict, Any

from app.background_jobs.executors import register_executor
from app.background_jobs.types.job_types import JobType
from app.agents.persona_crystallization.shard_formation.shard_storage import retry_failed_shards

logger = logging.getLogger(__name__)


@register_executor(JobType.SHARD_RETRY)
async def execute_shard_retry(user_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    """
    Execute retry of failed shard creation attempts.
    
    Args:
        user_id: User ID
        payload: {} (no specific payload needed)
    
    Returns:
        {retried: int, failed: int, total_keys: int}
    """
    logger.info(f"[EXECUTOR:SHARD_RETRY] Retrying failed shards for user {user_id}")
    
    result = await retry_failed_shards(user_id)
    
    if result.get("success"):
        logger.info(
            f"[EXECUTOR:SHARD_RETRY] ✅ Completed for user {user_id}: "
            f"retried={result.get('retried', 0)}, failed={result.get('failed', 0)}"
        )
    else:
        logger.error(f"[EXECUTOR:SHARD_RETRY] ❌ Failed for user {user_id}: {result.get('error')}")
    
    return result
