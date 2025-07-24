"""
Gmail email sending utilities.

Provides functions for sending emails through the Gmail API with proper
authentication and error handling.
"""

import base64
import logging
from typing import Dict, Any, Optional
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from pydantic import BaseModel

from app.utility.gmail_auth import get_credentials_from_tokens, build_gmail_service
from .token_handler import get_validated_gmail_tokens

logger = logging.getLogger(__name__)


class EmailMessage(BaseModel):
    """Email message data model."""
    to: str
    subject: str
    body: str
    is_html: bool = False


class EmailResponse(BaseModel):
    """Email sending response model."""
    id: str
    thread_id: str
    label_ids: list[str]


def create_mime_message(message: EmailMessage) -> MIMEMultipart:
    """
    Create a MIME message from email data.
    
    Args:
        message: Email message data
        
    Returns:
        MIMEMultipart message object
    """
    mime_message = MIMEMultipart()
    mime_message['to'] = message.to
    mime_message['subject'] = message.subject
    
    # Add body content
    if message.is_html:
        mime_message.attach(MIMEText(message.body, 'html'))
    else:
        mime_message.attach(MIMEText(message.body, 'plain'))
    
    return mime_message


def encode_message(mime_message: MIMEMultipart) -> str:
    """
    Encode MIME message for Gmail API.
    
    Args:
        mime_message: MIME message object
        
    Returns:
        Base64 encoded message string
    """
    return base64.urlsafe_b64encode(mime_message.as_bytes()).decode()


async def send_gmail_message(user_id: str, message: EmailMessage) -> Dict[str, Any]:
    """
    Send an email using Gmail API.
    
    Args:
        user_id: The user's ID
        message: Email message data
        
    Returns:
        Dictionary with success status and email details or error information
    """
    logger.info(f"Sending email from user_id={user_id} to {message.to}, subject: {message.subject}")
    
    try:
        # Get and validate tokens
        normalized_tokens, error_msg = await get_validated_gmail_tokens(user_id)
        if error_msg:
            logger.error(f"Token validation failed for user_id={user_id}: {error_msg}")
            return {
                "success": False,
                "error": error_msg,
                "status_code": 401
            }
        
        # Create credentials from tokens
        logger.info(f"Creating credentials from tokens for user_id={user_id}")
        credentials = get_credentials_from_tokens(
            access_token=normalized_tokens['access_token'],
            refresh_token=normalized_tokens['refresh_token']
        )
        
        # Build Gmail service
        logger.info(f"Building Gmail service for user_id={user_id}")
        service = build_gmail_service(credentials)
        
        # Create and encode message
        logger.info(f"Creating email message: to={message.to}, subject={message.subject}, is_html={message.is_html}")
        mime_message = create_mime_message(message)
        
        logger.info("Encoding email message")
        raw_message = encode_message(mime_message)
        
        # Send message via Gmail API
        logger.info("Sending email via Gmail API")
        sent_message = service.users().messages().send(
            userId='me',
            body={'raw': raw_message}
        ).execute()
        
        logger.info(f"Email sent successfully: message_id={sent_message['id']}, thread_id={sent_message['threadId']}")
        
        return {
            "success": True,
            "data": EmailResponse(
                id=sent_message['id'],
                thread_id=sent_message['threadId'],
                label_ids=sent_message['labelIds']
            ).dict()
        }
        
    except Exception as e:
        logger.exception(f"Error sending email for user_id={user_id}: {str(e)}")
        return {
            "success": False,
            "error": str(e),
            "status_code": 500
        }


async def send_gmail_reply(
    user_id: str, 
    message: EmailMessage, 
    thread_id: str,
    in_reply_to: Optional[str] = None
) -> Dict[str, Any]:
    """
    Send a reply email to an existing Gmail thread.
    
    Args:
        user_id: The user's ID
        message: Email message data
        thread_id: ID of the thread to reply to
        in_reply_to: Message ID being replied to (optional)
        
    Returns:
        Dictionary with success status and email details or error information
    """
    logger.info(f"Sending reply from user_id={user_id} to thread {thread_id}")
    
    try:
        # Get and validate tokens
        normalized_tokens, error_msg = await get_validated_gmail_tokens(user_id)
        if error_msg:
            logger.error(f"Token validation failed for user_id={user_id}: {error_msg}")
            return {
                "success": False,
                "error": error_msg,
                "status_code": 401
            }
        
        # Create credentials from tokens
        credentials = get_credentials_from_tokens(
            access_token=normalized_tokens['access_token'],
            refresh_token=normalized_tokens['refresh_token']
        )
        
        # Build Gmail service
        service = build_gmail_service(credentials)
        
        # Create message with reply headers
        mime_message = create_mime_message(message)
        mime_message['threadId'] = thread_id
        
        if in_reply_to:
            mime_message['In-Reply-To'] = in_reply_to
            mime_message['References'] = in_reply_to
        
        # Encode and send
        raw_message = encode_message(mime_message)
        
        sent_message = service.users().messages().send(
            userId='me',
            body={
                'raw': raw_message,
                'threadId': thread_id
            }
        ).execute()
        
        logger.info(f"Reply sent successfully: message_id={sent_message['id']}, thread_id={sent_message['threadId']}")
        
        return {
            "success": True,
            "data": EmailResponse(
                id=sent_message['id'],
                thread_id=sent_message['threadId'],
                label_ids=sent_message['labelIds']
            ).dict()
        }
        
    except Exception as e:
        logger.exception(f"Error sending reply for user_id={user_id}: {str(e)}")
        return {
            "success": False,
            "error": str(e),
            "status_code": 500
        } 