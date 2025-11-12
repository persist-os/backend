"""
Email Reply Check Executor

Checks for new replies to sent emails by fetching Gmail thread messages.
Updates artifact with new replies found.
"""

import logging
import time
from typing import Dict, Any, List

from app.background_jobs.executors import register_executor
from app.background_jobs.types.job_types import JobType
from app.convex_toolkit.api.artifacts_convex import get_artifact_by_id, update_artifact
from app.gmail_toolkit.reply_tracker import get_thread_replies
from app.utility.log_sanitizer import sanitize_user_id_for_log

logger = logging.getLogger(__name__)


@register_executor(JobType.EMAIL_REPLY_CHECK)
async def execute_email_reply_check(user_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    """
    Execute email reply checking job.
    
    Args:
        user_id: User identifier
        payload: {
            artifact_id: str  # Artifact ID containing email data
            thread_id: str  # Gmail thread ID to check for replies
        }
    
    Returns:
        Dict with check results
    """
    try:
        user_hash = sanitize_user_id_for_log(user_id)
        logger.info(f"[EXECUTOR:EMAIL_REPLY] Checking replies - user: {user_hash}")
        
        artifact_id = payload.get("artifact_id")
        thread_id = payload.get("thread_id")
        
        if not artifact_id:
            return {"success": False, "error": "No artifact_id provided"}
        
        if not thread_id:
            return {"success": False, "error": "No thread_id provided"}
        
        # Fetch artifact from Convex
        logger.debug(f"[EXECUTOR:EMAIL_REPLY] Fetching artifact {artifact_id}")
        artifact_result = await get_artifact_by_id(artifact_id, user_id)
        
        if not artifact_result.success or not artifact_result.data:
            logger.error(f"[EXECUTOR:EMAIL_REPLY] Failed to fetch artifact: {artifact_result.error}")
            return {
                "success": False,
                "error": f"Failed to fetch artifact: {artifact_result.error or 'Unknown error'}"
            }
        
        artifact = artifact_result.data
        
        # Verify artifact type
        if artifact.get("type") != "email":
            logger.error(f"[EXECUTOR:EMAIL_REPLY] Artifact {artifact_id} is not an email artifact (type: {artifact.get('type')})")
            return {
                "success": False,
                "error": f"Artifact is not an email artifact (type: {artifact.get('type')})"
            }
        
        # Extract email data
        email_data = artifact.get("data", {})
        
        # Get current replies count (or 0 if none)
        existing_replies: List[Dict[str, Any]] = email_data.get("replies", []) or []
        last_known_count = len(existing_replies)
        
        # Get user email for filtering (optional - helps filter out sent messages)
        # Try to get from Gmail account if available
        user_email = None  # We'll let reply_tracker handle filtering via labelIds
        
        # Fetch new replies from Gmail thread
        logger.info(f"[EXECUTOR:EMAIL_REPLY] Checking thread {thread_id} for new replies (last_known_count={last_known_count})")
        reply_result = await get_thread_replies(
            user_id=user_id,
            thread_id=thread_id,
            last_known_message_count=last_known_count,
            user_email=user_email
        )
        
        if not reply_result.get("success"):
            logger.error(f"[EXECUTOR:EMAIL_REPLY] Failed to fetch replies: {reply_result.get('error')}")
            return {
                "success": False,
                "error": reply_result.get("error", "Failed to fetch replies from Gmail")
            }
        
        new_replies = reply_result.get("replies", [])
        
        # Check if thread is stale (no replies for 7 days)
        # Get last reply timestamp or last send timestamp
        last_reply_timestamp = existing_replies[-1].get("timestamp") if existing_replies else None
        last_send_entry = email_data.get("sendHistory", [])[-1] if email_data.get("sendHistory") else None
        last_send_timestamp = last_send_entry.get("timestamp") if last_send_entry else None
        
        # Use most recent timestamp (reply or send)
        most_recent_timestamp = max(
            filter(None, [last_reply_timestamp, last_send_timestamp]),
            default=0
        )
        
        # Check if thread is stale (7 days = 604800000 ms)
        current_timestamp = int(time.time() * 1000)
        days_since_activity = (current_timestamp - most_recent_timestamp) / (1000 * 60 * 60 * 24)
        
        if days_since_activity > 7:
            logger.info(f"[EXECUTOR:EMAIL_REPLY] Thread {thread_id} is stale ({days_since_activity:.1f} days since activity), stopping checks")
            return {
                "success": True,
                "replies_found": 0,
                "message": "Thread stale, stopping checks",
                "stale": True
            }
        
        if not new_replies:
            # No new replies but thread is still active - reschedule check
            logger.info(f"[EXECUTOR:EMAIL_REPLY] No new replies found in thread {thread_id}, rescheduling check in 15 minutes")
            
            # Reschedule next check (15 minutes = 900 seconds)
            try:
                from app.background_jobs.delayed_job_scheduler import get_delayed_job_scheduler
                from app.background_jobs.types.job_types import JobType, JobPriority
                
                scheduler = get_delayed_job_scheduler()
                next_check_job_id = await scheduler.schedule_delayed_job(
                    job_type=JobType.EMAIL_REPLY_CHECK,
                    user_id=user_id,
                    payload={
                        "artifact_id": artifact_id,
                        "thread_id": thread_id
                    },
                    delay_seconds=900,  # 15 minutes
                    priority=JobPriority.NORMAL
                )
                
                if next_check_job_id:
                    logger.info(f"[EXECUTOR:EMAIL_REPLY] Rescheduled reply check job {next_check_job_id} for thread {thread_id}")
            except Exception as e:
                logger.warning(f"[EXECUTOR:EMAIL_REPLY] Failed to reschedule reply check (non-fatal): {str(e)}")
            
            return {
                "success": True,
                "replies_found": 0,
                "message": "No new replies, rescheduled next check"
            }
        
        # Append new replies to existing replies array
        updated_replies = existing_replies + new_replies
        
        # Update artifact with new replies
        logger.info(f"[EXECUTOR:EMAIL_REPLY] Found {len(new_replies)} new replies, updating artifact")
        update_result = await update_artifact(
            artifact_id=artifact_id,
            data={
                **email_data,
                "replies": updated_replies
            },
            updated_by=user_id,
            edit_source="system"
        )
        
        if not update_result.success:
            logger.error(f"[EXECUTOR:EMAIL_REPLY] Failed to update artifact with replies: {update_result.error}")
            return {
                "success": False,
                "error": f"Failed to update artifact: {update_result.error}",
                "replies_found": len(new_replies)  # Replies were found but not saved
            }
        
        logger.info(f"[EXECUTOR:EMAIL_REPLY] Successfully updated artifact with {len(new_replies)} new replies")
        
        # Reschedule next check (15 minutes) since we found replies (thread is active)
        try:
            from app.background_jobs.delayed_job_scheduler import get_delayed_job_scheduler
            from app.background_jobs.types.job_types import JobType, JobPriority
            
            scheduler = get_delayed_job_scheduler()
            next_check_job_id = await scheduler.schedule_delayed_job(
                job_type=JobType.EMAIL_REPLY_CHECK,
                user_id=user_id,
                payload={
                    "artifact_id": artifact_id,
                    "thread_id": thread_id
                },
                delay_seconds=900,  # 15 minutes
                priority=JobPriority.NORMAL
            )
            
            if next_check_job_id:
                logger.info(f"[EXECUTOR:EMAIL_REPLY] Rescheduled reply check job {next_check_job_id} for thread {thread_id}")
        except Exception as e:
            logger.warning(f"[EXECUTOR:EMAIL_REPLY] Failed to reschedule reply check (non-fatal): {str(e)}")
        
        return {
            "success": True,
            "replies_found": len(new_replies),
            "total_replies": len(updated_replies)
        }
        
    except Exception as e:
        logger.exception(f"[EXECUTOR:EMAIL_REPLY] Error checking replies: {str(e)}")
        return {
            "success": False,
            "error": str(e)
        }

