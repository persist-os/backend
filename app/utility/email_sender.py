import logging
from typing import Optional, Dict, Any, List
import asyncio
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart

import resend
from app.config import RESEND_API_KEY

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)

# Default sender email
DEFAULT_FROM_EMAIL = "hello@heycontext.co"

class EmailSender:
    """
    Email sender utility using Resend API.
    Handles both plain text and HTML email sending with proper error handling.
    """
    
    def __init__(self, api_key: Optional[str] = None):
        """
        Initialize the email sender with Resend API key.
        
        Args:
            api_key: Optional API key override. Uses RESEND_API_KEY from config if not provided.
        """
        self.api_key = api_key or RESEND_API_KEY
        if not self.api_key:
            raise ValueError("RESEND_API_KEY is required but not configured")
        
        # Initialize Resend client
        resend.api_key = self.api_key
        logger.info("Email sender initialized with Resend API")
    
    async def send_email(
        self,
        to: List[str],
        subject: str,
        content: str,
        from_email: str = DEFAULT_FROM_EMAIL,
        html_content: Optional[str] = None,
        reply_to: Optional[str] = None,
        cc: Optional[List[str]] = None,
        bcc: Optional[List[str]] = None
    ) -> Dict[str, Any]:
        """
        Send an email using Resend API.
        
        Args:
            to: List of recipient email addresses
            subject: Email subject line
            content: Plain text content of the email
            from_email: Sender email address (defaults to hello@heycontext.co)
            html_content: Optional HTML version of the email content
            reply_to: Optional reply-to email address
            cc: Optional list of CC recipients
            bcc: Optional list of BCC recipients
            
        Returns:
            Dict containing success status and response data or error message
        """
        try:
            # Validate inputs
            if not to or not isinstance(to, list):
                raise ValueError("'to' must be a non-empty list of email addresses")
            
            if not subject or not isinstance(subject, str):
                raise ValueError("'subject' must be a non-empty string")
            
            if not content or not isinstance(content, str):
                raise ValueError("'content' must be a non-empty string")
            
            # Prepare email parameters
            email_params = {
                "from": from_email,
                "to": to,
                "subject": subject,
                "text": content
            }
            
            # Add optional parameters
            if html_content:
                email_params["html"] = html_content
            
            if reply_to:
                email_params["reply_to"] = reply_to
            
            if cc:
                email_params["cc"] = cc
            
            if bcc:
                email_params["bcc"] = bcc
            
            logger.info(f"Sending email to {len(to)} recipients: {subject}")
            logger.debug(f"Email params: {email_params}")
            
            # Use batch send if multiple recipients (more efficient and avoids rate limits)
            if len(to) > 1:
                # Prepare batch emails (one per recipient for proper tracking)
                batch_emails = []
                for recipient in to:
                    batch_email = {
                        "from": from_email,
                        "to": [recipient],  # Single recipient per email in batch
                        "subject": subject,
                        "text": content
                    }
                    if html_content:
                        batch_email["html"] = html_content
                    if reply_to:
                        batch_email["reply_to"] = reply_to
                    if cc:
                        batch_email["cc"] = cc
                    if bcc:
                        batch_email["bcc"] = bcc
                    batch_emails.append(batch_email)
                
                # Send batch using Resend (run in thread since resend is synchronous)
                loop = asyncio.get_event_loop()
                response = await loop.run_in_executor(
                    None,
                    lambda: resend.Batch.send(batch_emails)
                )
                
                # Batch response has data array with IDs
                email_ids = [item.get("id") for item in response.get("data", [])] if response.get("data") else []
                logger.info(f"Batch email sent successfully. {len(email_ids)} emails sent. IDs: {email_ids}")
                
                return {
                    "success": True,
                    "message": "Batch email sent successfully",
                    "data": {
                        "ids": email_ids,
                        "recipients": to,
                        "subject": subject,
                        "from": from_email
                    }
                }
            else:
                # Single recipient - use regular send
                loop = asyncio.get_event_loop()
                response = await loop.run_in_executor(
                    None,
                    lambda: resend.Emails.send(email_params)
                )
                
                logger.info(f"Email sent successfully. ID: {response.get('id', 'unknown')}")
                
                return {
                    "success": True,
                    "message": "Email sent successfully",
                    "data": {
                        "id": response.get("id"),
                        "recipients": to,
                        "subject": subject,
                        "from": from_email
                    }
                }
            
        except ValueError as ve:
            logger.error(f"Email validation error: {ve}")
            return {
                "success": False,
                "error": "Validation error",
                "message": str(ve)
            }
        
        except Exception as e:
            logger.error(f"Failed to send email: {e}")
            return {
                "success": False,
                "error": "Email sending failed",
                "message": str(e)
            }
    
    async def send_simple_email(
        self,
        to: str,
        subject: str,
        content: str,
        from_email: str = DEFAULT_FROM_EMAIL
    ) -> Dict[str, Any]:
        """
        Send a simple email to a single recipient.
        
        Args:
            to: Recipient email address
            subject: Email subject line
            content: Plain text content of the email
            from_email: Sender email address (defaults to hello@heycontext.co)
            
        Returns:
            Dict containing success status and response data or error message
        """
        return await self.send_email(
            to=[to],
            subject=subject,
            content=content,
            from_email=from_email
        )
    
    async def send_html_email(
        self,
        to: List[str],
        subject: str,
        html_content: str,
        text_content: Optional[str] = None,
        from_email: str = DEFAULT_FROM_EMAIL
    ) -> Dict[str, Any]:
        """
        Send an HTML email with optional plain text fallback.
        
        Args:
            to: List of recipient email addresses
            subject: Email subject line
            html_content: HTML content of the email
            text_content: Optional plain text fallback content
            from_email: Sender email address (defaults to hello@heycontext.co)
            
        Returns:
            Dict containing success status and response data or error message
        """
        # If no text content provided, use a basic fallback
        if not text_content:
            text_content = "This email contains HTML content. Please use an email client that supports HTML."
        
        return await self.send_email(
            to=to,
            subject=subject,
            content=text_content,
            html_content=html_content,
            from_email=from_email
        )

# Global email sender instance
_email_sender: Optional[EmailSender] = None

def get_email_sender() -> EmailSender:
    """
    Get the global email sender instance.
    Creates a new instance if one doesn't exist.
    
    Returns:
        EmailSender: The global email sender instance
    """
    global _email_sender
    if _email_sender is None:
        _email_sender = EmailSender()
    return _email_sender

# Convenience functions for common use cases
async def send_email(
    to: List[str],
    subject: str,
    content: str,
    from_email: str = DEFAULT_FROM_EMAIL,
    html_content: Optional[str] = None
) -> Dict[str, Any]:
    """
    Convenience function to send an email using the global email sender.
    
    Args:
        to: List of recipient email addresses
        subject: Email subject line
        content: Plain text content of the email
        from_email: Sender email address (defaults to hello@heycontext.co)
        html_content: Optional HTML version of the email content
        
    Returns:
        Dict containing success status and response data or error message
    """
    sender = get_email_sender()
    return await sender.send_email(
        to=to,
        subject=subject,
        content=content,
        from_email=from_email,
        html_content=html_content
    )

async def send_simple_email(
    to: str,
    subject: str,
    content: str,
    from_email: str = DEFAULT_FROM_EMAIL
) -> Dict[str, Any]:
    """
    Convenience function to send a simple email to a single recipient.
    
    Args:
        to: Recipient email address
        subject: Email subject line
        content: Plain text content of the email
        from_email: Sender email address (defaults to hello@heycontext.co)
        
    Returns:
        Dict containing success status and response data or error message
    """
    sender = get_email_sender()
    return await sender.send_simple_email(
        to=to,
        subject=subject,
        content=content,
        from_email=from_email
    )

async def send_html_email(
    to: List[str],
    subject: str,
    html_content: str,
    text_content: Optional[str] = None,
    from_email: str = DEFAULT_FROM_EMAIL
) -> Dict[str, Any]:
    """
    Convenience function to send an HTML email.
    
    Args:
        to: List of recipient email addresses
        subject: Email subject line
        html_content: HTML content of the email
        text_content: Optional plain text fallback content
        from_email: Sender email address (defaults to hello@heycontext.co)
        
    Returns:
        Dict containing success status and response data or error message
    """
    sender = get_email_sender()
    return await sender.send_html_email(
        to=to,
        subject=subject,
        html_content=html_content,
        text_content=text_content,
        from_email=from_email
    ) 