"""
Gmail Toolkit for Agno AI Framework.

This module provides an Agno toolkit wrapper around the Gmail service functionality.
It serves as a simple adapter between the Agno framework and the core Gmail service.

Follows main.md guidelines:
- Thin wrapper that delegates to the main service
- No business logic duplication
- Clear, focused interface for AI agents
"""

from typing import Any, Dict, Optional, List
import logging

from agno.tools import Toolkit

from .gmail_service import GmailService
from .fetch_threads import fetch_threads
from .fetch_attachments import fetch_attachments

logger = logging.getLogger(__name__)


class GmailToolkit(Toolkit):
    """
    Agno toolkit wrapper for Gmail functionality.
    
    Provides AI agents with access to Gmail operations through a clean interface.
    Delegates actual processing to GmailService to avoid code duplication.
    
    Required environment variables:
        - GOOGLE_CLIENT_ID: OAuth 2.0 Client ID
        - GOOGLE_CLIENT_SECRET: OAuth 2.0 Client Secret
        
    Required OAuth scopes for users:
        - https://www.googleapis.com/auth/gmail.readonly
        - https://www.googleapis.com/auth/gmail.modify
        - https://www.googleapis.com/auth/gmail.send
    """
    
    def __init__(self):
        """Initialize the Gmail toolkit and register agent methods."""
        super().__init__(name="gmail_toolkit")
        self.gmail_service = GmailService()
        
        # Register methods for AI agents
        self.register(self.get_emails)
        self.register(self.get_threads)
        self.register(self.get_attachments)
        self.register(self.send_email)

    async def get_emails(self, user_id: str, label_ids: List[str] = None, max_results: int = 100) -> List[Dict[str, Any]]:
        """
        Fetch emails for an AI agent.
        
        Provides a simplified interface for AI agents to get email messages.
        Uses the optimized fetch_threads under the hood and flattens the results.

        Args:
            user_id: The user's ID
            label_ids: List of label IDs to filter by (optional)
            max_results: Maximum number of emails to return
            
        Returns:
            List of email message dictionaries or error information
        """
        try:
            logger.info(f"[GMAIL TOOLKIT] Fetching emails for user {user_id}")
            
            # Use fetch_threads for optimized performance
            threads = await fetch_threads(
                user_id=user_id, 
                max_results=max_results, 
                label_ids=label_ids
            )
            
            # Flatten messages from threads for backward compatibility
            all_messages = []
            for thread in threads:
                all_messages.extend(thread.get("messages", []))
            
            logger.info(f"[GMAIL TOOLKIT] Retrieved {len(all_messages)} messages from {len(threads)} threads")
            return all_messages
            
        except Exception as e:
            logger.error(f"[GMAIL TOOLKIT] Error fetching emails for user {user_id}: {e}")
            return [{"error": str(e)}]

    async def get_threads(self, user_id: str, label_ids: List[str] = None, max_results: int = 100, refresh_mode: bool = False) -> List[Dict[str, Any]]:
        """
        Fetch Gmail threads for an AI agent.

        Args:
            user_id: The user's ID
            label_ids: List of label IDs to filter by (optional)
            max_results: Maximum number of threads to return
            refresh_mode: If True, applies time-based filtering for quota optimization
            
        Returns:
            List of thread dictionaries or error information
        """
        try:
            logger.info(f"[GMAIL TOOLKIT] Fetching threads for user {user_id}")
            
            threads = await fetch_threads(
                user_id=user_id, 
                max_results=max_results, 
                label_ids=label_ids, 
                refresh_mode=refresh_mode
            )
            
            logger.info(f"[GMAIL TOOLKIT] Retrieved {len(threads)} threads")
            return threads
            
        except Exception as e:
            logger.error(f"[GMAIL TOOLKIT] Error fetching threads for user {user_id}: {e}")
            return [{"error": str(e)}]

    async def get_attachments(self, user_id: str, message_id: str, attachment_id: Optional[str] = None) -> List[Dict[str, Any]]:
        """
        Fetch email attachments for an AI agent.

        Args:
            user_id: The user's ID
            message_id: The message ID to fetch attachments from
            attachment_id: Specific attachment ID (optional - returns all if None)
            
        Returns:
            List of attachment dictionaries or error information
        """
        try:
            logger.info(f"[GMAIL TOOLKIT] Fetching attachments for user {user_id}, message {message_id}")
            
            attachments = await fetch_attachments(
                user_id=user_id, 
                message_id=message_id, 
                attachment_id=attachment_id
            )
            
            logger.info(f"[GMAIL TOOLKIT] Retrieved {len(attachments)} attachments")
            return attachments
            
        except Exception as e:
            logger.error(f"[GMAIL TOOLKIT] Error fetching attachments for user {user_id}: {e}")
            return [{"error": str(e)}]

    async def send_email(self, user_id: str, to: str, subject: str, body: str, thread_id: Optional[str] = None, is_html: bool = True) -> Dict[str, Any]:
        """
        Send an email using Gmail API for an AI agent.
        
        Args:
            user_id: The user's ID
            to: Recipient email address
            subject: Email subject line
            body: Email body content
            thread_id: Thread ID to reply to (optional, not yet supported)
            is_html: Whether the body contains HTML content
            
        Returns:
            Dictionary with send result or error information
        """
        try:
            logger.info(f"[GMAIL TOOLKIT] Sending email for user {user_id} to {to}")
            
            # Delegate to the Gmail service
            result = await self.gmail_service.send_email(
                user_id=user_id,
                to=to,
                subject=subject,
                body=body,
                thread_id=thread_id,
                is_html=is_html
            )
            
            logger.info(f"[GMAIL TOOLKIT] Email send result: {result['status']}")
            return result
            
        except Exception as e:
            logger.error(f"[GMAIL TOOLKIT] Error sending email for user {user_id}: {e}")
            return {"status": "error", "error": str(e)}

    async def get_thread(self, user_id: str, thread_id: str) -> Dict[str, Any]:
        """
        Fetch a single Gmail thread by ID for an AI agent.
        
        Args:
            user_id: The user's ID
            thread_id: The Gmail thread ID to fetch
            
        Returns:
            Thread data dictionary or error information
        """
        try:
            logger.info(f"[GMAIL TOOLKIT] Fetching thread {thread_id} for user {user_id}")
            
            from googleapiclient.discovery import build
            from .credentials import get_gmail_credentials
            
            # Get credentials and build service
            credentials = await get_gmail_credentials(user_id)
            service = build('gmail', 'v1', credentials=credentials)
            
            # Fetch the thread
            thread = service.users().threads().get(
                userId='me',
                id=thread_id,
                format='full'
            ).execute()
            
            logger.info(f"[GMAIL TOOLKIT] Retrieved thread {thread_id}")
            return thread
            
        except Exception as e:
            logger.error(f"[GMAIL TOOLKIT] Error fetching thread {thread_id} for user {user_id}: {e}")
            return {"error": str(e)}