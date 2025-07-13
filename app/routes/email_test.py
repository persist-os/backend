import logging
from fastapi import APIRouter, Request, HTTPException, status
from pydantic import BaseModel, Field, EmailStr
from typing import Optional, List

from app.utility.email_sender import send_email, send_simple_email, send_html_email

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/test", tags=["Test"])

# Request Models
class TestEmailRequest(BaseModel):
    to: List[EmailStr] = Field(
        description="List of recipient email addresses"
    )
    subject: str = Field(
        description="Email subject line"
    )
    content: str = Field(
        description="Plain text content of the email"
    )
    html_content: Optional[str] = Field(
        default=None,
        description="Optional HTML version of the email content"
    )
    from_email: Optional[str] = Field(
        default="hello@heycontent.co",
        description="Sender email address"
    )

class SimpleTestEmailRequest(BaseModel):
    to: EmailStr = Field(
        description="Recipient email address"
    )
    subject: str = Field(
        description="Email subject line"
    )
    content: str = Field(
        description="Plain text content of the email"
    )
    from_email: Optional[str] = Field(
        default="hello@heycontent.co",
        description="Sender email address"
    )

# Response Models
class EmailResponse(BaseModel):
    success: bool
    message: str
    data: Optional[dict] = None
    error: Optional[str] = None

# Routes
@router.post("/send-email", response_model=EmailResponse)
async def send_test_email(
    request: TestEmailRequest,
    http_request: Request
):
    """
    Send a test email using Resend API.
    
    This endpoint allows manual testing of the email integration.
    Supports both plain text and HTML content.
    
    Required environment variable:
    - RESEND_API_KEY: Your Resend API key
    
    Example usage:
    ```
    POST /test/send-email
    {
        "to": ["test@example.com"],
        "subject": "Test Email",
        "content": "This is a test email from HeyContent!",
        "html_content": "<h1>Test Email</h1><p>This is a test email from HeyContent!</p>",
        "from_email": "hello@heycontent.co"
    }
    ```
    """
    try:
        logger.info(f"Sending test email to {len(request.to)} recipients: {request.subject}")
        
        # Convert EmailStr list to string list for the utility function
        to_emails = [str(email) for email in request.to]
        
        # Send the email
        result = await send_email(
            to=to_emails,
            subject=request.subject,
            content=request.content,
            from_email=request.from_email,
            html_content=request.html_content
        )
        
        if result["success"]:
            logger.info(f"Test email sent successfully to {to_emails}")
            return EmailResponse(
                success=True,
                message=result["message"],
                data=result.get("data")
            )
        else:
            logger.error(f"Failed to send test email: {result.get('message', 'Unknown error')}")
            return EmailResponse(
                success=False,
                message=result.get("message", "Failed to send email"),
                error=result.get("error")
            )
            
    except Exception as e:
        logger.error(f"Error in send_test_email endpoint: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Internal server error: {str(e)}"
        )

@router.post("/send-simple-email", response_model=EmailResponse)
async def send_simple_test_email(
    request: SimpleTestEmailRequest,
    http_request: Request
):
    """
    Send a simple test email to a single recipient.
    
    This is a simplified version of the send-email endpoint for testing
    with a single recipient and plain text content only.
    
    Example usage:
    ```
    POST /test/send-simple-email
    {
        "to": "test@example.com",
        "subject": "Simple Test Email",
        "content": "This is a simple test email from HeyContent!",
        "from_email": "hello@heycontent.co"
    }
    ```
    """
    try:
        logger.info(f"Sending simple test email to {request.to}: {request.subject}")
        
        # Send the email
        result = await send_simple_email(
            to=str(request.to),
            subject=request.subject,
            content=request.content,
            from_email=request.from_email
        )
        
        if result["success"]:
            logger.info(f"Simple test email sent successfully to {request.to}")
            return EmailResponse(
                success=True,
                message=result["message"],
                data=result.get("data")
            )
        else:
            logger.error(f"Failed to send simple test email: {result.get('message', 'Unknown error')}")
            return EmailResponse(
                success=False,
                message=result.get("message", "Failed to send email"),
                error=result.get("error")
            )
            
    except Exception as e:
        logger.error(f"Error in send_simple_test_email endpoint: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Internal server error: {str(e)}"
        )

@router.post("/send-html-email", response_model=EmailResponse)
async def send_html_test_email(
    request: TestEmailRequest,
    http_request: Request
):
    """
    Send an HTML test email with optional plain text fallback.
    
    This endpoint specifically sends HTML emails with proper fallback handling.
    
    Example usage:
    ```
    POST /test/send-html-email
    {
        "to": ["test@example.com"],
        "subject": "HTML Test Email",
        "content": "This is the plain text version.",
        "html_content": "<h1>HTML Test Email</h1><p>This is the <strong>HTML</strong> version!</p>",
        "from_email": "hello@heycontent.co"
    }
    ```
    """
    try:
        logger.info(f"Sending HTML test email to {len(request.to)} recipients: {request.subject}")
        
        # Convert EmailStr list to string list for the utility function
        to_emails = [str(email) for email in request.to]
        
        # Validate that HTML content is provided
        if not request.html_content:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="html_content is required for HTML email endpoint"
            )
        
        # Send the HTML email
        result = await send_html_email(
            to=to_emails,
            subject=request.subject,
            html_content=request.html_content,
            text_content=request.content,
            from_email=request.from_email
        )
        
        if result["success"]:
            logger.info(f"HTML test email sent successfully to {to_emails}")
            return EmailResponse(
                success=True,
                message=result["message"],
                data=result.get("data")
            )
        else:
            logger.error(f"Failed to send HTML test email: {result.get('message', 'Unknown error')}")
            return EmailResponse(
                success=False,
                message=result.get("message", "Failed to send email"),
                error=result.get("error")
            )
            
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error in send_html_test_email endpoint: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Internal server error: {str(e)}"
        )

@router.get("/email-config")
async def get_email_config():
    """
    Get the current email configuration status.
    
    Returns information about whether the email service is properly configured.
    """
    try:
        from app.config import RESEND_API_KEY
        
        is_configured = bool(RESEND_API_KEY)
        
        return {
            "success": True,
            "configured": is_configured,
            "default_from_email": "hello@heycontent.co",
            "message": "Email service is properly configured" if is_configured else "RESEND_API_KEY not configured"
        }
        
    except Exception as e:
        logger.error(f"Error getting email config: {e}")
        return {
            "success": False,
            "configured": False,
            "message": f"Error checking configuration: {str(e)}"
        } 