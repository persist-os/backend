"""
Job Recovery System - Handles jobs stuck in RUNNING after backend restart.

When backend crashes/restarts, jobs that were in-progress get stuck in RUNNING
status. This module detects and recovers them on startup.
"""

import logging
from typing import Dict, Any

from app.convex_toolkit.api import job_recovery_convex

logger = logging.getLogger(__name__)


async def recover_stuck_jobs(max_age_minutes: int = 10) -> Dict[str, Any]:
    """
    Find and recover jobs stuck in RUNNING status.
    
    Strategy:
    1. Find all jobs in RUNNING status older than max_age_minutes
    2. Reset them to QUEUED so they can be retried
    3. Log recovery actions
    
    Args:
        max_age_minutes: Jobs older than this are considered stuck (default: 10)
        
    Returns:
        {
            "success": bool,
            "recovered": int,
            "failed": int,
            "jobs": List[str] (job IDs that were reset)
        }
    """
    try:
        logger.info(f"[JOB_RECOVERY] 🔍 Checking for stuck jobs (older than {max_age_minutes}m)...")
        
        result = await job_recovery_convex.reset_all_stuck_jobs(max_age_minutes)
        
        if result.get("success"):
            recovered = result.get("recovered", 0)
            failed = result.get("failed", 0)
            
            if recovered > 0:
                logger.info(f"[JOB_RECOVERY] ✅ Recovered {recovered} stuck jobs")
            if failed > 0:
                logger.warning(f"[JOB_RECOVERY] ⚠️ Failed to recover {failed} jobs")
            if recovered == 0 and failed == 0:
                logger.info(f"[JOB_RECOVERY] ✅ No stuck jobs found")
        else:
            logger.error(f"[JOB_RECOVERY] ❌ Recovery failed: {result.get('message')}")
        
        return result
        
    except Exception as e:
        logger.error(f"[JOB_RECOVERY] Failed to recover stuck jobs: {e}", exc_info=True)
        return {
            "success": False,
            "recovered": 0,
            "failed": 0,
            "message": str(e)
        }


async def manual_reset_job(job_id: str, reason: str = "Manual reset") -> bool:
    """
    Manually reset a stuck job to QUEUED.
    
    Use this when you know a job is stuck and needs to be retried.
    
    Args:
        job_id: Job ID to reset
        reason: Reason for reset (optional)
        
    Returns:
        True if successful, False otherwise
    """
    try:
        logger.info(f"[JOB_RECOVERY] 🔧 Manually resetting job {job_id}")
        
        response = await job_recovery_convex.reset_stuck_job(job_id, reason)
        
        if response.get("success"):
            logger.info(f"[JOB_RECOVERY] ✅ Job {job_id} reset to QUEUED")
            return True
        else:
            logger.error(f"[JOB_RECOVERY] Failed to reset job {job_id}: {response.get('message')}")
            return False
            
    except Exception as e:
        logger.error(f"[JOB_RECOVERY] Failed to reset job {job_id}: {e}", exc_info=True)
        return False
