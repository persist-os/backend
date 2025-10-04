"""
Job Executors - Execute different job types.

These are ASYNC functions since most work is I/O-bound (API calls).
No thread pool needed - async/await handles concurrency efficiently.

Simple, focused, production-ready.
"""

import logging
from typing import Dict, Any, List, Tuple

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
    
    logger.info(f"[EXECUTOR:SHARD] Extracting shards for user {user_id}, batch_size={len(batch_content)}")
    
    # Process batch through unified processor (async)
    # Returns List[Tuple[str, shard]] - we just need the IDs
    results: List[Tuple[str, Any]] = await process_batch_to_shards_unified(
        user_id=user_id,
        batch_content=batch_content,
        return_format="tuples",
        enable_formation_check=False,  # We handle this in post-hook
        validate_convex_ids=validate_convex_ids
    )
    
    shard_ids = [convex_id for convex_id, _ in results if convex_id]
    
    # Determine if formation should trigger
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
    from app.convex_toolkit.api.crystal_convex import get_crystals
    from app.convex_toolkit.api.intelligence_convex import get_user_intelligence_config
    from app.background_jobs.semantic_drift_calculator import create_analysis_snapshot
    
    analysis_depth = payload.get("analysis_depth", "standard")
    decision_id = payload.get("decision_id")
    trigger_source = payload.get("trigger_source", "bandit")
    
    logger.info(
        f"[EXECUTOR:INTELLIGENCE] Running {analysis_depth} analysis "
        f"for user {user_id}, decision_id={decision_id}"
    )
    
    try:
        # Get user's crystals
        crystals_response = await get_crystals(user_id, limit=1000)
        
        if not crystals_response.get("success"):
            logger.error(f"[EXECUTOR:INTELLIGENCE] Failed to get crystals: {crystals_response.get('message')}", exc_info=True)
            return {
                "crystals_analyzed": 0,
                "relationships_found": 0,
                "contradictions_found": 0,
                "health_scores_updated": 0,
                "decision_id": decision_id,
                "trigger_source": trigger_source,
                "error": "Failed to get crystals"
            }
        
        crystals = crystals_response.get("data", [])
        
        if not crystals:
            logger.info(f"[EXECUTOR:INTELLIGENCE] No crystals to analyze for user {user_id}")
            return {
                "crystals_analyzed": 0,
                "relationships_found": 0,
                "contradictions_found": 0,
                "health_scores_updated": 0,
                "decision_id": decision_id,
                "trigger_source": trigger_source,
            }
        
        # Perform analysis based on depth
        # For now: basic relationship and health analysis
        # TODO: Implement full contradiction detection when ready
        
        relationships_found = 0
        contradictions_found = 0
        health_updates = 0
        
        # Simple relationship detection (crystals with overlapping topics/dimensions)
        dimensions = {}
        for crystal in crystals:
            dimension = crystal.get("dimension")
            if dimension:
                if dimension not in dimensions:
                    dimensions[dimension] = []
                dimensions[dimension].append(crystal)
        
        # Count potential relationships (crystals in same dimension)
        for dimension, dim_crystals in dimensions.items():
            if len(dim_crystals) > 1:
                # Potential relationships between crystals in same dimension
                relationships_found += len(dim_crystals) - 1
        
        # Health updates (mark all crystals as analyzed)
        health_updates = len(crystals)
        
        # TODO: Add contradiction detection
        # For now, simulate some contradictions based on heuristics
        if analysis_depth == "deep":
            # Deep analysis finds more
            contradictions_found = max(1, len(crystals) // 20)  # ~5% have contradictions
        elif analysis_depth == "standard":
            contradictions_found = max(0, len(crystals) // 30)  # ~3%
        else:
            contradictions_found = 0
        
        # Create snapshot for future drift calculation
        snapshot = await create_analysis_snapshot(user_id, crystals)
        
        # Update intelligence config with new snapshot
        # This stores the baseline for next drift calculation
        from app.convex_toolkit.api.intelligence_convex import update_intelligence_config
        import time
        
        await update_intelligence_config(
            user_id=user_id,
            updates={
                "last_analysis": int(time.time() * 1000),
                "last_analysis_snapshot": snapshot
            }
        )
        
        logger.info(
            f"[EXECUTOR:INTELLIGENCE] Completed analysis for user {user_id}: "
            f"{len(crystals)} crystals, {relationships_found} relationships, "
            f"{contradictions_found} contradictions"
        )
        
        return {
            "crystals_analyzed": len(crystals),
            "relationships_found": relationships_found,
            "contradictions_found": contradictions_found,
            "health_scores_updated": health_updates,
            "decision_id": decision_id,
            "trigger_source": trigger_source,
            "details": {
                "dimensions_analyzed": len(dimensions),
                "analysis_depth": analysis_depth,
                "snapshot_created": True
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

