"""
Crystal Formation Executor & Hook

Orchestrates crystal formation from shards and triggers intelligence analysis.
"""

import logging
from typing import Dict, Any

from app.background_jobs.executors import register_executor, register_hook
from app.background_jobs.types.job_types import JobType

logger = logging.getLogger(__name__)


@register_executor(JobType.CRYSTAL_FORMATION)
async def execute_crystal_formation(user_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    """
    Execute crystal formation from shards.
    
    Args:
        user_id: User ID
        payload: {trigger_source: str}
    
    Returns:
        {crystals_created: int, crystal_ids: list, stats: dict}
    """
    from app.agents.persona_crystallization.crystal_formation.formation_orchestrator import (
        trigger_formation_for_user
    )
    
    trigger_source = payload.get("trigger_source", "dam")
    
    logger.info(f"[EXECUTOR:CRYSTAL] Forming crystals for user {user_id}")
    
    # Run formation orchestrator (async, handles everything)
    result = await trigger_formation_for_user(user_id)
    
    crystals_created = len(result.get("crystals", []))
    crystal_ids = [c.get("id") or c.get("_id") for c in result.get("crystals", [])]
    stats = result.get("stats", {})
    
    logger.info(
        f"[EXECUTOR:CRYSTAL] Created {crystals_created} crystals for user {user_id}"
    )
    
    return {
        "crystals_created": crystals_created,
        "crystal_ids": crystal_ids,
        "stats": stats,
        "trigger_source": trigger_source,
    }


@register_hook(JobType.CRYSTAL_FORMATION)
async def crystal_formation_hook(user_id: str, result: Dict[str, Any]):
    """
    After crystal formation: Trigger MAB decision for intelligence analysis AND stardust promotion check.
    """
    logger.info(
        f"[HOOK:CRYSTAL] Formation complete for user {user_id}, "
        f"created {result.get('crystals_created', 0)} crystals"
    )
    
    # Trigger MAB intelligence decision
    try:
        from app.background_jobs.intelligence_bandit_controller import decide_intelligence_trigger
        
        decision = await decide_intelligence_trigger(
            user_id=user_id,
            event_type="crystal_formation"
        )
        
        logger.info(
            f"[HOOK:CRYSTAL] MAB decision for user {user_id}: "
            f"triggered={decision.should_trigger}, arm={decision.selected_arm}"
        )
        
    except Exception as e:
        logger.error(f"[HOOK:CRYSTAL] MAB decision failed: {e}", exc_info=True)
    
    # Trigger stardust promotion check
    try:
        from app.background_jobs.job_trigger import trigger_background_job
        from app.background_jobs.types.job_types import JobPriority
        
        stardust_job_id = await trigger_background_job(
            job_type=JobType.STARDUST_PROMOTION,
            user_id=user_id,
            payload={},
            priority=JobPriority.NORMAL
        )
        
        if stardust_job_id:
            logger.info(
                f"[HOOK:CRYSTAL] Enqueued stardust promotion job {stardust_job_id} for user {user_id}"
            )
    except Exception as e:
        logger.error(f"[HOOK:CRYSTAL] Failed to trigger stardust promotion: {e}", exc_info=True)

