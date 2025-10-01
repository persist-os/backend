"""
Convex Intelligence API - Python interface to Convex crystal_intelligence system.

Provides functions to interact with the crystal crystal_intelligence system from Python:
- Trigger crystal_intelligence analysis
- Query crystal_intelligence state
- Update crystal_intelligence data

Follows the established pattern from crystal_convex.py using call_convex_api.
"""

import logging
from typing import Optional, Dict, Any, List
from .base import call_convex_api

logger = logging.getLogger(__name__)


async def check_intelligence_triggers(
    user_id: str,
    event_type: str
) -> Dict[str, Any]:
    """
    Check if crystal_intelligence analysis should be triggered.
    
    This is called automatically after tracked activities (chat, smart notes, etc.)
    and is completely non-blocking.
    
    Args:
        user_id: User ID to check triggers for
        event_type: Type of event ("chat", "smart_note", "crystal_formation", "crystal_retrieval")
        
    Returns:
        Formatted API response: {success: bool, data: Any, message: str}
    """
    try:
        # Call HTTP route that triggers internal action
        path = "api/crystal_intelligence/trigger"
        response = await call_convex_api(
            path,
            method="POST",
            args={
                "userId": user_id,
                "event_type": event_type
            },
            timeout=5  # Short timeout - this is fire-and-forget
        )
        
        if response.get("success"):
            logger.debug(f"[INTELLIGENCE API] Trigger check queued for user {user_id}")
        
        return response
        
    except Exception as e:
        # Trigger checks are non-critical - log but don't fail
        logger.debug(
            f"[INTELLIGENCE API] Trigger check error (non-critical): {e}"
        )
        return {
            "success": False,
            "data": None,
            "message": f"Trigger check failed: {str(e)}"
        }


async def get_user_intelligence_config(
    user_id: str
) -> Dict[str, Any]:
    """
    Get user's crystal_intelligence configuration.
    
    Returns default config if user hasn't customized settings.
    
    Args:
        user_id: User ID to get config for
        
    Returns:
        Formatted API response with config data
    """
    path = "api/crystal_intelligence/config"
    response = await call_convex_api(
        path,
        method="POST",
        args={"userId": user_id},
        timeout=10
    )
    return response


async def get_pending_intelligence_jobs(
    limit: int = 10
) -> Dict[str, Any]:
    """
    Get pending crystal_intelligence jobs for processing.
    
    Used by background job processor (called from Convex scheduled action).
    
    Args:
        limit: Maximum number of jobs to return
        
    Returns:
        Formatted API response with list of pending jobs
    """
    path = "api/crystal_intelligence/jobs/pending"
    response = await call_convex_api(
        path,
        method="POST",
        args={"limit": limit},
        timeout=10
    )
    return response


async def update_job_status(
    job_id: str,
    status: str,
    results: Optional[Dict[str, Any]] = None
) -> Dict[str, Any]:
    """
    Update crystal_intelligence job status.
    
    Args:
        job_id: Job ID to update
        status: New status ("running", "completed", "failed")
        results: Optional results data
        
    Returns:
        Formatted API response
    """
    import time
    
    args: Dict[str, Any] = {
        "jobId": job_id,
        "status": status
    }
    
    if status == "running":
        args["started_at"] = int(time.time() * 1000)
    elif status in ["completed", "failed"]:
        args["completed_at"] = int(time.time() * 1000)
    
    if results:
        args["results"] = results
    
    path = "api/crystal_intelligence/job/update"
    response = await call_convex_api(
        path,
        method="POST",
        args=args,
        timeout=10
    )
    return response


async def update_crystal_intelligence(
    user_id: str,
    crystal_id: str,
    intelligence_data: Dict[str, Any],
    analysis_depth: str = "standard"
) -> Dict[str, Any]:
    """
    Update crystal_intelligence state for a crystal.
    
    Called by the analyzer after computing crystal_intelligence.
    
    Args:
        user_id: User ID
        crystal_id: Crystal ID
        intelligence_data: Intelligence data to store
        analysis_depth: Depth of analysis performed
        
    Returns:
        Formatted API response
    """
    path = "api/crystal_intelligence/update"
    response = await call_convex_api(
        path,
        method="POST",
        args={
            "userId": user_id,
            "crystalId": crystal_id,
            "crystal_intelligence": intelligence_data,
            "analysis_depth": analysis_depth
        },
        timeout=15
    )
    
    if response.get("success"):
        logger.debug(
            f"[INTELLIGENCE API] Updated crystal_intelligence for crystal {crystal_id}"
        )
    
    return response
