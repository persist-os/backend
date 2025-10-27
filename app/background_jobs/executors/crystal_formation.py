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
        trigger_formation_directly
    )
    from app.agents.persona_crystallization.shard_formation import shard_utils
    from app.agents.persona_crystallization.crystal_formation.formation_helpers import validate_shard_requirements
    from app.background_jobs.crystal_thresholds_mab import get_formation_threshold
    
    trigger_source = payload.get("trigger_source", "manual")
    
    logger.info(f"[EXECUTOR:CRYSTAL] Forming crystals for user {user_id}")
    
    try:
        # Get unprocessed shards
        unprocessed_shards = await shard_utils.get_unprocessed_shards(user_id, limit=1000)
        
        # Use MAB to get optimal threshold for this user
        min_shards_required, formation_decision_id = await get_formation_threshold(user_id)
        
        # Validate shard requirements and get embeddings
        valid, error_message, embeddings_response = await validate_shard_requirements(
            user_id=user_id, 
            working_shards=unprocessed_shards, 
            min_shards=min_shards_required
        )

        if valid and embeddings_response:
            # Convert embeddings response to dict for easy lookup
            embeddings_dict = {}
            if embeddings_response.success and embeddings_response.data:
                embeddings_dict = {
                    item["contentId"]: item["embedding"]
                    for item in embeddings_response.data
                    if "contentId" in item and "embedding" in item
                }
            
            # Trigger formation directly
            result = await trigger_formation_directly(user_id, formation_decision_id, embeddings_dict, unprocessed_shards)
            
            crystals_created = len(result.get("crystals", []))
            crystal_ids = [c.get("id") or c.get("_id") for c in result.get("crystals", [])]
            stats = result.get("stats", {})
            
            logger.info(f"[EXECUTOR:CRYSTAL] Created {crystals_created} crystals for user {user_id}")
            
            return {
                "crystals_created": crystals_created,
                "crystal_ids": crystal_ids,
                "stats": stats,
                "trigger_source": trigger_source,
            }
        else:
            logger.warning(f"[EXECUTOR:CRYSTAL] Formation failed for user {user_id}: {error_message}")
            return {
                "crystals_created": 0,
                "crystal_ids": [],
                "stats": {"error": error_message},
                "trigger_source": trigger_source,
            }
            
    except Exception as e:
        logger.error(f"[EXECUTOR:CRYSTAL] Formation error for user {user_id}: {str(e)}", exc_info=True)
        return {
            "crystals_created": 0,
            "crystal_ids": [],
            "stats": {"error": str(e)},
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

