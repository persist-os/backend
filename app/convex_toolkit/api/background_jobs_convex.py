"""
Background Jobs Convex API - CRUD operations for job tracking.

This module ONLY handles Convex API calls, no business logic.
Follows the same patterns as other convex_toolkit API modules.
"""

from typing import Dict, Any, Optional, List
from app.convex_toolkit.api.base import call_convex_api


async def create_job(
    user_id: str,
    job_type: str,
    payload: Dict[str, Any],
    priority: str = "normal"
) -> Dict[str, Any]:
    """
    Create job record in Convex and get the Convex-generated job ID.
    Called BEFORE enqueueing to Redis to get the job ID.
    
    Returns:
        Formatted response: {"success": bool, "jobId": str, "data": Any, "message": str}
    """
    import logging
    logger = logging.getLogger(__name__)
    logger.info(f"[BACKGROUND_JOBS] Creating job record: type={job_type}, user={user_id}, priority={priority}")
    
    return await call_convex_api(
        path="api/backgroundJobs/create",
        method="POST",
        args={
            "userId": user_id,
            "type": job_type,
            "payload": payload,
            "priority": priority,
        },
        timeout=60  # Increased for bulk import with large payloads (100k words)
    )


async def update_job_status(
    job_id: str,
    status: str,
    worker_id: Optional[str] = None,
    result: Optional[Dict[str, Any]] = None,
    error: Optional[str] = None
) -> Dict[str, Any]:
    """
    Update job status in Convex.
    
    Returns:
        Formatted response: {"success": bool, "data": Any, "message": str}
    """
    args = {"jobId": job_id, "status": status}
    
    if worker_id:
        args["workerId"] = worker_id
    if result:
        args["result"] = result
    if error:
        args["error"] = error
    
    return await call_convex_api(
        path="api/backgroundJobs/updateStatus",
        method="POST",
        args=args,
        timeout=90  # Increased for bulk imports with many concurrent updates
    )


async def get_user_jobs(
    user_id: str,
    job_type: Optional[str] = None,
    status: Optional[str] = None,
    limit: int = 10
) -> Dict[str, Any]:
    """
    Get user's jobs.
    
    Returns:
        Formatted response: {"success": bool, "data": list, "message": str}
    """
    args = {"userId": user_id, "limit": limit}
    
    if job_type:
        args["jobType"] = job_type
    if status:
        args["status"] = status
    
    return await call_convex_api(
        path="api/backgroundJobs/getUserJobs",
        method="POST",
        args=args,
        timeout=10
    )


async def get_job_stats(user_id: str) -> Dict[str, Any]:
    """
    Get job statistics for a user.
    
    Returns:
        Formatted response: {"success": bool, "data": dict, "message": str}
    """
    return await call_convex_api(
        path="api/backgroundJobs/getJobStats",
        method="POST",
        args={"userId": user_id},
        timeout=10
    )

