"""
Email toolkit functions for Convex integration.
Pattern 6: Toolkit Usage - Mirror Convex HTTP paths exactly.
"""

from typing import Dict, Any, Optional, List
from .base import call_convex_api, format_api_response
from app.convex_toolkit.convex_response_handler import unwrap_convex_response
import logging

logger = logging.getLogger(__name__)


async def log_email_send(
    sender_user_id: Optional[str] = None,
    recipients: List[str] = None,
    subject: str = "",
    sent_count: int = 0,
    filtered_count: int = 0
) -> Dict[str, Any]:
    """
    Log an email send to Convex for tracking.
    
    Args:
        sender_user_id: Optional user ID of sender
        recipients: List of recipient email addresses
        subject: Email subject line
        sent_count: Number of emails sent
        filtered_count: Number of emails filtered (unsubscribed)
        
    Returns:
        Dict with operation result
    """
    if recipients is None:
        recipients = []
    
    try:
        args = {
            "senderUserId": sender_user_id,
            "recipients": recipients,
            "subject": subject,
            "sentCount": sent_count,
            "filteredCount": filtered_count,
        }
        
        # Pattern 2: Backend-to-Convex Bridge - Mirror HTTP path exactly
        response = await call_convex_api(
            path="api/mutation/logEmailSend",
            method="POST",
            args=args
        )
        
        return unwrap_convex_response(response, context="log_email_send")
        
    except Exception as e:
        logger.error(f"Failed to log email send: {e}")
        return format_api_response(False, error=f"Failed to log email send: {str(e)}")


async def get_email_history(limit: Optional[int] = None) -> Dict[str, Any]:
    """
    Get email send history from Convex.
    
    Args:
        limit: Optional limit on number of results
        
    Returns:
        Dict with email history
    """
    try:
        args = {}
        if limit is not None:
            args["limit"] = limit
        
        # Pattern 2: Backend-to-Convex Bridge - Mirror HTTP path exactly
        response = await call_convex_api(
            path="api/query/getEmailHistory",
            method="POST",
            args=args
        )
        
        return unwrap_convex_response(response, context="get_email_history")
        
    except Exception as e:
        logger.error(f"Failed to get email history: {e}")
        return format_api_response(False, error=f"Failed to get email history: {str(e)}")


async def get_email_stats() -> Dict[str, Any]:
    """
    Get email statistics from Convex.
    
    Returns:
        Dict with email statistics
    """
    try:
        # Pattern 2: Backend-to-Convex Bridge - Mirror HTTP path exactly
        response = await call_convex_api(
            path="api/query/getEmailStats",
            method="POST",
            args={}
        )
        
        return unwrap_convex_response(response, context="get_email_stats")
        
    except Exception as e:
        logger.error(f"Failed to get email stats: {e}")
        return format_api_response(False, error=f"Failed to get email stats: {str(e)}")

