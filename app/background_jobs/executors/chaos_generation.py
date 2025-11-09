"""
Chaos Generation Executor & Hook

Generates serendipitous insights using humanistic chaos arms.
Triggered 5 minutes after crystal dam overflow.
"""

import logging
from typing import Dict, Any

from app.background_jobs.executors import register_executor, register_hook
from app.background_jobs.types.job_types import JobType
from app.utility.log_sanitizer import sanitize_user_id_for_log

logger = logging.getLogger(__name__)


@register_executor(JobType.CHAOS_GENERATION)
async def execute_chaos_generation(user_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    """
    Execute chaos generation using humanistic chaos arms.
    
    Args:
        user_id: User ID
        payload: {
            user_message: str,  # Original user message that triggered dam overflow
            trigger_context: Dict[str, Any],  # Context from dam overflow
            arm_count: int = 3  # Number of chaos arms to use
        }
    
    Returns:
        {insights_generated: int, arm_names: list}
    """
    from app.agents.chaos_engine.generation_service import chaos_generation_service
    
    user_message = payload.get("user_message", "crystal dam overflow")
    trigger_context = payload.get("trigger_context", {})
    arm_count = payload.get("arm_count", 3)
    user_hash = sanitize_user_id_for_log(user_id)
    
    logger.info(f"[EXECUTOR:CHAOS] Generating chaos for user {user_hash}, arms={arm_count}")
    
    try:
        # Generate chaos insights
        success = await chaos_generation_service.generate_chaos_simple(
            user_id=user_id,
            user_message=user_message,
            trigger_context=trigger_context
        )
        
        if success:
            logger.info(f"[EXECUTOR:CHAOS] ✅ Successfully generated chaos for user {user_hash}")
            return {
                "success": True,
                "insights_generated": arm_count,
                "user_id": user_id,
                "trigger_context": trigger_context
            }
        else:
            logger.warning(f"[EXECUTOR:CHAOS] ⚠️ Chaos generation failed for user {user_hash}")
            return {
                "success": False,
                "insights_generated": 0,
                "user_id": user_id,
                "error": "Generation service returned False"
            }
            
    except Exception as e:
        logger.error(f"[EXECUTOR:CHAOS] ❌ Chaos generation error for user {user_hash}: {e}", exc_info=True)
        return {
            "success": False,
            "insights_generated": 0,
            "user_id": user_id,
            "error": str(e)
        }


@register_hook(JobType.CHAOS_GENERATION)
async def chaos_generation_hook(user_id: str, result: Dict[str, Any]):
    """
    Post-execution hook for chaos generation.
    
    Logs the result and can trigger additional actions if needed.
    """
    success = result.get("success", False)
    insights_generated = result.get("insights_generated", 0)
    user_hash = sanitize_user_id_for_log(user_id)
    
    if success:
        logger.info(f"[HOOK:CHAOS] ✅ Chaos generation completed for user {user_hash}: {insights_generated} insights")
    else:
        error = result.get("error", "Unknown error")
        logger.warning(f"[HOOK:CHAOS] ⚠️ Chaos generation failed for user {user_hash}: {error}")
