"""
Job Recovery Convex Toolkit - Functions for recovering stuck jobs.

Provides Python interface to Convex job recovery endpoints.
"""

import logging
from typing import Dict, Any, List, Optional

from app.convex_toolkit.api.base import call_convex_api

logger = logging.getLogger(__name__)


async def get_stuck_jobs(max_age_minutes: int = 10) -> Dict[str, Any]:
    """
    Get all jobs stuck in RUNNING status.
    
    Args:
        max_age_minutes: Jobs older than this are considered stuck
        
    Returns:
        {
            "success": bool,
            "jobs": [
                {
                    "_id": str,
                    "jobId": str,
                    "userId": str,
                    "type": str,
                    "status": str,
                    "createdAt": int,
                    "startedAt": int,
                    "workerId": str
                }
            ]
        }
    """
    try:
        response = await call_convex_api(
            path="api/backgroundJobs/getStuckJobs",
            method="POST",
            args={"maxAgeMinutes": max_age_minutes},
            timeout=30
        )
        return response
    except Exception as e:
        logger.error(f"Failed to get stuck jobs: {e}", exc_info=True)
        return {
            "success": False,
            "message": str(e),
            "jobs": []
        }


async def reset_stuck_job(job_id: str, reason: Optional[str] = None) -> Dict[str, Any]:
    """
    Reset a stuck job back to QUEUED status.
    
    Args:
        job_id: Job ID to reset
        reason: Optional reason for reset
        
    Returns:
        {
            "success": bool,
            "message": str (if failed)
        }
    """
    try:
        args = {"jobId": job_id}
        if reason:
            args["reason"] = reason
            
        response = await call_convex_api(
            path="api/backgroundJobs/resetStuckJob",
            method="POST",
            args=args,
            timeout=30
        )
        return response
    except Exception as e:
        logger.error(f"Failed to reset stuck job {job_id}: {e}", exc_info=True)
        return {
            "success": False,
            "message": str(e)
        }


async def reset_all_stuck_jobs(max_age_minutes: int = 10) -> Dict[str, Any]:
    """
    Find and reset all stuck jobs.
    
    Args:
        max_age_minutes: Jobs older than this are considered stuck
        
    Returns:
        {
            "success": bool,
            "recovered": int,
            "failed": int,
            "jobs": List[str] (job IDs that were reset)
        }
    """
    try:
        # Get stuck jobs
        stuck_response = await get_stuck_jobs(max_age_minutes)
        
        if not stuck_response.get("success"):
            return {
                "success": False,
                "recovered": 0,
                "failed": 0,
                "message": stuck_response.get("message", "Failed to fetch stuck jobs")
            }
        
        stuck_jobs = stuck_response.get("jobs", [])
        
        if not stuck_jobs:
            logger.info("[JOB_RECOVERY] No stuck jobs found")
            return {
                "success": True,
                "recovered": 0,
                "failed": 0,
                "jobs": []
            }
        
        logger.info(f"[JOB_RECOVERY] Found {len(stuck_jobs)} stuck jobs, resetting...")
        
        # Reset each stuck job
        recovered = []
        failed = []
        
        for job in stuck_jobs:
            job_id = job.get("jobId")
            reset_response = await reset_stuck_job(
                job_id, 
                reason=f"Auto-recovery: stuck in RUNNING for {max_age_minutes}+ minutes"
            )
            
            if reset_response.get("success"):
                recovered.append(job_id)
                logger.info(f"[JOB_RECOVERY] ✅ Reset job {job_id} (type: {job.get('type')})")
            else:
                failed.append(job_id)
                logger.error(f"[JOB_RECOVERY] ❌ Failed to reset job {job_id}")
        
        return {
            "success": True,
            "recovered": len(recovered),
            "failed": len(failed),
            "jobs": recovered
        }
        
    except Exception as e:
        logger.error(f"Failed to reset all stuck jobs: {e}", exc_info=True)
        return {
            "success": False,
            "recovered": 0,
            "failed": 0,
            "message": str(e)
        }

