"""
Project Quality Calculator

Computes quality scores for auto-promoted projects to provide reward signals
for the project seed MAB. This enables the system to learn which promotion
strategies work best for each user.

Quality is measured by project activity over a time window:
- Notes added to project
- Conversations started
- Widgets executed
- Daily user engagement

Part of the AI-Native Living Intelligence architecture - self-learning emergence.
"""

import logging
from typing import Dict, Any, Optional
from datetime import datetime, timedelta

from app.convex_toolkit.api.projects import get_project_by_id
from app.background_jobs.project_seed_mab import record_seed_promotion_outcome
from app.utility.log_sanitizer import sanitize_user_id_for_log

logger = logging.getLogger(__name__)


# === QUALITY SCORING WEIGHTS ===

QUALITY_WEIGHTS = {
    "notes_added": 0.3,        # User is adding content
    "conversations": 0.4,       # User is actively working
    "widgets": 0.2,             # Project features being used
    "daily_activity": 0.1,      # Sustained engagement
}

# Activity thresholds for "good" quality (per 7 days)
GOOD_QUALITY_THRESHOLDS = {
    "notes_added": 5,          # At least 5 notes
    "conversations": 2,         # At least 2 conversations
    "widgets": 1,               # At least 1 widget
    "active_days": 3,           # Active on 3+ days
}


async def compute_project_quality(
    project_id: str,
    time_window_days: int = 7
) -> float:
    """
    Compute project quality score (0-1) for MAB reward.
    
    Measures how actively the user is engaging with an auto-promoted project.
    Higher score = good promotion decision, lower score = poor promotion.
    
    Args:
        project_id: Project ID to evaluate
        time_window_days: Days to look back (default 7)
    
    Returns:
        Quality score between 0 and 1
    """
    try:
        logger.info(f"📊 [PROJECT QUALITY] Computing quality for project {project_id}")
        
        # Get project data (first call without user_id for backward compatibility)
        project = await get_project_by_id(project_id)
        
        if not project:
            logger.warning(f"⚠️ [PROJECT QUALITY] Project not found: {project_id}")
            return 0.0
        
        # Get project data with proper user validation (second call with userId)
        user_id = project.get('userId')
        if user_id:
            project = await get_project_by_id(project_id, user_id)
            if not project:
                user_hash = sanitize_user_id_for_log(user_id)
                logger.warning(f"⚠️ [PROJECT QUALITY] Project access denied for user {user_hash}")
                return 0.0
        
        # Get activity metrics
        metrics = await _get_project_activity_metrics(project, time_window_days)
        
        # Compute weighted quality score
        quality_score = (
            _normalize_metric(metrics["notes_added"], GOOD_QUALITY_THRESHOLDS["notes_added"]) * QUALITY_WEIGHTS["notes_added"] +
            _normalize_metric(metrics["conversations"], GOOD_QUALITY_THRESHOLDS["conversations"]) * QUALITY_WEIGHTS["conversations"] +
            _normalize_metric(metrics["widgets"], GOOD_QUALITY_THRESHOLDS["widgets"]) * QUALITY_WEIGHTS["widgets"] +
            _normalize_metric(metrics["active_days"], GOOD_QUALITY_THRESHOLDS["active_days"]) * QUALITY_WEIGHTS["daily_activity"]
        )
        
        # Clamp to [0, 1]
        quality_score = min(1.0, max(0.0, quality_score))
        
        logger.info(f"✅ [PROJECT QUALITY] Project {project_id} quality: {quality_score:.2f}")
        logger.debug(f"   - Metrics: {metrics}")
        
        return quality_score
        
    except Exception as e:
        logger.error(f"❌ [PROJECT QUALITY] Error computing quality: {str(e)}", exc_info=True)
        return 0.0


async def compute_and_record_project_reward(
    user_id: str,
    seed_id: str,
    project_id: str,
    time_window_days: int = 7
) -> Dict[str, Any]:
    """
    Compute project quality and record reward for MAB learning.
    
    This function should be called 7 days after a seed is promoted
    to give the MAB feedback on whether the promotion was good.
    
    Args:
        user_id: User ID
        seed_id: Seed that was promoted
        project_id: Project that was created
        time_window_days: Days to evaluate (default 7)
    
    Returns:
        Dict with quality score and status
    """
    try:
        logger.info(f"🎯 [PROJECT REWARD] Computing reward for project {project_id} (seed {seed_id})")
        
        # Compute quality score
        quality_score = await compute_project_quality(project_id, time_window_days)
        
        # Record outcome for MAB learning
        await record_seed_promotion_outcome(
            user_id=user_id,
            seed_id=seed_id,
            project_id=project_id,
            project_quality=quality_score
        )
        
        logger.info(f"✅ [PROJECT REWARD] Reward recorded: quality={quality_score:.2f}")
        
        return {
            "success": True,
            "project_id": project_id,
            "quality_score": quality_score,
            "time_window_days": time_window_days,
        }
        
    except Exception as e:
        logger.error(f"❌ [PROJECT REWARD] Error computing reward: {str(e)}", exc_info=True)
        return {
            "success": False,
            "error": str(e)
        }


async def _get_project_activity_metrics(
    project: Dict[str, Any],
    time_window_days: int
) -> Dict[str, int]:
    """
    Extract activity metrics from project data.
    
    Args:
        project: Project data from Convex
        time_window_days: Days to look back
    
    Returns:
        Dict with activity counts
    """
    try:
        now = datetime.now().timestamp()
        window_start = now - (time_window_days * 24 * 60 * 60)
        
        # Get content arrays
        note_ids = project.get("noteIds", [])
        conversation_ids = project.get("conversationIds", [])
        
        # For MVP, we count total content as proxy for activity
        # In production, we'd query actual timestamps to filter by time window
        metrics = {
            "notes_added": len(note_ids),
            "conversations": len(conversation_ids),
            "widgets": len(project.get("widgets", [])),
            "active_days": _estimate_active_days(project, time_window_days),
        }
        
        return metrics
        
    except Exception as e:
        logger.error(f"❌ [PROJECT QUALITY] Error getting metrics: {str(e)}", exc_info=True)
        return {
            "notes_added": 0,
            "conversations": 0,
            "widgets": 0,
            "active_days": 0,
        }


def _estimate_active_days(project: Dict[str, Any], time_window_days: int) -> int:
    """
    Estimate number of active days based on project activity.
    
    For MVP, we use a simple heuristic based on content counts.
    In production, we'd query actual activity timestamps.
    
    Args:
        project: Project data
        time_window_days: Days in window
    
    Returns:
        Estimated active days
    """
    try:
        # Simple heuristic: estimate based on total activity
        total_activity = (
            len(project.get("noteIds", [])) +
            len(project.get("conversationIds", [])) * 2 +
            len(project.get("widgets", []))
        )
        
        # Rough estimate: 2 activities per active day
        estimated_days = min(time_window_days, total_activity // 2)
        
        return estimated_days
        
    except Exception as e:
        logger.error(f"❌ [PROJECT QUALITY] Error estimating days: {str(e)}", exc_info=True)
        return 0


def _normalize_metric(value: int, threshold: int) -> float:
    """
    Normalize a metric value to [0, 1] range.
    
    Args:
        value: Actual metric value
        threshold: "Good quality" threshold
    
    Returns:
        Normalized score (0-1)
    """
    if threshold == 0:
        return 1.0 if value > 0 else 0.0
    
    # Score is value/threshold, capped at 1.0
    return min(1.0, value / threshold)


# === BATCH PROCESSING ===

async def compute_rewards_for_pending_promotions(batch_size: int = 10) -> Dict[str, Any]:
    """
    Batch compute rewards for promotions that are 7+ days old.
    
    Uses existing decision records to find promotions needing reward calculation.
    This should be run as a scheduled background job (e.g., daily cron).
    
    Args:
        batch_size: Max promotions to process per run
    
    Returns:
        Dict with processing stats
    """
    try:
        logger.info(f"🔄 [PROJECT REWARD BATCH] Starting batch reward computation")
        
        # Get recent decisions for all users
        # Note: This is simplified - in production, you'd iterate through users
        # or have a dedicated query for old unrewarded decisions
        # Convergence SDK will handle decision tracking and reward computation
        
        # For MVP, we'll need to track users who have seed promotions
        # Store pending promotions in a simple list for now
        # In production, query Convex for crystals with auto_promoted=True
        # and promoted within last 7-30 days, not yet rewarded
        
        logger.info(f"📋 [PROJECT REWARD BATCH] Batch processing not yet implemented - needs user iteration")
        logger.info(f"    To implement: Query crystals with auto_promoted=True, age 7-30 days")
        logger.info(f"    Then call compute_and_record_project_reward for each")
        
        # Placeholder implementation
        return {
            "success": True,
            "processed": 0,
            "message": "Batch processing requires user iteration - implement in production"
        }
        
    except Exception as e:
        logger.error(f"❌ [PROJECT REWARD BATCH] Batch error: {str(e)}", exc_info=True)
        return {
            "success": False,
            "error": str(e)
        }
