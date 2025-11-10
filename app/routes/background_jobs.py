"""
Background Jobs Monitoring - Health checks and job queue statistics.

Simple monitoring endpoints for the async job system.
"""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import Dict, Any, Optional
from app.background_jobs.redis_job_queue import get_redis_job_queue
from app.background_jobs.types.job_types import JobType, JobPriority

router = APIRouter(prefix="/background-jobs", tags=["background_jobs"])


class EnqueueJobRequest(BaseModel):
    """Request to enqueue a job to Redis."""
    jobId: str
    jobType: str
    userId: str
    payload: Dict[str, Any]
    priority: str = "normal"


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


@router.post("/enqueue")
async def enqueue_job(request: EnqueueJobRequest):
    """
    Enqueue a job to Redis queue.
    
    Internal endpoint called by Convex actions after creating Convex job record.
    This completes the atomic job creation pattern: Convex record → Redis enqueue.
    
    Args:
        request: Job details including jobId, jobType, userId, payload, priority
    
    Returns:
        Success status and jobId
    """
    try:
        # Convert string job type to JobType enum
        try:
            job_type = JobType(request.jobType)
        except ValueError:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid job type: {request.jobType}"
            )
        
        # Convert string priority to JobPriority enum
        try:
            priority = JobPriority(request.priority.lower())
        except ValueError:
            priority = JobPriority.NORMAL
        
        # Enqueue to Redis
        queue = get_redis_job_queue()
        redis_message_id = await queue.enqueue_job(
            job_type=job_type,
            user_id=request.userId,
            payload=request.payload,
            priority=priority,
            job_id=request.jobId,
            delay_seconds=0
        )
        
        if redis_message_id:
            return {
                "success": True,
                "jobId": request.jobId,
                "redisMessageId": redis_message_id
            }
        else:
            raise HTTPException(
                status_code=503,
                detail="Redis unavailable - job not enqueued"
            )
            
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Failed to enqueue job: {str(e)}"
        )

