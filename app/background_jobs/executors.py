"""
Job Executors - Execute different job types.

These are ASYNC functions since most work is I/O-bound (API calls).
No thread pool needed - async/await handles concurrency efficiently.

Simple, focused, production-ready.
"""

import logging
from typing import Dict, Any, List, Tuple

# Import ChatGPT executor from its module
from app.background_jobs.chatgpt_import_executor import execute_chatgpt_import

logger = logging.getLogger(__name__)


# === SHARD EXTRACTION EXECUTOR ===

async def execute_shard_extraction(user_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    """
    Execute shard extraction from batch content.
    
    ASYNC function - calls async shard processing.
    
    Args:
        user_id: User ID
        payload: {
            batch_content: List[Dict], 
            batch_size: int,
            enable_formation_check: bool,
            validate_convex_ids: bool
        }
    
    Returns:
        {shards_created: int, shard_ids: list, should_trigger_formation: bool}
    """
    from app.agents.persona_crystallization.crystal_dam.batch_processor import (
        process_batch_to_shards_unified
    )
    
    batch_content = payload.get("batch_content", [])
    enable_formation_check = payload.get("enable_formation_check", False)
    validate_convex_ids = payload.get("validate_convex_ids", True)
    
    logger.info(f"[EXECUTOR:SHARD] Extracting shards for user {user_id}, batch_size={len(batch_content)}, enable_formation_check={enable_formation_check}")
    
    # Process batch through unified processor (async)
    # Returns List[Tuple[str, shard]] - we just need the IDs
    # Note: We pass enable_formation_check=False here to avoid double-triggering
    # (batch processor has its own trigger logic). We handle triggering in the post-hook.
    results: List[Tuple[str, Any]] = await process_batch_to_shards_unified(
        user_id=user_id,
        batch_content=batch_content,
        return_format="tuples",
        enable_formation_check=False,  # Avoid double-trigger; we handle in post-hook
        validate_convex_ids=validate_convex_ids
    )
    
    shard_ids = [convex_id for convex_id, _ in results if convex_id]
    
    # Determine if formation should trigger based on the flag from the payload
    # This allows the dam to control when formation happens (disabled for bulk imports)
    should_trigger = enable_formation_check and len(shard_ids) > 0
    
    logger.info(
        f"[EXECUTOR:SHARD] Created {len(shard_ids)} shards for user {user_id}, "
        f"trigger_formation={should_trigger}"
    )
    
    return {
        "shards_created": len(shard_ids),
        "shard_ids": shard_ids,
        "should_trigger_formation": should_trigger,
    }


# === CRYSTAL FORMATION EXECUTOR ===

async def execute_crystal_formation(user_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    """
    Execute crystal formation from shards.
    
    ASYNC function - calls async formation pipeline.
    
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


# === INTELLIGENCE ANALYSIS EXECUTOR ===

async def execute_intelligence_analysis(user_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    """
    Execute intelligence analysis on crystals.
    
    ASYNC function - calls async intelligence analysis.
    Analyzes crystal network for relationships, contradictions, and health.
    
    Args:
        user_id: User ID
        payload: {
            analysis_depth: "fast" | "standard" | "deep",
            decision_id: str (optional - for MAB reward),
            trigger_source: str
        }
    
    Returns:
        {
            crystals_analyzed: int,
            relationships_found: int,
            contradictions_found: int,
            health_scores_updated: int,
            decision_id: str (passthrough for MAB),
            details: dict
        }
    """
    from app.agents.persona_crystallization.crystal_intelligence.analyzer import crystal_analyzer
    from app.background_jobs.semantic_drift_calculator import create_analysis_snapshot
    from app.convex_toolkit.api.crystal_convex import get_crystals
    from app.convex_toolkit.api.intelligence_convex import update_intelligence_config
    import time
    
    analysis_depth = payload.get("analysis_depth", "standard")
    decision_id = payload.get("decision_id")
    trigger_source = payload.get("trigger_source", "bandit")
    
    logger.info(
        f"[EXECUTOR:INTELLIGENCE] Running {analysis_depth} analysis "
        f"for user {user_id}, decision_id={decision_id}"
    )
    
    try:
        # Use the crystal analyzer for real analysis
        # Maps analysis_depth to job_type for analyzer
        job_type_map = {
            "fast": "quick_update",
            "standard": "standard_analysis",
            "deep": "deep_analysis"
        }
        job_type = job_type_map.get(analysis_depth, "standard_analysis")
        
        result = await crystal_analyzer.analyze_user_crystals(
            user_id=user_id,
            job_type=job_type,
            analysis_depth=analysis_depth
        )
        
        if not result.success:
            logger.error(f"[EXECUTOR:INTELLIGENCE] Analysis failed: {result.error}")
            return {
                "crystals_analyzed": 0,
                "relationships_found": 0,
                "contradictions_found": 0,
                "health_scores_updated": 0,
                "decision_id": decision_id,
                "trigger_source": trigger_source,
                "error": result.error
            }
        
        # Get crystals for snapshot
        crystals_response = await get_crystals(user_id, limit=1000)
        crystals = crystals_response.get("data", []) if crystals_response.get("success") else []
        
        # Create snapshot for future drift calculation
        if crystals:
            snapshot = await create_analysis_snapshot(user_id, crystals)
            
            # Update intelligence config with new snapshot
            await update_intelligence_config(
                user_id=user_id,
                updates={
                    "last_analysis": int(time.time() * 1000),
                    "last_analysis_snapshot": snapshot
                }
            )
        
        logger.info(
            f"[EXECUTOR:INTELLIGENCE] Completed analysis for user {user_id}: "
            f"{result.crystals_analyzed} crystals, {result.relationships_found} relationships, "
            f"{result.contradictions_found} contradictions"
        )
        
        return {
            "crystals_analyzed": result.crystals_analyzed,
            "relationships_found": result.relationships_found,
            "contradictions_found": result.contradictions_found,
            "health_scores_updated": result.health_scores_updated,
            "decision_id": decision_id,
            "trigger_source": trigger_source,
            "details": {
                "analysis_depth": analysis_depth,
                "snapshot_created": len(crystals) > 0,
                "job_type": job_type
            }
        }
        
    except Exception as e:
        logger.error(f"[EXECUTOR:INTELLIGENCE] Analysis failed: {e}", exc_info=True)
        return {
            "crystals_analyzed": 0,
            "relationships_found": 0,
            "contradictions_found": 0,
            "health_scores_updated": 0,
            "decision_id": decision_id,
            "trigger_source": trigger_source,
            "error": str(e)
        }


# === POST-EXECUTION HOOKS ===
# These are ASYNC functions that run after job completion

async def shard_extraction_hook(user_id: str, result: Dict[str, Any]):
    """
    After shard extraction: Trigger formation if threshold met.
    
    Uses job_triggers module to ensure proper job creation ordering
    (Convex record created before Redis enqueue to avoid race conditions).
    """
    if result.get("should_trigger_formation", False):
        from app.background_jobs.job_triggers import trigger_crystal_formation
        
        # Trigger formation using centralized function
        # This ensures proper ordering: Convex record THEN Redis enqueue
        job_id = await trigger_crystal_formation(
            user_id=user_id,
            trigger_source="shard_extraction"
        )
        
        if job_id:
            logger.info(
                f"[HOOK:SHARD] Enqueued formation job {job_id} for user {user_id}"
            )


async def crystal_formation_hook(user_id: str, result: Dict[str, Any]):
    """
    After crystal formation: Trigger MAB decision for intelligence analysis.
    
    ASYNC function - runs after executor completes.
    Calls MAB to decide if intelligence analysis should run.
    """
    logger.info(
        f"[HOOK:CRYSTAL] Formation complete for user {user_id}, "
        f"created {result.get('crystals_created', 0)} crystals"
    )
    
    try:
        from app.background_jobs.intelligence_bandit_controller import decide_intelligence_trigger
        
        # Let MAB decide if we should trigger intelligence analysis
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


async def intelligence_analysis_hook(user_id: str, result: Dict[str, Any]):
    """
    After intelligence analysis: Update MAB arm with reward.
    
    ASYNC function - runs after executor completes.
    Updates the MAB arm that triggered this analysis with the value score.
    """
    logger.info(
        f"[HOOK:INTELLIGENCE] Analysis complete for user {user_id}"
    )
    
    # Update MAB arm with reward
    decision_id = result.get("decision_id")
    
    if decision_id:
        try:
            from app.background_jobs.intelligence_bandit_controller import update_arm_reward
            
            await update_arm_reward(
                user_id=user_id,
                decision_id=decision_id,
                analysis_result=result
            )
            
            logger.info(
                f"[HOOK:INTELLIGENCE] Updated MAB reward for user {user_id}, "
                f"decision={decision_id}"
            )
            
        except Exception as e:
            logger.error(f"[HOOK:INTELLIGENCE] MAB reward update failed: {e}", exc_info=True)
    else:
        logger.debug(f"[HOOK:INTELLIGENCE] No decision_id, skipping MAB update")


# === EVOLUTION MAB REWARD EXECUTOR ===

async def execute_evolution_mab_reward(user_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    """
    Execute MAB reward tracking for crystal evolution.
    
    Called 5 minutes after evolution to compute and record reward based on
    crystal health and usage metrics.
    
    Args:
        user_id: User ID
        payload: {
            decision_id: str,
            crystal_id: str
        }
    
    Returns:
        {success: bool, reward_recorded: bool, reward_value: float}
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
        # Call the reward recording function (it handles wait + computation)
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


# === FORMATION MAB REWARD EXECUTOR ===

async def execute_formation_mab_reward(user_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    """
    Execute MAB reward tracking for crystal formation.
    
    Called 5 minutes after formation to compute and record reward based on
    formation success rate and crystal quality metrics.
    
    Args:
        user_id: User ID
        payload: {
            decision_id: str,
            formation_run_id: str
        }
    
    Returns:
        {success: bool, reward_recorded: bool, reward_value: float}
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
        # Call the reward recording function (it handles wait + computation)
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

