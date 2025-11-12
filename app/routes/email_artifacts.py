"""
Email Artifact Routes

Dedicated routes for sending emails from artifacts.
Keeps email logic separate from artifact update logic.
"""

from fastapi import APIRouter, HTTPException, Request, status
from pydantic import BaseModel
from typing import Optional
import logging

from app.services.email_service import get_email_service

router = APIRouter(prefix="/api/v1/emails", tags=["Email Artifacts"])

logger = logging.getLogger(__name__)


def get_user_id(request: Request) -> str:
    """Extract user ID from request state with proper error handling."""
    user_id = getattr(request.state, "user_id", None)
    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, 
            detail="User ID not found in request state (authentication failed)"
        )
    return user_id


class SendArtifactEmailRequest(BaseModel):
    """Request to send email from artifact."""
    artifact_id: str
    recipient_override: Optional[str] = None  # Optional: Override recipient (for mass sending)
    to: Optional[str] = None  # Optional: Current form data (to field)
    subject: Optional[str] = None  # Optional: Current form data (subject field)
    body: Optional[str] = None  # Optional: Current form data (body field)


class SendArtifactEmailResponse(BaseModel):
    """Response from sending email from artifact."""
    success: bool
    email_sent: bool
    artifact_updated: bool
    email_id: Optional[str] = None
    thread_id: Optional[str] = None
    error: Optional[str] = None
    warning: Optional[str] = None


@router.post("/send-artifact", response_model=SendArtifactEmailResponse)
async def send_email_from_artifact(
    request_body: SendArtifactEmailRequest,
    request: Request
):
    """
    Send email from an artifact.
    
    This endpoint:
    1. Fetches the artifact from Convex
    2. Validates email fields
    3. Sends email via Gmail API
    4. Records send history in artifact
    5. Returns send result
    
    Keeps email logic separate from artifact update logic.
    """
    user_id = get_user_id(request)
    logger.info(f"Sending email from artifact {request_body.artifact_id} for user_id={user_id}")
    
    try:
        email_service = get_email_service()
        result = await email_service.send_email_from_artifact(
            user_id=user_id,
            artifact_id=request_body.artifact_id,
            recipient_override=request_body.recipient_override,
            form_data={
                "to": request_body.to,
                "subject": request_body.subject,
                "body": request_body.body
            } if any([request_body.to, request_body.subject, request_body.body]) else None
        )
        
        if result.get("success"):
            return SendArtifactEmailResponse(
                success=True,
                email_sent=result.get("email_sent", True),
                artifact_updated=result.get("artifact_updated", True),
                email_id=result.get("email_id"),
                thread_id=result.get("thread_id"),
                warning=result.get("warning")
            )
        else:
            status_code = result.get("status_code", 500)
            raise HTTPException(
                status_code=status_code,
                detail=result.get("error", "Failed to send email")
            )
            
    except HTTPException:
        raise
    except Exception as e:
        logger.exception(f"Unexpected error sending email from artifact: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

