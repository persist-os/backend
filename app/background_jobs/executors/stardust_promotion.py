"""
Stardust Promotion Executor - Promotes Ready Stardust to Projects

Checks for stardust ready for promotion and moves them to ghost state for user review.
Uses MAB-learned thresholds and the stardust lifecycle manager.
"""

import logging
from typing import Dict, Any

from app.background_jobs.executors import register_executor
from app.background_jobs.types.job_types import JobType

logger = logging.getLogger(__name__)


@register_executor(JobType.STARDUST_PROMOTION)
async def execute_stardust_promotion(user_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    """
    Execute stardust promotion check using lifecycle manager.
    
    This checks for stardust ready for promotion and moves them to ghost state
    for user review. Uses MAB-learned thresholds for personalized promotion timing.
    
    Args:
        user_id: User ID
        payload: {
            trigger_source: str,  # What triggered this promotion check
            force_check: bool     # Force check even if recently checked
        }
    
    Returns:
        {ghost_transitions: int, ghost_stardust: list, success: bool}
    """
    trigger_source = payload.get("trigger_source", "scheduled")
    force_check = payload.get("force_check", False)
    
    logger.info(f"[EXECUTOR:STARDUST_PROMOTION] Checking stardust promotion for user {user_id} (trigger: {trigger_source})")
    
    try:
        # Import lifecycle manager
        from app.agents.persona_crystallization.stardust.stardust_lifecycle_manager import stardust_lifecycle_manager
        
        # Check for stardust ready for promotion
        result = await stardust_lifecycle_manager.check_stardust_promotion(user_id)
        
        if result.get("success"):
            ghost_transitions = result.get("ghost_transitions", 0)
            ghost_stardust = result.get("ghost_stardust", [])
            threshold_used = result.get("threshold_used", 0.0)
            
            logger.info(f"[EXECUTOR:STARDUST_PROMOTION] Promotion check complete: {ghost_transitions} stardust moved to ghost state (threshold: {threshold_used:.2f})")
            
            return {
                "success": True,
                "ghost_transitions": ghost_transitions,
                "ghost_stardust": ghost_stardust,
                "threshold_used": threshold_used,
                "trigger_source": trigger_source
            }
        else:
            logger.error(f"[EXECUTOR:STARDUST_PROMOTION] Promotion check failed: {result.get('error')}")
            return {
                "success": False,
                "ghost_transitions": 0,
                "ghost_stardust": [],
                "error": result.get("error")
            }
        
    except Exception as e:
        logger.error(f"[EXECUTOR:STARDUST_PROMOTION] Stardust promotion check failed: {e}", exc_info=True)
        return {
            "success": False,
            "ghost_transitions": 0,
            "ghost_stardust": [],
            "error": str(e)
        }



