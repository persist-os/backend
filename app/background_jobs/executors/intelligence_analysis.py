"""
Intelligence Analysis Executor & Hook

Analyzes crystal network for relationships, contradictions, and health.
"""

import logging
import time
from typing import Dict, Any

from app.background_jobs.executors import register_executor, register_hook
from app.background_jobs.types.job_types import JobType

logger = logging.getLogger(__name__)


@register_executor(JobType.INTELLIGENCE_ANALYSIS)
async def execute_intelligence_analysis(user_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    """
    Execute intelligence analysis on crystals.
    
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
    
    analysis_depth = payload.get("analysis_depth", "standard")
    decision_id = payload.get("decision_id")
    trigger_source = payload.get("trigger_source", "bandit")
    
    logger.info(
        f"[EXECUTOR:INTELLIGENCE] Running {analysis_depth} analysis "
        f"for user {user_id}, decision_id={decision_id}"
    )
    
    try:
        # Use the crystal analyzer for real analysis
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


@register_hook(JobType.INTELLIGENCE_ANALYSIS)
async def intelligence_analysis_hook(user_id: str, result: Dict[str, Any]):
    """
    After intelligence analysis: Update MAB arm with reward.
    """
    logger.info(f"[HOOK:INTELLIGENCE] Analysis complete for user {user_id}")
    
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

