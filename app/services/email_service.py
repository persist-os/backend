"""
Email Service

Dedicated service for sending emails from artifacts.
Keeps email logic separate from artifact update logic.
"""

import logging
import time
from typing import Dict, Any, List, Optional

from app.convex_toolkit.api.artifacts_convex import get_artifact_by_id
from app.convex_toolkit.api.actions_convex import create_action
from app.convex_toolkit.api.background_jobs_convex import create_job
from app.convex_toolkit.convex_response_handler import unwrap_convex_response
from app.services.unified_artifact_service import get_unified_artifact_service
from app.gmail_toolkit.email_sender import send_gmail_message
from app.gmail_toolkit.email_formatting import (
    validate_email_address,
    validate_and_prepare_email_body,
    validate_email_body_length
)
from app.models.gmail import EmailMessage
from app.utility.log_sanitizer import sanitize_user_id_for_log

logger = logging.getLogger(__name__)


class EmailService:
    """
    Service for sending emails from artifacts.
    
    Handles:
    - Fetching artifact data
    - Validating email fields
    - Sending via Gmail API
    - Recording send history
    """
    
    async def send_email_from_artifact(
        self,
        user_id: str,
        artifact_id: str,
        recipient_override: Optional[str] = None,
        form_data: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Send email from an artifact.
        
        Args:
            user_id: User identifier
            artifact_id: Artifact ID containing email data
            recipient_override: Optional recipient override (for mass sending)
        
        Returns:
            Dict with success, email_id, thread_id, error
        """
        try:
            user_hash = sanitize_user_id_for_log(user_id)
            logger.info(f"[EMAIL_SERVICE] Sending email from artifact - user: {user_hash}, artifact: {artifact_id}")
            
            # Fetch artifact from Convex
            logger.debug(f"[EMAIL_SERVICE] Fetching artifact {artifact_id}")
            artifact_result = await get_artifact_by_id(artifact_id, user_id)
            
            if not artifact_result.success or not artifact_result.data:
                logger.error(f"[EMAIL_SERVICE] Failed to fetch artifact: {artifact_result.error}")
                return {
                    "success": False,
                    "error": f"Failed to fetch artifact: {artifact_result.error or 'Unknown error'}"
                }
            
            artifact = artifact_result.data
            
            # Verify artifact type
            if artifact.get("type") != "email":
                logger.error(f"[EMAIL_SERVICE] Artifact {artifact_id} is not an email artifact (type: {artifact.get('type')})")
                return {
                    "success": False,
                    "error": f"Artifact is not an email artifact (type: {artifact.get('type')})"
                }
            
            # Extract email data - use form_data if provided (from frontend), otherwise use artifact data
            email_data = artifact.get("data", {})
            if form_data:
                # Use form data from frontend (most up-to-date)
                to_email = recipient_override or form_data.get("to") or email_data.get("to", "")
                subject = form_data.get("subject") or email_data.get("subject", "")
                body = form_data.get("body") or email_data.get("body", "")
            else:
                # Fallback to artifact data
                to_email = recipient_override or email_data.get("to", "")
                subject = email_data.get("subject", "")
                body = email_data.get("body", "")
            
            if not to_email or not subject or not body:
                logger.error(f"[EMAIL_SERVICE] Missing required email fields: to={bool(to_email)}, subject={bool(subject)}, body={bool(body)}")
                return {
                    "success": False,
                    "error": "Missing required email fields (to, subject, or body)"
                }
            
            # Validate email address
            is_valid_email, email_error = validate_email_address(to_email)
            if not is_valid_email:
                logger.error(f"[EMAIL_SERVICE] Invalid email address: {email_error}")
                return {
                    "success": False,
                    "error": email_error or "Invalid email address"
                }
            
            # Validate email body length (Gmail limit: 25MB)
            is_valid_length, length_error = validate_email_body_length(body)
            if not is_valid_length:
                logger.error(f"[EMAIL_SERVICE] Email body too large: {length_error}")
                return {
                    "success": False,
                    "error": length_error or "Email body exceeds size limit"
                }
            
            # Validate and prepare email body (sanitize HTML, detect format)
            is_html_flag = email_data.get("is_html")
            prepared_body, is_html_content, body_error = validate_and_prepare_email_body(body, is_html=is_html_flag)
            
            if body_error:
                logger.error(f"[EMAIL_SERVICE] Email body validation failed: {body_error}")
                return {
                    "success": False,
                    "error": body_error or "Email body validation failed"
                }
            
            # Log formatting detection
            if is_html_flag is None:
                logger.info(f"[EMAIL_SERVICE] Auto-detected email format: {'HTML' if is_html_content else 'Plain text'}")
            else:
                logger.debug(f"[EMAIL_SERVICE] Using explicit is_html flag: {is_html_flag}")
            
            # Create EmailMessage with validated and prepared content
            email_message = EmailMessage(
                to=to_email,
                subject=subject,
                body=prepared_body,
                is_html=is_html_content
            )
            
            # Send email via Gmail API
            logger.info(f"[EMAIL_SERVICE] Sending email to {to_email}, subject: {subject}")
            send_result = await send_gmail_message(user_id, email_message)
            
            # Update artifact form data (to, subject, body) - NO sendHistory update
            logger.info(f"[EMAIL_SERVICE] Updating artifact form data (actions table tracks send history)")
            
            # Prepare update data: form data only (NO sendHistory)
            update_data = {
                **email_data,  # Preserve existing fields
                "to": to_email,  # Use actual recipient sent
                "subject": subject,  # Use current subject
                "body": body,  # Use current body
                # Do NOT include sendHistory - actions table tracks this
                # Do NOT change status - keep as "draft" to allow resending
            }
            
            # Use unified_artifact_service for merge strategy support
            # CRITICAL: skip_version=True - sending email is not a content edit, don't create version
            unified_service = get_unified_artifact_service()
            update_result = await unified_service.update_artifact(
                artifact_id=artifact_id,
                data=update_data,
                updated_by=user_id,
                edit_source="user",  # User triggered the send action (Convex only accepts "widget" or "user")
                merge_strategy="merge",  # Use merge strategy to preserve existing data
                skip_version=True  # Don't create version for sends - only for content edits
            )
            
            # update_result is a Dict, not an object - use .get() instead of .success
            if not update_result.get("success"):
                error_msg = update_result.get("error", "Unknown error")
                logger.error(f"[EMAIL_SERVICE] Email sent but failed to update artifact: {error_msg}")
                # Still create action even if artifact update fails
            else:
                logger.info(f"[EMAIL_SERVICE] Artifact form data updated successfully")
            
            # Create action in actions table (replaces sendHistory array update)
            timestamp = int(time.time() * 1000)  # Milliseconds timestamp
            action_status = "completed" if send_result.get("success") else "failed"
            action_data = {
                "to": to_email,
                "subject": subject,
                "emailId": send_result.get("data", {}).get("id") if send_result.get("success") else None,
                "threadId": send_result.get("data", {}).get("thread_id") if send_result.get("success") else None,
            }
            
            if not send_result.get("success"):
                action_data["error"] = send_result.get("error")
            
            # Get project_id from artifact if available
            project_id = email_data.get("projectId") or artifact.get("projectId")
            
            # Only include metadata if we have actual values (don't send null)
            action_metadata = None  # No metadata for email sends (duration not tracked)
            
            action_result = await create_action(
                user_id=user_id,
                action_type="artifact_email_send",
                status=action_status,
                action_data=action_data,
                artifact_id=artifact_id,
                project_id=project_id,
                scheduled_at=email_data.get("scheduledAt"),  # Record if this was a scheduled send
                metadata=action_metadata  # None - don't send empty metadata with null values
            )
            
            if not action_result.success:
                logger.warning(f"[EMAIL_SERVICE] Email sent but failed to create action: {action_result.error}")
                # Don't fail the email send if action creation fails (non-critical)
            else:
                logger.info(f"[EMAIL_SERVICE] Action created successfully: {action_result.data}")
            
            if not send_result.get("success"):
                logger.error(f"[EMAIL_SERVICE] Failed to send email: {send_result.get('error')}")
                return {
                    "success": False,
                    "error": send_result.get("error", "Failed to send email"),
                    "status_code": send_result.get("status_code", 500)
                }
            
            # Extract thread_id for return value (reply check disabled)
            thread_id = send_result.get("data", {}).get("thread_id") if send_result.get("success") else None
            
            # REPLY CHECK TEMPORARILY DISABLED - Commented out for merge
            # Schedule reply checking job (Phase 4: Periodic Reply Checking)
            # FIX: Create Convex job first to get job_id, then use it for scheduler
            # if thread_id:
            #     try:
            #         from app.background_jobs.delayed_job_scheduler import get_delayed_job_scheduler
            #         from app.background_jobs.types.job_types import JobType, JobPriority
            #         
            #         # Create Convex job record first to get job_id
            #         job_response = await create_job(
            #             user_id=user_id,
            #             job_type=JobType.EMAIL_REPLY_CHECK.value,
            #             payload={
            #                 "artifact_id": artifact_id,
            #                 "thread_id": thread_id
            #             },
            #             priority=JobPriority.NORMAL.value
            #         )
            #         
            #         job_result = unwrap_convex_response(job_response, context="create_reply_check_job")
            #         if not job_result.success or not job_result.data:
            #             logger.warning(f"[EMAIL_SERVICE] Failed to create Convex job for reply check (non-fatal)")
            #         else:
            #             job_id = job_result.data.get("jobId") if isinstance(job_result.data, dict) else job_result.data
            #             
            #             # Now schedule delayed job with job_id
            #             scheduler = get_delayed_job_scheduler()
            #             reply_check_job_id = await scheduler.schedule_delayed_job(
            #                 job_type=JobType.EMAIL_REPLY_CHECK,
            #                 user_id=user_id,
            #                 payload={
            #                     "artifact_id": artifact_id,
            #                     "thread_id": thread_id
            #                 },
            #                 delay_seconds=300,  # First check after 5 minutes
            #                 priority=JobPriority.NORMAL,
            #                 job_id=job_id  # Use Convex job ID
            #             )
            #             
            #             if reply_check_job_id:
            #                 logger.info(f"[EMAIL_SERVICE] Scheduled reply check job {reply_check_job_id} for thread {thread_id}")
            #             else:
            #                 logger.warning(f"[EMAIL_SERVICE] Failed to schedule reply check job (non-fatal)")
            #     except Exception as e:
            #         logger.warning(f"[EMAIL_SERVICE] Error scheduling reply check job (non-fatal): {str(e)}")
            #         # Don't fail the email send if reply check scheduling fails
            
            logger.info(f"[EMAIL_SERVICE] Email sent successfully and action created")
            return {
                "success": True,
                "email_sent": True,
                "artifact_updated": update_result.get("success", False),
                "action_created": action_result.success,
                "email_id": send_result.get("data", {}).get("id"),
                "thread_id": thread_id
            }
            
        except Exception as e:
            logger.exception(f"[EMAIL_SERVICE] Error sending email: {str(e)}")
            return {
                "success": False,
                "error": str(e)
            }


# Singleton instance
_email_service: Optional[EmailService] = None

def get_email_service() -> EmailService:
    """Get singleton email service instance."""
    global _email_service
    if _email_service is None:
        _email_service = EmailService()
    return _email_service

