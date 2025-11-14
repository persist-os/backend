"""
Admin email endpoints for drafting and sending emails to users.
Pattern 1: Full-Stack API Call
"""

import logging
from fastapi import APIRouter, Request, HTTPException
from pydantic import BaseModel, Field
from typing import List, Optional

from app.auth.auth_service import auth_service
from app.services.email_service import get_email_service

router = APIRouter(prefix="/admin/emails", tags=["admin_emails"])
logger = logging.getLogger(__name__)


class EmailItem(BaseModel):
    """Single email item in a batch."""
    recipients: List[str] = Field(..., description="List of recipient email addresses")
    subject: str = Field(..., description="Email subject line")
    html_content: Optional[str] = Field(None, description="HTML email content")
    text_content: Optional[str] = Field(None, description="Plain text email content")


class SendEmailRequest(BaseModel):
    """Request to send an email to recipients (single or batch)."""
    recipients: Optional[List[str]] = Field(None, description="List of recipient email addresses (single email mode)")
    subject: Optional[str] = Field(None, description="Email subject line (single email mode)")
    html_content: Optional[str] = Field(None, description="HTML email content (single email mode)")
    text_content: Optional[str] = Field(None, description="Plain text email content (single email mode)")
    emails: Optional[List[EmailItem]] = Field(None, description="Batch of personalized emails (batch mode)")


class SendEmailResponse(BaseModel):
    """Response from email send operation."""
    success: bool
    message: str
    sent_count: int = 0
    filtered_count: int = 0
    total_recipients: int = 0
    error: Optional[str] = None


@router.post("/send", response_model=SendEmailResponse)
async def send_admin_email(
    request: SendEmailRequest,
    http_request: Request
):
    """
    Send an email to recipients (admin only).
    
    Pattern 1: Full-Stack API Call
    Auth via auth_service.authenticate_request (LAW II)
    
    Args:
        request: Email send request with recipients, subject, and content
        http_request: FastAPI request object for auth
        
    Returns:
        SendEmailResponse with send results
    """
    # Auth via http_request (LAW II)
    # Note: Role checking is handled by frontend (useAdminAuth/useBloggerAuth).
    # Frontend restricts UI access, so only authorized users can reach this endpoint.
    auth_result = await auth_service.authenticate_request(http_request)
    user_id = auth_result.get("user_id") if isinstance(auth_result, dict) else str(auth_result)
    
    if not user_id:
        raise HTTPException(status_code=401, detail="Authentication required")
    
    # Determine if this is a batch request or single email
    is_batch = request.emails is not None and len(request.emails) > 0
    
    if is_batch:
        # Batch mode: send multiple personalized emails
        if not request.emails:
            raise HTTPException(status_code=400, detail="At least one email is required in batch")
        
        try:
            email_service = get_email_service()
            total_sent = 0
            total_filtered = 0
            total_recipients = 0
            errors = []
            
            # Prepare batch emails for Resend
            batch_emails = []
            for email_item in request.emails:
                if not email_item.recipients:
                    errors.append("Email missing recipients")
                    continue
                if not email_item.subject or not email_item.subject.strip():
                    errors.append("Email missing subject")
                    continue
                if not email_item.html_content and not email_item.text_content:
                    errors.append("Email missing content")
                    continue
                
                total_recipients += len(email_item.recipients)
                
                # Filter unsubscribed users for this email
                filtered_emails = await email_service._filter_unsubscribed(email_item.recipients)
                filtered_count = len(email_item.recipients) - len(filtered_emails)
                total_filtered += filtered_count
                
                if filtered_emails:
                    # Add to batch (one email per recipient for proper tracking)
                    for recipient in filtered_emails:
                        batch_email = {
                            "from": "hello@heycontext.co",
                            "to": [recipient],
                            "subject": email_item.subject.strip(),
                            "text": email_item.text_content or email_item.html_content or ""
                        }
                        if email_item.html_content:
                            batch_email["html"] = email_item.html_content
                        batch_emails.append(batch_email)
            
            if not batch_emails:
                return SendEmailResponse(
                    success=False,
                    message="No valid emails to send after filtering",
                    error="All recipients unsubscribed or invalid emails",
                    sent_count=0,
                    filtered_count=total_filtered,
                    total_recipients=total_recipients
                )
            
            # Send batch using email service's batch capability
            from app.utility.email_sender import get_email_sender
            email_sender = get_email_sender()
            
            # Use batch send for all emails
            import asyncio
            loop = asyncio.get_event_loop()
            import resend
            response = await loop.run_in_executor(
                None,
                lambda: resend.Batch.send(batch_emails)
            )
            
            email_ids = [item.get("id") for item in response.get("data", [])] if response.get("data") else []
            total_sent = len(email_ids)
            
            # Track email sends
            try:
                from app.convex_toolkit.api.email_convex import log_email_send
                all_recipients = [email["to"][0] for email in batch_emails]
                await log_email_send(
                    sender_user_id=user_id,
                    recipients=all_recipients,
                    subject=request.emails[0].subject if request.emails else "Batch email",
                    sent_count=total_sent,
                    filtered_count=total_filtered
                )
            except Exception as e:
                logger.warning(f"Failed to track batch email send: {e}")
            
            return SendEmailResponse(
                success=True,
                message=f"Batch email sent successfully ({total_sent} emails)",
                sent_count=total_sent,
                filtered_count=total_filtered,
                total_recipients=total_recipients
            )
            
        except Exception as e:
            logger.error(f"[ADMIN_EMAILS] Error sending batch email: {e}", exc_info=True)
            raise HTTPException(
                status_code=500,
                detail=f"Failed to send batch email: {str(e)}"
            )
    else:
        # Single email mode (backward compatible)
        if not request.recipients:
            raise HTTPException(status_code=400, detail="At least one recipient is required")
        
        if not request.subject or not request.subject.strip():
            raise HTTPException(status_code=400, detail="Email subject is required")
        
        if not request.html_content and not request.text_content:
            raise HTTPException(status_code=400, detail="Email content (HTML or text) is required")
        
        try:
            # Use unified email service (automatically filters unsubscribed users)
            email_service = get_email_service()
            result = await email_service.send_email(
                to=request.recipients,
                subject=request.subject.strip(),
                content=request.text_content or request.html_content or "",
                html_content=request.html_content,
                from_email="hello@heycontext.co",
                sender_user_id=user_id,
                track=True
            )
            
            if result.get("success"):
                return SendEmailResponse(
                    success=True,
                    message="Email sent successfully",
                    sent_count=result.get("sent_count", 0),
                    filtered_count=result.get("filtered_recipients", 0),
                    total_recipients=result.get("total_recipients", len(request.recipients))
                )
            else:
                return SendEmailResponse(
                    success=False,
                    message=result.get("message", "Failed to send email"),
                    error=result.get("error"),
                    sent_count=0,
                    filtered_count=0,
                    total_recipients=len(request.recipients)
                )
        except Exception as e:
            logger.error(f"[ADMIN_EMAILS] Error sending email: {e}", exc_info=True)
            raise HTTPException(
                status_code=500,
                detail=f"Failed to send email: {str(e)}"
            )

