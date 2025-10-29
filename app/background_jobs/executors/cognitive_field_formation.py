"""
Cognitive Field Formation Executor - Uses Unified Intelligence System

Forms cognitive fields from content using the unified system.
Replaces crystal formation with dynamic cognitive field processing.
"""

import logging
from typing import Dict, Any

from app.background_jobs.executors import register_executor, register_hook
from app.background_jobs.types.job_types import JobType
from app.config import CONVEX_HTTP_URL

logger = logging.getLogger(__name__)


def _convex_configured() -> bool:
    """Ensure Convex connectivity is configured before running expensive work."""
    if CONVEX_HTTP_URL:
        return True

    logger.error(
        "[EXECUTOR:COGNITIVE_FIELD] CONVEX_HTTP_URL is not configured; skipping formation job"
    )
    return False


@register_executor(JobType.COGNITIVE_FIELD_FORMATION)
async def execute_cognitive_field_formation(user_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    """
    Execute cognitive field formation using unified intelligence system.
    
    Args:
        user_id: User ID
        payload: {
            content: str,
            source_type: str,
            force_formation: bool,
            max_fields: int
        }
    
    Returns:
        {fields_created: int, field_ids: list, success: bool}
    """
    from app.agents.unified_intelligence.unified_intelligence_system import process_intelligence
    
    content = payload.get("content", "")
    source_type = payload.get("source_type", "chat")
    force_formation = payload.get("force_formation", False)
    max_fields = payload.get("max_fields", 10)
    
    logger.info(f"[EXECUTOR:COGNITIVE_FIELD] Forming cognitive fields for user {user_id}")

    if not _convex_configured():
        return {
            "fields_created": 0,
            "field_ids": [],
            "success": False,
            "error": "convex_not_configured"
        }
    
    try:
        # Use unified system to process cognitive fields only
        results = await process_intelligence(
            user_id=user_id,
            content=content,
            entity_types=["cognitive_field"],
            source_type=source_type,
            force_formation=force_formation,
            max_fields=max_fields
        )
        
        fields = results.get("cognitive_field", [])
        field_ids = [field.get("_id") for field in fields if field.get("_id")]
        
        logger.info(f"[EXECUTOR:COGNITIVE_FIELD] Created {len(field_ids)} cognitive fields for user {user_id}")
        
        return {
            "fields_created": len(field_ids),
            "field_ids": field_ids,
            "success": True
        }
        
    except Exception as e:
        logger.error(f"[EXECUTOR:COGNITIVE_FIELD] Cognitive field formation failed: {e}", exc_info=True)
        return {
            "fields_created": 0,
            "field_ids": [],
            "success": False,
            "error": str(e)
        }


@register_hook(JobType.COGNITIVE_FIELD_FORMATION)
async def cognitive_field_formation_hook(user_id: str, result: Dict[str, Any]):
    """
    After cognitive field formation: Trigger stardust promotion.
    Intelligence analysis is now handled by the unified intelligence system.
    """
    logger.info(
        f"[HOOK:COGNITIVE_FIELD] Formation complete for user {user_id}, "
        f"created {result.get('fields_created', 0)} cognitive fields"
    )
    
    # Trigger stardust promotion
    try:
        from app.background_jobs.job_trigger import trigger_background_job
        from app.background_jobs.types.job_types import JobType, JobPriority
        
        stardust_job_id = await trigger_background_job(
            job_type=JobType.STARDUST_PROMOTION,
            user_id=user_id,
            payload={"trigger_source": "cognitive_field_formation"},
            priority=JobPriority.NORMAL
        )
        
        if stardust_job_id:
            logger.info(f"[HOOK:COGNITIVE_FIELD] Enqueued stardust promotion job {stardust_job_id}")
            
    except Exception as e:
        logger.error(f"[HOOK:COGNITIVE_FIELD] Failed to trigger stardust promotion: {e}", exc_info=True)
