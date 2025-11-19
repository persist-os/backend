"""
Background Jobs Monitoring - Health checks and job queue statistics.

Simple monitoring endpoints for the async job system.
"""

import json
import time
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel
from typing import Dict, Any, Optional
from app.background_jobs.redis_job_queue import get_redis_job_queue
from app.background_jobs.delayed_job_scheduler import get_delayed_job_scheduler
from app.background_jobs.types.job_types import JobType, JobPriority
from app.rate_limiter.redis_client import get_redis_client
from app.convex_toolkit.api import background_jobs_convex
from app.convex_toolkit.api.project_widgets_convex import get_widget, update_widget

router = APIRouter(prefix="/background-jobs", tags=["background_jobs"])


class EnqueueJobRequest(BaseModel):
    """Request to enqueue a job to Redis."""
    jobId: str
    jobType: str
    userId: str
    payload: Dict[str, Any]
    priority: str = "normal"


class KillJobRequest(BaseModel):
    """Request to kill a stuck job."""
    jobId: str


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


@router.post("/kill-stuck-job")
async def kill_stuck_job(request: KillJobRequest, http_request: Request):
    """
    EMERGENCY: Kill a stuck background job from Redis.
    
    This endpoint:
    1. Removes job from Redis ZSET (delayed jobs)
    2. ACKs job in Redis Streams (NORMAL and CRITICAL)
    3. Marks job as failed in Convex (with cancellation reason)
    4. Disables widget scheduling if widget exists
    
    Use this when a job is stuck in infinite retry loop.
    
    Args:
        request: Job ID to kill
    
    Returns:
        Success status and operations performed
    """
    job_id = request.jobId
    
    try:
        redis_client = await get_redis_client()
        if not redis_client:
            raise HTTPException(
                status_code=503,
                detail="Redis unavailable"
            )
        
        scheduler = get_delayed_job_scheduler()
        queue = get_redis_job_queue()
        
        operations = []
        success_count = 0
        
        # STEP 1: Remove from Redis ZSET (delayed jobs)
        try:
            all_jobs = await redis_client.zrange(scheduler.DELAYED_JOBS_ZSET, 0, -1, withscores=True)
            removed_count = 0
            
            for job_data, score in all_jobs:
                try:
                    job_info = json.loads(job_data)
                    job_id_in_redis = job_info.get("job_id")
                    
                    if job_id_in_redis == job_id:
                        result = await redis_client.zrem(scheduler.DELAYED_JOBS_ZSET, job_data)
                        if result:
                            removed_count += 1
                            success_count += 1
                except Exception:
                    continue
            
            if removed_count > 0:
                operations.append(f"Removed {removed_count} occurrence(s) from ZSET")
            else:
                operations.append("Job not found in ZSET (may already be removed or in stream)")
        except Exception as e:
            operations.append(f"Error removing from ZSET: {str(e)}")
        
        # STEP 2: Check and ACK in Redis Streams (search ALL messages, not just pending)
        try:
            acked_count = 0
            
            # Search NORMAL stream - check ALL messages (not just pending)
            # This catches jobs currently being processed by workers
            try:
                # Get recent messages from stream (last 1000 messages)
                all_messages = await redis_client.xrevrange(
                    queue.STREAM_NORMAL,
                    max='+',
                    min='-',
                    count=1000
                )
                
                for msg_id, data in all_messages:
                    decoded_data = {}
                    for key, value in data.items():
                        if isinstance(key, bytes):
                            key = key.decode('utf-8')
                        if isinstance(value, bytes):
                            value = value.decode('utf-8')
                        decoded_data[key] = value
                    
                    job_id_in_msg = decoded_data.get('job_id')
                    if job_id_in_msg == job_id:
                        # ACK this message (even if already processed)
                        await redis_client.xack(
                            queue.STREAM_NORMAL,
                            queue.CONSUMER_GROUP_NORMAL,
                            msg_id
                        )
                        acked_count += 1
                        success_count += 1
                        operations.append(f"ACKed message {msg_id.decode('utf-8') if isinstance(msg_id, bytes) else msg_id} from NORMAL stream")
            except Exception as e:
                operations.append(f"Error searching NORMAL stream: {str(e)}")
            
            # Search CRITICAL stream - check ALL messages
            try:
                all_messages = await redis_client.xrevrange(
                    queue.STREAM_CRITICAL,
                    max='+',
                    min='-',
                    count=1000
                )
                
                for msg_id, data in all_messages:
                    decoded_data = {}
                    for key, value in data.items():
                        if isinstance(key, bytes):
                            key = key.decode('utf-8')
                        if isinstance(value, bytes):
                            value = value.decode('utf-8')
                        decoded_data[key] = value
                    
                    job_id_in_msg = decoded_data.get('job_id')
                    if job_id_in_msg == job_id:
                        # ACK this message (even if already processed)
                        await redis_client.xack(
                            queue.STREAM_CRITICAL,
                            queue.CONSUMER_GROUP_CRITICAL,
                            msg_id
                        )
                        acked_count += 1
                        success_count += 1
                        operations.append(f"ACKed message {msg_id.decode('utf-8') if isinstance(msg_id, bytes) else msg_id} from CRITICAL stream")
            except Exception as e:
                operations.append(f"Error searching CRITICAL stream: {str(e)}")
            
            # Also check pending messages (jobs waiting to be processed)
            try:
                normal_pending = await redis_client.xpending(
                    queue.STREAM_NORMAL,
                    queue.CONSUMER_GROUP_NORMAL
                )
                
                if normal_pending and normal_pending.get('pending', 0) > 0:
                    pending_list = await redis_client.xpending_range(
                        queue.STREAM_NORMAL,
                        queue.CONSUMER_GROUP_NORMAL,
                        min='-',
                        max='+',
                        count=100
                    )
                    
                    for pending_msg in pending_list:
                        message_id = pending_msg['message_id']
                        messages = await redis_client.xrange(queue.STREAM_NORMAL, message_id, message_id, count=1)
                        if messages:
                            msg_id, data = messages[0]
                            decoded_data = {}
                            for key, value in data.items():
                                if isinstance(key, bytes):
                                    key = key.decode('utf-8')
                                if isinstance(value, bytes):
                                    value = value.decode('utf-8')
                                decoded_data[key] = value
                            
                            job_id_in_msg = decoded_data.get('job_id')
                            if job_id_in_msg == job_id:
                                await redis_client.xack(
                                    queue.STREAM_NORMAL,
                                    queue.CONSUMER_GROUP_NORMAL,
                                    message_id
                                )
                                acked_count += 1
                                success_count += 1
            except Exception as e:
                operations.append(f"Error checking NORMAL pending: {str(e)}")
            
            try:
                critical_pending = await redis_client.xpending(
                    queue.STREAM_CRITICAL,
                    queue.CONSUMER_GROUP_CRITICAL
                )
                
                if critical_pending and critical_pending.get('pending', 0) > 0:
                    pending_list = await redis_client.xpending_range(
                        queue.STREAM_CRITICAL,
                        queue.CONSUMER_GROUP_CRITICAL,
                        min='-',
                        max='+',
                        count=100
                    )
                    
                    for pending_msg in pending_list:
                        message_id = pending_msg['message_id']
                        messages = await redis_client.xrange(queue.STREAM_CRITICAL, message_id, message_id, count=1)
                        if messages:
                            msg_id, data = messages[0]
                            decoded_data = {}
                            for key, value in data.items():
                                if isinstance(key, bytes):
                                    key = key.decode('utf-8')
                                if isinstance(value, bytes):
                                    value = value.decode('utf-8')
                                decoded_data[key] = value
                            
                            job_id_in_msg = decoded_data.get('job_id')
                            if job_id_in_msg == job_id:
                                await redis_client.xack(
                                    queue.STREAM_CRITICAL,
                                    queue.CONSUMER_GROUP_CRITICAL,
                                    message_id
                                )
                                acked_count += 1
                                success_count += 1
            except Exception as e:
                operations.append(f"Error checking CRITICAL pending: {str(e)}")
            
            if acked_count > 0:
                operations.append(f"Total: ACKed {acked_count} message(s) from streams")
            else:
                operations.append("Job not found in streams (may already be ACKed or never enqueued)")
        except Exception as e:
            operations.append(f"Error checking streams: {str(e)}")
        
        # STEP 3: Mark as failed in Convex (optional - job may already be deleted)
        try:
            result = await background_jobs_convex.update_job_status(
                job_id=job_id,
                status="failed",
                error="EMERGENCY CANCELLATION: Job killed from Redis to stop infinite retry loop"
            )
            
            if result.get("success"):
                operations.append("Job marked as failed in Convex")
                success_count += 1
            else:
                error_msg = result.get('message', 'Unknown error')
                if "Job not found" in error_msg:
                    operations.append("Job already deleted in Convex (this is OK - Redis cleanup is what matters)")
                else:
                    operations.append(f"Failed to update Convex: {error_msg}")
        except Exception as e:
            error_str = str(e)
            if "Job not found" in error_str:
                operations.append("Job already deleted in Convex (this is OK - Redis cleanup is what matters)")
            else:
                operations.append(f"Error updating Convex: {error_str}")
        
        # STEP 4: Try to disable widget scheduling if we can find widget_id
        # Extract widget_id from Redis job data if Convex job is deleted
        widget_id = None
        user_id = None
        
        try:
            # Try to get widget_id from Redis job data first
            all_jobs = await redis_client.zrange(scheduler.DELAYED_JOBS_ZSET, 0, -1, withscores=True)
            for job_data, score in all_jobs:
                try:
                    job_info = json.loads(job_data)
                    if job_info.get("job_id") == job_id:
                        payload = job_info.get("payload", {})
                        if isinstance(payload, str):
                            payload = json.loads(payload)
                        widget_id = payload.get("widget_id")
                        user_id = payload.get("user_id") or job_info.get("user_id")
                        break
                except Exception:
                    continue
            
            # If not found in ZSET, try to find in stream messages
            if not widget_id:
                for stream_name in [queue.STREAM_NORMAL, queue.STREAM_CRITICAL]:
                    try:
                        all_messages = await redis_client.xrevrange(stream_name, max='+', min='-', count=1000)
                        for msg_id, data in all_messages:
                            decoded_data = {}
                            for key, value in data.items():
                                if isinstance(key, bytes):
                                    key = key.decode('utf-8')
                                if isinstance(value, bytes):
                                    value = value.decode('utf-8')
                                decoded_data[key] = value
                            
                            if decoded_data.get('job_id') == job_id:
                                payload_str = decoded_data.get('payload', '{}')
                                try:
                                    payload = json.loads(payload_str)
                                    widget_id = payload.get("widget_id")
                                    user_id = payload.get("user_id") or decoded_data.get("user_id")
                                    break
                                except Exception:
                                    pass
                        if widget_id:
                            break
                    except Exception:
                        continue
            
            # Disable widget if found
            if widget_id and user_id:
                widget_response = await get_widget(widget_id)
                if widget_response.success and widget_response.data:
                    widget = widget_response.data
                    if widget.get("scheduled", False):
                        update_response = await update_widget(widget_id, {
                            "scheduled": False,
                            "updatedAt": int(time.time() * 1000)
                        }, user_id)
                        
                        if update_response.success:
                            operations.append(f"Widget scheduling disabled (widget_id: {widget_id})")
                            success_count += 1
                else:
                    operations.append(f"Widget not found (widget_id: {widget_id}) - may already be deleted")
        except Exception as e:
            operations.append(f"Error disabling widget scheduling: {str(e)}")
        
        return {
            "success": success_count > 0,
            "jobId": job_id,
            "operations": operations,
            "operationsSucceeded": success_count,
            "message": "Job kill process completed" if success_count > 0 else "No operations succeeded"
        }
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Failed to kill job: {str(e)}"
        )

