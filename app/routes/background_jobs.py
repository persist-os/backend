"""
Background Jobs Monitoring - Health checks and job queue statistics.

Simple monitoring endpoints for the async job system.
"""

from fastapi import APIRouter, HTTPException
from app.background_jobs.redis_job_queue import get_redis_job_queue

router = APIRouter(prefix="/background-jobs", tags=["background_jobs"])


@router.get("/health")
async def health_check():
    """
    Health check for job queue system.
    
    Returns:
        Status of Redis queue and worker availability
    """
    try:
        queue = get_redis_job_queue()
        stats = await queue.get_queue_stats()
        
        return {
            "healthy": stats.get("redis_available", False),
            "redis_available": stats.get("redis_available", False),
            "message": "Job queue is operational" if stats.get("redis_available") else "Redis unavailable"
        }
    except Exception as e:
        return {
            "healthy": False,
            "redis_available": False,
            "error": str(e),
            "message": "Job queue system error"
        }


@router.get("/stats")
async def get_queue_stats():
    """
    Get job queue statistics.
    
    Returns:
        Queue depth, pending messages, etc.
    """
    try:
        queue = get_redis_job_queue()
        stats = await queue.get_queue_stats()
        
        return {
            "success": True,
            "data": stats
        }
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Failed to get queue stats: {str(e)}"
        )

