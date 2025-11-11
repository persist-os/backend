"""
Email Service

Dedicated service for sending emails from artifacts.
Keeps email logic separate from artifact update logic.
"""

import logging
import time
from typing import Dict, Any, List, Optional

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
        recipient_override: Optional[str] = None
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
            
            # Extract email data
            email_data = artifact.get("data", {})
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
            
            # Record send history
            timestamp = int(time.time() * 1000)  # Milliseconds timestamp
            send_history_entry = {
                "timestamp": timestamp,
                "to": to_email,
                "subject": subject,
                "status": "sent" if send_result.get("success") else "failed",
                "emailId": send_result.get("data", {}).get("id") if send_result.get("success") else None,
                "threadId": send_result.get("data", {}).get("thread_id") if send_result.get("success") else None,
                "error": send_result.get("error") if not send_result.get("success") else None,
                "scheduledAt": email_data.get("scheduledAt")  # Record if this was a scheduled send
            }
            
            # Get existing sendHistory or initialize empty array
            send_history: List[Dict[str, Any]] = email_data.get("sendHistory", []) or []
            send_history.append(send_history_entry)
            
            # Update artifact with send history (keep status as "draft" to allow multiple sends)
            logger.info(f"[EMAIL_SERVICE] Recording send in history (status remains draft for multiple sends)")
            update_result = await update_artifact(
                artifact_id=artifact_id,
                data={
                    **email_data,
                    "sendHistory": send_history
                    # Do NOT change status - keep as "draft" to allow resending
                },
                updated_by=user_id,
                edit_source="system"
            )
            
            if not update_result.success:
                logger.warning(f"[EMAIL_SERVICE] Email sent but failed to update artifact history: {update_result.error}")
                # Don't fail the operation - email was sent successfully
                return {
                    "success": True,
                    "email_sent": True,
                    "artifact_updated": False,
                    "warning": f"Email sent but artifact update failed: {update_result.error}",
                    "email_id": send_result.get("data", {}).get("id"),
                    "thread_id": send_result.get("data", {}).get("thread_id")
                }
            
            if not send_result.get("success"):
                logger.error(f"[EMAIL_SERVICE] Failed to send email: {send_result.get('error')}")
                return {
                    "success": False,
                    "error": send_result.get("error", "Failed to send email"),
                    "status_code": send_result.get("status_code", 500)
                }
            
            logger.info(f"[EMAIL_SERVICE] Email sent successfully and history recorded")
            return {
                "success": True,
                "email_sent": True,
                "artifact_updated": True,
                "email_id": send_result.get("data", {}).get("id"),
                "thread_id": send_result.get("data", {}).get("thread_id")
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

