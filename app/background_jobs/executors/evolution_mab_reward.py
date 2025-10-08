"""
Evolution MAB Reward Executor

Records MAB rewards for crystal evolution decisions (delayed by 5 minutes).
"""

import logging
from typing import Dict, Any

from app.background_jobs.executors import register_executor
from app.background_jobs.types.job_types import JobType

logger = logging.getLogger(__name__)


@register_executor(JobType.EVOLUTION_MAB_REWARD)
async def execute_evolution_mab_reward(user_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    """
    Execute MAB reward tracking for crystal evolution.
    
    Called 5 minutes after evolution to compute and record reward based on
    crystal health and usage metrics.
    """
    from app.background_jobs.crystal_thresholds_mab import record_evolution_outcome
    
    decision_id = payload.get("decision_id")
    crystal_id = payload.get("crystal_id")
    
    if not decision_id or not crystal_id:
        logger.error(
            f"[EXECUTOR:EVOLUTION_MAB] Missing required payload fields: "
            f"decision_id={decision_id}, crystal_id={crystal_id}"
        )
        return {"success": False, "reward_recorded": False, "error": "Missing required fields"}
    
    logger.info(
        f"[EXECUTOR:EVOLUTION_MAB] Recording reward for user {user_id}, "
        f"decision={decision_id}, crystal={crystal_id}"
    )
    
    try:
        await record_evolution_outcome(user_id, decision_id, crystal_id)
        
        logger.info(
            f"[EXECUTOR:EVOLUTION_MAB] Successfully recorded reward for user {user_id}"
        )
        
        return {
            "success": True,
            "reward_recorded": True,
            "decision_id": decision_id,
            "crystal_id": crystal_id
        }
        
    except Exception as e:
        logger.error(
            f"[EXECUTOR:EVOLUTION_MAB] Failed to record reward: {e}",
            exc_info=True
        )
        return {
            "success": False,
            "reward_recorded": False,
            "error": str(e)
        }

