"""
Stardust Promotion Executor - Star Organism Birth

Checks for stardust ready for promotion and creates projects (star organisms).
Integrated with MAB threshold learning for personalized promotion timing.
"""

import logging
from typing import Dict, Any

from app.background_jobs.executors import register_executor
from app.background_jobs.types.job_types import JobType

logger = logging.getLogger(__name__)


@register_executor(JobType.STARDUST_PROMOTION)
async def execute_stardust_promotion(user_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    """
    Execute stardust promotion check for a user.
    
    Checks all stardust for the user against MAB-learned threshold
    and promotes qualified stardust to projects.
    
    Args:
        user_id: User ID
        payload: {} (no payload needed)
    
    Returns:
        {
            success: bool,
            promotions_attempted: int,
            promotions_successful: int,
            promoted_projects: List[Dict],
            threshold_used: float
        }
    """
    from app.agents.persona_crystallization.stardust.stardust_lifecycle_manager import stardust_lifecycle_manager
    
    logger.info(f"[EXECUTOR:STARDUST_PROMOTION] Checking promotions for user {user_id}")
    
    result = await stardust_lifecycle_manager.check_stardust_promotion(user_id)
    
    if result.get("success"):
        promotions_successful = result.get("promotions_successful", 0)
        promotions_attempted = result.get("promotions_attempted", 0)
        
        if promotions_successful > 0:
            logger.info(
                f"[EXECUTOR:STARDUST_PROMOTION] Promoted {promotions_successful}/{promotions_attempted} "
                f"stardust for user {user_id}"
            )
        else:
            logger.debug(
                f"[EXECUTOR:STARDUST_PROMOTION] No stardust promoted for user {user_id} "
                f"(attempted: {promotions_attempted})"
            )
    else:
        logger.error(
            f"[EXECUTOR:STARDUST_PROMOTION] Failed for user {user_id}: {result.get('error')}"
        )
    
    return result



