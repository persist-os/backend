"""
Crystal Formation Helper Functions

Modular helper functions to reduce the length of crystal_formation.py
and improve maintainability.
"""

import logging
import time
from typing import List, Dict, Tuple, Any

from app.models.crystal_models import Crystal, CrystalShard
# ID extraction helpers - no validation, Convex handles that
def safe_id_extract(obj):
    """Extract ID from object without validation"""
    if isinstance(obj, str):
        return obj
    if hasattr(obj, 'convex_id'):
        return obj.convex_id
    if hasattr(obj, '_id'):
        return obj._id
    if hasattr(obj, 'id'):
        return obj.id
    return None

def filter_valid_ids(ids, table_name=None):
    """Filter to non-empty IDs - Convex will validate them"""
    return [id_val for id_val in ids if id_val and isinstance(id_val, str) and id_val.strip()]

logger = logging.getLogger(__name__)


def create_formation_stats(
    input_shards: int,
    unprocessed_shards: int,
    formation_run_id: str
) -> Dict[str, Any]:
    """Create initial formation statistics dictionary."""
    return {
        "input_shards": input_shards,
        "unprocessed_shards": unprocessed_shards,
        "clusters_formed": 0,
        "crystals_created": 0,
        "crystals_failed": 0,
        "shards_consumed": 0,
        "evolution_events": 0,
        "start_time": time.time(),
        "formation_run_id": formation_run_id,
        "errors": []
    }


def validate_shard_requirements(working_shards: List[CrystalShard], min_shards: int = 5) -> Tuple[bool, str]:
    """
    Validate that we have enough shards for crystal formation.
    
    Returns:
        Tuple of (is_valid, error_message)
    """
    if len(working_shards) < min_shards:
        return False, f"Insufficient unprocessed shards: {len(working_shards)} (need ≥{min_shards})"
    
    # Check for Convex IDs
    shards_with_ids = sum(1 for s in working_shards if getattr(s, 'convex_id', None))
    if shards_with_ids == 0:
        return False, "No shards have valid Convex IDs"
    
    if shards_with_ids < len(working_shards) * 0.8:  # 80% threshold
        logger.warning(f"Only {shards_with_ids}/{len(working_shards)} shards have Convex IDs")
    
    return True, ""


def finalize_formation_stats(
    formation_stats: Dict[str, Any],
    crystals: List[Crystal],
    cluster_stats: Dict[str, Any],
    management_stats: Dict[str, Any]
) -> Dict[str, Any]:
    """Finalize formation statistics with all results."""
    formation_stats["end_time"] = time.time()
    formation_stats["duration_seconds"] = formation_stats["end_time"] - formation_stats["start_time"]
    formation_stats["total_duration"] = formation_stats["duration_seconds"]  # Backwards compatibility
    formation_stats["crystals_created"] = len(crystals)
    
    # Merge cluster stats
    formation_stats.update({
        "embeddings_generated": cluster_stats.get("embeddings_generated", 0),
        "embeddings_failed": cluster_stats.get("embeddings_failed", 0)
    })
    
    # Add management stats summary
    formation_stats["management_summary"] = {
        "total_processed": management_stats.get("total_processed", 0),
        "crystals_created": management_stats.get("crystals_created", 0),
        "crystals_updated": management_stats.get("crystals_updated", 0),
        "emergency_saves": management_stats.get("emergency_saves", 0)
    }
    
    return formation_stats


async def update_shard_usage_tracking(
    user_id: str,
    working_shards: List[CrystalShard],
    crystals: List[Crystal]
) -> Dict[str, Any]:
    """
    Update shard usage tracking for created crystals.
    
    Returns:
        Dictionary with tracking results
    """
    try:
        from app.agents.persona_crystallization.crystal_formation.shard_management_system import update_shard_usage_tracking
        
        # Extract valid shard IDs
        shard_ids = [safe_id_extract(shard) for shard in working_shards]
        valid_shard_ids = filter_valid_ids(shard_ids, "crystal_shards")
        
        if not valid_shard_ids:
            logger.warning("No valid shard IDs found for usage tracking")
            return {"error": "No valid shard IDs"}
        
        # Update usage tracking
        tracking_result = await update_shard_usage_tracking(
            user_id=user_id,
            shard_ids=valid_shard_ids,
            crystal_ids=[c.crystal_id for c in crystals if c.crystal_id]
        )
        
        return {
            "success": True,
            "tracked_shards": len(valid_shard_ids),
            "tracking_result": tracking_result
        }
        
    except Exception as e:
        logger.error(f"❌ [FORMATION HELPERS] Shard usage tracking failed: {str(e)}")
        return {"error": str(e)}


def log_formation_summary(
    formation_stats: Dict[str, Any],
    crystals: List[Crystal]
) -> None:
    """Log a comprehensive formation summary."""
    duration = formation_stats.get("total_duration", 0)
    
    logger.info(f"🔮 [CRYSTAL FORMATION] PIPELINE COMPLETE:")
    logger.info(f"  • Duration: {duration:.2f}s")
    logger.info(f"  • Unprocessed shards: {formation_stats['unprocessed_shards']}")
    logger.info(f"  • Clusters formed: {formation_stats['clusters_formed']}")
    logger.info(f"  • Crystals created: {len(crystals)}")
    logger.info(f"  • Shards consumed: {formation_stats['shards_consumed']}")
    
    if formation_stats.get("errors"):
        logger.warning(f"  • Errors encountered: {len(formation_stats['errors'])}")


def create_insufficient_shards_response(
    input_shards: int,
    unprocessed_shards: int,
    formation_run_id: str,
    error_message: str
) -> Tuple[List[Crystal], Dict[str, Any]]:
    """Create response for insufficient shards scenario."""
    return [], {
        "input_shards": input_shards,
        "unprocessed_shards": unprocessed_shards,
        "error": error_message,
        "formation_run_id": formation_run_id,
        "end_time": time.time()
    }


def handle_formation_error(
    error: Exception,
    formation_stats: Dict[str, Any]
) -> Tuple[List[Crystal], Dict[str, Any]]:
    """Handle formation pipeline errors gracefully."""
    error_msg = str(error)
    logger.error(f"❌ [CRYSTAL FORMATION] Pipeline failed: {error_msg}")
    
    formation_stats["end_time"] = time.time()
    formation_stats["duration_seconds"] = formation_stats["end_time"] - formation_stats["start_time"]
    formation_stats["total_duration"] = formation_stats["duration_seconds"]  # Backwards compatibility
    formation_stats["pipeline_failed"] = True
    formation_stats["error"] = error_msg
    
    return [], formation_stats


async def mark_all_shards_consumed(
    crystals: List[Crystal],
    formation_stats: Dict[str, Any]
) -> None:
    """Mark all crystal shards as consumed and update stats."""
    from app.agents.persona_crystallization.shard_formation import shard_utils

    total_consumed = 0
    
    for crystal in crystals:
        if crystal.shardIds:
            result = await shard_utils.mark_shards_consumed(crystal.shardIds, crystal.crystal_id)
            # Handle response from shard lifecycle manager
            if isinstance(result, dict) and result.get('markedCount', 0) > 0:
                marked_count = result['markedCount']
                total_consumed += marked_count
                logger.info(f"✅ [FORMATION HELPERS] Marked {marked_count} shards as consumed for crystal {crystal.crystal_id}")
            else:
                logger.warning(f"Failed to mark shards as consumed for crystal {crystal.crystal_id}: {result}")
                if isinstance(result, dict) and 'error' in result:
                    logger.error(f"Error details: {result['error']}")
    
    formation_stats["shards_consumed"] = total_consumed
    logger.info(f"🔄 [FORMATION HELPERS] Marked {total_consumed} shards as consumed")


def extract_cluster_names(shard_clusters: Dict[str, List[CrystalShard]]) -> List[str]:
    """Extract cluster names for logging purposes."""
    return [f"{name}({len(shards)})" for name, shards in shard_clusters.items()]


def calculate_formation_efficiency(formation_stats: Dict[str, Any]) -> Dict[str, float]:
    """Calculate formation efficiency metrics."""
    unprocessed = formation_stats.get("unprocessed_shards", 0)
    consumed = formation_stats.get("shards_consumed", 0)
    created = formation_stats.get("crystals_created", 0)
    duration = formation_stats.get("total_duration", 1)
    
    return {
        "consumption_rate": consumed / max(unprocessed, 1),
        "crystals_per_second": created / max(duration, 1),
        "shards_per_crystal": consumed / max(created, 1),
        "cluster_efficiency": formation_stats.get("clusters_formed", 0) / max(created, 1)
    }


def should_trigger_evolution_phase(
    crystals: List[Crystal],
    formation_stats: Dict[str, Any],
    evolution_threshold: int = 3
) -> bool:
    """
    Determine if evolution phase should be triggered.
    
    Args:
        crystals: List of newly created crystals
        formation_stats: Formation statistics
        evolution_threshold: Minimum crystals needed to trigger evolution
        
    Returns:
        True if evolution phase should be triggered
    """
    if len(crystals) < evolution_threshold:
        return False
    
    # Check if we have sufficient evidence for evolution
    total_shards = formation_stats.get("shards_consumed", 0)
    if total_shards < 15:  # Need substantial evidence
        return False
    
    # Check formation success rate
    failed = formation_stats.get("crystals_failed", 0)
    success_rate = len(crystals) / max(len(crystals) + failed, 1)
    
    return success_rate > 0.7  # 70% success rate threshold
