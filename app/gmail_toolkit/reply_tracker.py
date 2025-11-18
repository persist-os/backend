"""
Gmail Reply Tracker

Utility to fetch new replies from Gmail threads.
Used by background jobs to detect replies to sent emails.
"""

import logging
from typing import Dict, Any, List, Optional
import base64

from app.utility.gmail_auth import get_credentials_from_tokens, build_gmail_service
from .token_handler import get_validated_gmail_tokens
from .gmail_utils import extract_sender, extract_date

logger = logging.getLogger(__name__)


def _extract_message_body(message: Dict[str, Any]) -> str:
    """
    Extract body text from Gmail message.
    
    Args:
        message: Gmail message dictionary
        
    Returns:
        str: Message body text
    """
    try:
        payload = message.get('payload', {})
        
        # Try to get body from payload.body.data (base64 encoded)
        body_data = payload.get('body', {}).get('data')
        if body_data:
            try:
                decoded = base64.urlsafe_b64decode(body_data).decode('utf-8')
                return decoded
            except Exception as e:
                logger.debug(f"Failed to decode body data: {e}")
        
        # Try parts (multipart messages)
        parts = payload.get('parts', [])
        for part in parts:
            part_body = part.get('body', {}).get('data')
            if part_body:
                try:
                    decoded = base64.urlsafe_b64decode(part_body).decode('utf-8')
                    return decoded
                except Exception as e:
                    logger.debug(f"Failed to decode part body: {e}")
                    continue
        
        # Fallback to snippet
        return message.get('snippet', '')
        
    except Exception as e:
        logger.error(f"Error extracting message body: {str(e)}", exc_info=True)
        return message.get('snippet', '')


def _is_message_from_user(message: Dict[str, Any], user_email: Optional[str] = None) -> bool:
    """
    Check if message is from the user (sent by user, not received).
    
    Args:
        message: Gmail message dictionary
        user_email: User's email address (optional, for comparison)
        
    Returns:
        bool: True if message is from user (sent), False if received
    """
    try:
        label_ids = message.get('labelIds', [])
        # Gmail labels: 'SENT' indicates message was sent by user
        if 'SENT' in label_ids:
            return True
        
        # Also check if from header matches user email
        if user_email:
            sender = extract_sender(message)
            if user_email.lower() in sender.lower():
                return True
        
        return False
    except Exception as e:
        logger.error(f"Error checking if message from user: {str(e)}", exc_info=True)
        return False


async def get_thread_replies(
    user_id: str,
    thread_id: str,
    last_known_message_count: int = 0,
    user_email: Optional[str] = None
) -> Dict[str, Any]:
    """
    Fetch new replies from a Gmail thread.
    
    Args:
        user_id: User identifier
        thread_id: Gmail thread ID
        last_known_message_count: Number of messages we've already seen (skip these)
        user_email: User's email address (optional, for filtering sent messages)
        
    Returns:
        Dict with:
            success: bool
            replies: List[Dict] with messageId, from, body, timestamp, snippet
            error: Optional error message
    """
    try:
        logger.info(f"[REPLY_TRACKER] Fetching replies for thread {thread_id}, last_known_count={last_known_message_count}")
        
        # Get and validate tokens
        normalized_tokens, error_msg = await get_validated_gmail_tokens(user_id)
        if error_msg:
            logger.error(f"[REPLY_TRACKER] Token validation failed: {error_msg}")
            return {
                "success": False,
                "replies": [],
                "error": error_msg
            }
        
        # Create credentials and build service
        from app.utility.gmail_auth import get_credentials_from_tokens
        credentials = get_credentials_from_tokens(
            access_token=normalized_tokens['access_token'],
            refresh_token=normalized_tokens['refresh_token']
        )
        service = build_gmail_service(credentials)
        
        # Fetch thread from Gmail API
        logger.debug(f"[REPLY_TRACKER] Fetching thread {thread_id} from Gmail API")
        thread = service.users().threads().get(
            userId='me',
            id=thread_id,
            format='full'  # Get full message data
        ).execute()
        
        messages = thread.get('messages', [])
        total_messages = len(messages)
        
        logger.info(f"[REPLY_TRACKER] Thread has {total_messages} total messages, last_known={last_known_message_count}")
        
        # Filter for new messages (after last_known_message_count)
        new_messages = messages[last_known_message_count:]
        
        if not new_messages:
            logger.debug(f"[REPLY_TRACKER] No new messages in thread")
            return {
                "success": True,
                "replies": [],
                "total_messages": total_messages
            }
        
        # Extract replies (filter out messages sent by user)
        replies = []
        for msg in new_messages:
            # Skip messages sent by user (we only want received replies)
            if _is_message_from_user(msg, user_email):
                logger.debug(f"[REPLY_TRACKER] Skipping message {msg.get('id')} - sent by user")
                continue
            
            # Extract reply data
            message_id = msg.get('id')
            sender = extract_sender(msg)
            body = _extract_message_body(msg)
            timestamp = extract_date(msg)
            snippet = msg.get('snippet', '')
            
            replies.append({
                "messageId": message_id,
                "from": sender,
                "body": body,
                "timestamp": timestamp,
                "snippet": snippet or body[:200]  # Use snippet or first 200 chars of body
            })
            
            logger.debug(f"[REPLY_TRACKER] Found reply from {sender}, message_id={message_id}")
        
        logger.info(f"[REPLY_TRACKER] Found {len(replies)} new replies out of {len(new_messages)} new messages")
        
        return {
            "success": True,
            "replies": replies,
            "total_messages": total_messages
        }
        
    except Exception as e:
        logger.exception(f"[REPLY_TRACKER] Error fetching thread replies: {str(e)}")
        return {
            "success": False,
            "replies": [],
            "error": str(e)
        }





