"""
Crystal Formation Executor - Uses Unified Intelligence System

Forms crystals from content using the unified system.
"""

import logging
from typing import Dict, Any

from app.background_jobs.executors import register_executor, register_hook
from app.background_jobs.types.job_types import JobType

logger = logging.getLogger(__name__)


@register_executor(JobType.CRYSTAL_FORMATION)
async def execute_crystal_formation(user_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    """
    Execute crystal formation using unified intelligence system.
    
    Args:
        user_id: User ID
        payload: {
            content: str,
            source_type: str,
            force_formation: bool,
            max_crystals: int
        }
    
    Returns:
        {crystals_created: int, crystal_ids: list, success: bool}
    """
    from app.agents.unified_intelligence.unified_intelligence_system import process_intelligence
    
    content = payload.get("content", "")
    source_type = payload.get("source_type", "chat")
    force_formation = payload.get("force_formation", False)
    max_crystals = payload.get("max_crystals", 10)
    
    logger.info(f"[EXECUTOR:CRYSTAL] Forming crystals for user {user_id}")
    
    try:
        # Use unified system to process crystals only
        results = await process_intelligence(
            user_id=user_id,
            content=content,
            entity_types=["crystal"],
            source_type=source_type,
            force_formation=force_formation,
            max_crystals=max_crystals
        )
        
        crystals = results.get("crystal", [])
        crystal_ids = [crystal.get("_id") for crystal in crystals if crystal.get("_id")]
        
        logger.info(f"[EXECUTOR:CRYSTAL] Created {len(crystal_ids)} crystals for user {user_id}")
        
        return {
            "crystals_created": len(crystal_ids),
            "crystal_ids": crystal_ids,
            "success": True
        }
        
    except Exception as e:
        logger.error(f"[EXECUTOR:CRYSTAL] Crystal formation failed: {e}", exc_info=True)
        return {
            "crystals_created": 0,
            "crystal_ids": [],
            "success": False,
            "error": str(e)
        }


@register_hook(JobType.CRYSTAL_FORMATION)
async def crystal_formation_hook(user_id: str, result: Dict[str, Any]):
    """
    After crystal formation: Trigger stardust promotion.
    Intelligence analysis is now handled by the unified intelligence system.
    """
    logger.info(
        f"[HOOK:CRYSTAL] Formation complete for user {user_id}, "
        f"created {result.get('crystals_created', 0)} crystals"
    )
    
    # Trigger stardust promotion
    try:
        from app.background_jobs.job_trigger import trigger_background_job
        from app.background_jobs.types.job_types import JobType, JobPriority
        
        stardust_job_id = await trigger_background_job(
            job_type=JobType.STARDUST_PROMOTION,
            user_id=user_id,
            payload={"trigger_source": "crystal_formation"},
            priority=JobPriority.NORMAL
        )
        
        if stardust_job_id:
            logger.info(f"[HOOK:CRYSTAL] Enqueued stardust promotion job {stardust_job_id}")
            
    except Exception as e:
        logger.error(f"[HOOK:CRYSTAL] Failed to trigger stardust promotion: {e}", exc_info=True)