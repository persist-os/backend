"""
Shard Retry Scheduler - DEPRECATED

This module is deprecated as shard retry functionality has been replaced
by the unified intelligence system's natural selection and error handling.
"""

import logging
from app.utility.log_sanitizer import sanitize_user_id_for_log

logger = logging.getLogger(__name__)


async def schedule_shard_retry_for_user(user_id: str) -> bool:
    """
    DEPRECATED: Shard retry functionality replaced by unified intelligence system.
    
    Args:
        user_id: User ID to retry shards for
        
    Returns:
        False (deprecated functionality)
    """
    user_hash = sanitize_user_id_for_log(user_id)
    logger.warning(f"[SHARD_RETRY_SCHEDULER] DEPRECATED: Shard retry for user {user_hash} - use unified intelligence system")
    return False


async def schedule_shard_retry_for_all_users() -> dict:
    """
    DEPRECATED: Shard retry functionality replaced by unified intelligence system.
    
    Returns:
        Dict indicating deprecated functionality
    """
    logger.warning("[SHARD_RETRY_SCHEDULER] DEPRECATED: Shard retry functionality - use unified intelligence system")
    return {
        "success": False,
        "deprecated": True,
        "message": "Shard retry functionality replaced by unified intelligence system"
    }


async def run_periodic_shard_retry():
    """
    DEPRECATED: Shard retry functionality replaced by unified intelligence system.
    """
    logger.warning("[SHARD_RETRY_SCHEDULER] DEPRECATED: Periodic shard retry - use unified intelligence system")
    return {
        "success": False,
        "deprecated": True,
        "message": "Shard retry functionality replaced by unified intelligence system"
    }
