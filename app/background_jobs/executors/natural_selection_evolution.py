"""
Natural Selection Evolution Executor - Background Job

Executes natural selection evolution using Convergence SDK genetic algorithms.
This replaces manual evolution with proven genetic algorithms.
"""

import logging
from typing import Dict, Any

from app.background_jobs.executors import register_executor
from app.background_jobs.types.job_types import JobType
from app.utility.log_sanitizer import sanitize_user_id_for_log

logger = logging.getLogger(__name__)


@register_executor(JobType.NATURAL_SELECTION_EVOLUTION)
async def execute_natural_selection_evolution(
    user_id: str, 
    payload: Dict[str, Any]
) -> Dict[str, Any]:
    """
    Execute natural selection evolution using Convergence SDK.
    
    Args:
        user_id: User ID
        payload: {
            entity_types: List[str],  # Types to evolve (default: ["crystal", "stardust"])
            time_window_days: int,    # Days for fitness calculation (default: 7)
            trigger_source: str       # What triggered evolution (default: "scheduled")
        }
    
    Returns:
        {success: bool, total_evolved: int, results: dict, error: str}
    """
    from app.agents.unified_intelligence.evolution.natural_selection_engine import NaturalSelectionEngine
    
    entity_types = payload.get("entity_types", ["crystal", "stardust"])
    time_window_days = payload.get("time_window_days", 7)
    trigger_source = payload.get("trigger_source", "scheduled")
    user_hash = sanitize_user_id_for_log(user_id)
    
    logger.info(f"[EXECUTOR:EVOLUTION] Starting natural selection evolution for user {user_hash}")
    
    try:
        # Initialize natural selection engine
        engine = NaturalSelectionEngine()
        
        results = {}
        total_evolved = 0
        
        # Evolve each entity type
        for entity_type in entity_types:
            logger.info(f"[EXECUTOR:EVOLUTION] Evolving {entity_type} for user {user_hash}")
            
            evolved_entities = await engine.evolve_user_entities(
                user_id, entity_type, time_window_days
            )
            
            results[entity_type] = {
                "evolved_count": len(evolved_entities),
                "entity_ids": [entity["_id"] for entity in evolved_entities]
            }
            total_evolved += len(evolved_entities)
        
        logger.info(f"[EXECUTOR:EVOLUTION] Evolution complete - {total_evolved} entities evolved")
        
        return {
            "success": True,
            "total_evolved": total_evolved,
            "results": results,
            "trigger_source": trigger_source,
            "time_window_days": time_window_days
        }
        
    except Exception as e:
        logger.error(f"[EXECUTOR:EVOLUTION] Evolution failed: {e}")
        return {
            "success": False,
            "error": str(e),
            "total_evolved": 0
        }
