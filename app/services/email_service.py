"""
Unified Email Service for HeyContent.
Central email sending service with automatic unsubscribe filtering,
batch sending with rate limiting, and email tracking.
"""

import logging
import asyncio
from typing import Dict, Any, List, Optional
from datetime import datetime

from app.utility.email_sender import send_email, get_email_sender
from app.convex_toolkit.api.users import get_user_by_email, list_users
from app.convex_toolkit.api.email_convex import log_email_send

logger = logging.getLogger(__name__)

# Rate limiting constants
MAX_CONCURRENT_SENDS = 10  # Maximum concurrent email sends
RATE_LIMIT_DELAY = 0.1  # Delay between batches (seconds)

class EmailService:
    """
    Unified email service with automatic unsubscribe filtering,
    batch sending with rate limiting, and email tracking.
    """
    
    def __init__(self):
        self._send_lock = asyncio.Lock()  # Pattern 4: Thread safety
        self._email_sender = get_email_sender()
        logger.info("EmailService initialized")
    
    async def _check_unsubscribed(self, email: str) -> bool:
        """
        Check if a user has unsubscribed from emails.
        
        Args:
            email: User's email address
        
        Returns:
            True if user has unsubscribed, False otherwise
        """
        try:
            user_data = await get_user_by_email(email)
            if user_data and user_data.get("success") and user_data.get("data"):
                return user_data["data"].get("emailUnsubscribed", False)
            return False
        except Exception as e:
            logger.warning(f"Error checking unsubscribe status for {email}: {e}")
            # Default to allowing email if check fails (fail open)
            return False
    
    async def _filter_unsubscribed(self, emails: List[str]) -> List[str]:
        """
        Filter out unsubscribed users from email list.
        
        Args:
            emails: List of email addresses
            
        Returns:
            List of email addresses that have not unsubscribed
        """
        if not emails:
            return []
        
        # Check unsubscribe status for all emails in parallel
        tasks = [self._check_unsubscribed(email) for email in emails]
        unsubscribed_flags = await asyncio.gather(*tasks, return_exceptions=True)
        
        # Filter out unsubscribed emails
        filtered_emails = []
        for email, is_unsubscribed in zip(emails, unsubscribed_flags):
            if isinstance(is_unsubscribed, Exception):
                logger.warning(f"Error checking unsubscribe for {email}: {is_unsubscribed}")
                # Include email if check failed (fail open)
                filtered_emails.append(email)
            elif not is_unsubscribed:
                filtered_emails.append(email)
            else:
                logger.info(f"Filtered out unsubscribed email: {email}")
        
        return filtered_emails
    
    async def send_email(
        self,
        to: List[str],
        subject: str,
        content: str,
        html_content: Optional[str] = None,
        from_email: str = "hello@heycontext.co",
        sender_user_id: Optional[str] = None,
        track: bool = True
    ) -> Dict[str, Any]:
        """
        Send email with automatic unsubscribe filtering.
        
        Args:
            to: List of recipient email addresses
            subject: Email subject line
            content: Plain text email content
            html_content: Optional HTML email content
            from_email: Sender email address
            sender_user_id: Optional user ID of sender (for admin emails)
            email_type: Optional email type (e.g., "admin_broadcast", "welcome")
            track: Whether to track this email send
            
        Returns:
            Dict with send results including filtered counts
        """
        if not to:
                return {
                    "success": False,
                "error": "No recipients provided"
                }
            
        # Filter out unsubscribed users
        filtered_emails = await self._filter_unsubscribed(to)
            
        if not filtered_emails:
            logger.info(f"All {len(to)} recipients have unsubscribed, skipping send")
            return {
                "success": True,
                "message": "All recipients have unsubscribed",
                "total_recipients": len(to),
                "filtered_recipients": 0,
                "sent_count": 0
            }
        
        filtered_count = len(to) - len(filtered_emails)
        if filtered_count > 0:
            logger.info(f"Filtered out {filtered_count} unsubscribed recipients")
        
        # Send email using existing EmailSender utility
        async with self._send_lock:  # Pattern 4: Thread safety
            result = await send_email(
                to=filtered_emails,
                subject=subject,
                content=content,
                html_content=html_content,
                from_email=from_email
            )
            
        # Track email send if requested
        if track and result.get("success"):
            try:
                await log_email_send(
                    sender_user_id=sender_user_id,
                    recipients=filtered_emails,
                    subject=subject,
                    sent_count=len(filtered_emails),
                    filtered_count=filtered_count
                )
            except Exception as e:
                logger.warning(f"Failed to track email send: {e}")
                # Don't fail the send if tracking fails
        
        # Add metadata to result
        result["total_recipients"] = len(to)
        result["filtered_recipients"] = filtered_count
        result["sent_count"] = len(filtered_emails) if result.get("success") else 0
        
        return result
    
    async def send_batch_emails(
        self,
        emails: List[Dict[str, Any]],
        batch_size: int = 50,
        delay_between_batches: float = RATE_LIMIT_DELAY
    ) -> Dict[str, Any]:
        """
        Send multiple emails in batches with rate limiting.
        
        Args:
            emails: List of email dicts, each with:
                - to: List[str] - Recipient emails
                - subject: str - Email subject
                - content: str - Plain text content
                - html_content: Optional[str] - HTML content
                - from_email: Optional[str] - Sender email
                - sender_user_id: Optional[str] - Sender user ID
                - email_type: Optional[str] - Email type
            batch_size: Number of emails to send per batch
            delay_between_batches: Delay between batches (seconds)
            
        Returns:
            Dict with batch send results
        """
        if not emails:
            return {
                "success": False,
                "error": "No emails provided"
            }
        
        total_emails = len(emails)
        successful = 0
        failed = 0
        results = []
        
        # Process emails in batches
        for i in range(0, total_emails, batch_size):
            batch = emails[i:i + batch_size]
            batch_num = (i // batch_size) + 1
            total_batches = (total_emails + batch_size - 1) // batch_size
            
            logger.info(f"Processing batch {batch_num}/{total_batches} ({len(batch)} emails)")
            
            # Send batch emails in parallel (with rate limiting)
            async with self._send_lock:  # Pattern 4: Thread safety
                batch_tasks = []
                for email_data in batch:
                    task = self.send_email(
                        to=email_data.get("to", []),
                        subject=email_data.get("subject", ""),
                        content=email_data.get("content", ""),
                        html_content=email_data.get("html_content"),
                        from_email=email_data.get("from_email", "hello@heycontext.co"),
                        sender_user_id=email_data.get("sender_user_id"),
                        track=email_data.get("track", True)
                    )
                    batch_tasks.append(task)
                
                # Wait for all emails in batch to complete
                batch_results = await asyncio.gather(*batch_tasks, return_exceptions=True)
                
                # Process results
                for result in batch_results:
                    if isinstance(result, Exception):
                        failed += 1
                        results.append({
                    "success": False,
                            "error": str(result)
                        })
                    elif result.get("success"):
                        successful += 1
                        results.append(result)
                    else:
                        failed += 1
                        results.append(result)
            
            # Rate limiting: delay between batches
            if i + batch_size < total_emails:
                await asyncio.sleep(delay_between_batches)
        
            return {
                "success": True,
            "total_emails": total_emails,
            "successful": successful,
            "failed": failed,
            "results": results
            }
            
# Global email service instance
_email_service: Optional[EmailService] = None

def get_email_service() -> EmailService:
    """
    Get the global email service instance.
    
    Returns:
        EmailService: The global email service instance
    """
    global _email_service
    if _email_service is None:
        _email_service = EmailService()
    return _email_service
