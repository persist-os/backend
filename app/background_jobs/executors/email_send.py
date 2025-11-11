"""
Email Send Executor

Sends email artifacts via Gmail API when status changes to "sent" or scheduled time arrives.
"""

import logging
from typing import Dict, Any

from app.background_jobs.executors import register_executor
from app.background_jobs.types.job_types import JobType
from app.convex_toolkit.api.artifacts_convex import get_artifact_by_id, update_artifact
from app.gmail_toolkit.email_sender import send_gmail_message
from app.gmail_toolkit.email_formatting import (
    validate_email_address,
    validate_and_prepare_email_body,
    validate_email_body_length
)
from app.models.gmail import EmailMessage
from app.utility.log_sanitizer import sanitize_user_id_for_log

logger = logging.getLogger(__name__)


@register_executor(JobType.EMAIL_SEND)
async def execute_email_send(user_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    """
    Execute email sending job.
    
    Args:
        user_id: User identifier
        payload: {
            artifact_id: str  # Artifact ID containing email data
            recipient?: str  # Optional: Override recipient (for mass sending)
        }
    
    Returns:
        Dict with send results
    """
    try:
        user_hash = sanitize_user_id_for_log(user_id)
        logger.info(f"[EXECUTOR:EMAIL] Sending email - user: {user_hash}")
        
        artifact_id = payload.get("artifact_id")
        recipient_override = payload.get("recipient")  # For mass sending
        
        if not artifact_id:
            return {"success": False, "error": "No artifact_id provided"}
        
        # Fetch artifact from Convex
        logger.debug(f"[EXECUTOR:EMAIL] Fetching artifact {artifact_id}")
        artifact_result = await get_artifact_by_id(artifact_id)
        
        if not artifact_result.success or not artifact_result.data:
            logger.error(f"[EXECUTOR:EMAIL] Failed to fetch artifact: {artifact_result.error}")
            return {
                "success": False,
                "error": f"Failed to fetch artifact: {artifact_result.error or 'Unknown error'}"
            }
        
        artifact = artifact_result.data
        
        # Verify artifact type
        if artifact.get("type") != "email":
            logger.error(f"[EXECUTOR:EMAIL] Artifact {artifact_id} is not an email artifact (type: {artifact.get('type')})")
            return {
                "success": False,
                "error": f"Artifact is not an email artifact (type: {artifact.get('type')})"
            }
        
        # Extract email data
        email_data = artifact.get("data", {})
        to_email = recipient_override or email_data.get("to", "")
        subject = email_data.get("subject", "")
        body = email_data.get("body", "")
        
        if not to_email or not subject or not body:
            logger.error(f"[EXECUTOR:EMAIL] Missing required email fields: to={bool(to_email)}, subject={bool(subject)}, body={bool(body)}")
            return {
                "success": False,
                "error": "Missing required email fields (to, subject, or body)"
            }
        
        # Validate email address
        is_valid_email, email_error = validate_email_address(to_email)
        if not is_valid_email:
            logger.error(f"[EXECUTOR:EMAIL] Invalid email address: {email_error}")
            return {
                "success": False,
                "error": email_error or "Invalid email address"
            }
        
        # Validate email body length (Gmail limit: 25MB)
        is_valid_length, length_error = validate_email_body_length(body)
        if not is_valid_length:
            logger.error(f"[EXECUTOR:EMAIL] Email body too large: {length_error}")
            return {
                "success": False,
                "error": length_error or "Email body exceeds size limit"
            }
        
        # Validate and prepare email body (sanitize HTML, detect format)
        # Read is_html flag from artifact if available, otherwise auto-detect
        is_html_flag = email_data.get("is_html")
        prepared_body, is_html_content, body_error = validate_and_prepare_email_body(body, is_html=is_html_flag)
        
        if body_error:
            logger.error(f"[EXECUTOR:EMAIL] Email body validation failed: {body_error}")
            return {
                "success": False,
                "error": body_error or "Email body validation failed"
            }
        
        # Log formatting detection
        if is_html_flag is None:
            logger.info(f"[EXECUTOR:EMAIL] Auto-detected email format: {'HTML' if is_html_content else 'Plain text'}")
        else:
            logger.debug(f"[EXECUTOR:EMAIL] Using explicit is_html flag: {is_html_flag}")
        
        # Create EmailMessage with validated and prepared content
        email_message = EmailMessage(
            to=to_email,
            subject=subject,
            body=prepared_body,
            is_html=is_html_content
        )
        
        # Send email via Gmail API
        logger.info(f"[EXECUTOR:EMAIL] Sending email to {to_email}, subject: {subject}")
        send_result = await send_gmail_message(user_id, email_message)
        
        if not send_result.get("success"):
            logger.error(f"[EXECUTOR:EMAIL] Failed to send email: {send_result.get('error')}")
            return {
                "success": False,
                "error": send_result.get("error", "Failed to send email"),
                "status_code": send_result.get("status_code", 500)
            }
        
        # Update artifact status to "sent" in Convex
        logger.info(f"[EXECUTOR:EMAIL] Updating artifact status to 'sent'")
        update_result = await update_artifact(
            artifact_id=artifact_id,
            data={
                **email_data,
                "status": "sent"
            },
            updated_by=user_id,
            edit_source="system"
        )
        
        if not update_result.success:
            logger.warning(f"[EXECUTOR:EMAIL] Email sent but failed to update artifact status: {update_result.error}")
            # Don't fail the job - email was sent successfully
            return {
                "success": True,
                "email_sent": True,
                "artifact_updated": False,
                "warning": f"Email sent but artifact update failed: {update_result.error}",
                "email_id": send_result.get("data", {}).get("id")
            }
        
        logger.info(f"[EXECUTOR:EMAIL] Email sent successfully and artifact updated")
        return {
            "success": True,
            "email_sent": True,
            "artifact_updated": True,
            "email_id": send_result.get("data", {}).get("id"),
            "thread_id": send_result.get("data", {}).get("thread_id")
        }
        
    except Exception as e:
        logger.exception(f"[EXECUTOR:EMAIL] Error sending email: {str(e)}")
        return {
            "success": False,
            "error": str(e)
        }

