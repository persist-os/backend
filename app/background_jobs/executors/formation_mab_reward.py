"""
Formation MAB Reward Executor

Records MAB rewards for crystal formation decisions (delayed by 5 minutes).
"""

import logging
from typing import Dict, Any

from app.background_jobs.executors import register_executor
from app.background_jobs.types.job_types import JobType

logger = logging.getLogger(__name__)


@register_executor(JobType.FORMATION_MAB_REWARD)
async def execute_formation_mab_reward(user_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    """
    Execute MAB reward tracking for crystal formation.
    
    Called 5 minutes after formation to compute and record reward based on
    formation success rate and crystal quality metrics.
    """
    from app.background_jobs.crystal_thresholds_mab import record_formation_outcome
    
    decision_id = payload.get("decision_id")
    formation_run_id = payload.get("formation_run_id")
    
    if not decision_id or not formation_run_id:
        logger.error(
            f"[EXECUTOR:FORMATION_MAB] Missing required payload fields: "
            f"decision_id={decision_id}, formation_run_id={formation_run_id}"
        )
        return {"success": False, "reward_recorded": False, "error": "Missing required fields"}
    
    logger.info(
        f"[EXECUTOR:FORMATION_MAB] Recording reward for user {user_id}, "
        f"decision={decision_id}, formation={formation_run_id}"
    )
    
    try:
        await record_formation_outcome(user_id, decision_id, formation_run_id)
        
        logger.info(
            f"[EXECUTOR:FORMATION_MAB] Successfully recorded reward for user {user_id}"
        )
        
        return {
            "success": True,
            "reward_recorded": True,
            "decision_id": decision_id,
            "formation_run_id": formation_run_id
        }
        
    except Exception as e:
        logger.error(
            f"[EXECUTOR:FORMATION_MAB] Failed to record reward: {e}",
            exc_info=True
        )
        return {
            "success": False,
            "reward_recorded": False,
            "error": str(e)
        }

