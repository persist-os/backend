"""
Email Fetcher Runner

Fetches latest email from Gmail and stores in A2A notes.
Follows Pattern 2 (Backend-to-Convex Bridge) and Pattern 6 (Toolkit Usage).
"""
import logging
from typing import Dict, Any, Optional
import base64

from app.gmail_toolkit.token_handler import get_validated_gmail_tokens
from app.utility.gmail_auth import get_credentials_from_tokens, build_gmail_service
from app.convex_toolkit.api.a2a_notes_convex import store_a2a_note
from app.convex_toolkit.api.gmail_utils import extract_sender, extract_subject, extract_date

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


async def fetch_and_store_email_context(
    user_id: str,
    email_intent: Optional[Dict[str, Any]] = None,
    conversation_id: Optional[str] = None,
    project_id: Optional[str] = None
) -> Dict[str, Any]:
    """
    Fetch emails from Gmail based on intent and store in A2A notes.
    
    Follows Pattern 2 (Backend-to-Convex Bridge) and Pattern 6 (Toolkit Usage).
    Uses direct Gmail API (like reply_tracker.py) for simplicity and reliability.
    
    Args:
        user_id: User identifier
        email_intent: Optional email intent dict (if None, reads from A2A notes)
        conversation_id: Optional conversation context
        project_id: Optional project context
    
    Returns:
        Dict with success status and email data or error
    """
    try:
        # Read email intent from A2A notes if not provided
        if email_intent is None:
            logger.info(f"[EMAIL_FETCHER] Reading email intent from A2A notes")
            from app.convex_toolkit.api.a2a_notes_convex import get_latest_a2a_notes
            
            a2a_result = await get_latest_a2a_notes(
                conversation_id=conversation_id,
                project_id=project_id,
                limit=5
            )
            
            if a2a_result.success and a2a_result.data:
                notes = a2a_result.data if isinstance(a2a_result.data, list) else []
                for note in notes:
                    metadata = note.get("metadata", {}) if isinstance(note, dict) else {}
                    if "emailIntent" in metadata:
                        email_intent = metadata["emailIntent"]
                        logger.info(f"[EMAIL_FETCHER] Found email intent in A2A notes: query_type={email_intent.get('query_type')}")
                        break
            
            if email_intent is None:
                logger.info(f"[EMAIL_FETCHER] No email intent found, using default: latest email")
                email_intent = {"query_type": "latest", "limit": 1, "read_status": "all"}
        
        query_type = email_intent.get("query_type", "latest")
        limit = email_intent.get("limit", 1)
        logger.info(f"[EMAIL_FETCHER] Fetching emails for user: {user_id}, query_type={query_type}, limit={limit}")
        
        # Get and validate tokens (Pattern: test_gmail_tools_isolated.py:140-144)
        normalized_tokens, error_msg = await get_validated_gmail_tokens(user_id)
        if error_msg:
            logger.warning(f"[EMAIL_FETCHER] Token validation failed: {error_msg}")
            return {
                "success": False,
                "error": error_msg
            }
        
        # Create credentials and build service (Pattern: reply_tracker.py:125-130)
        credentials = get_credentials_from_tokens(
            access_token=normalized_tokens['access_token'],
            refresh_token=normalized_tokens['refresh_token']
        )
        service = build_gmail_service(credentials)
        
        # Build dynamic query based on intent
        query_params = {"userId": 'me', "maxResults": limit}
        
        if query_type == "latest":
            # No query filter, just get latest
            pass
        elif query_type == "search":
            search_query = email_intent.get("search_query", "")
            if search_query:
                query_params["q"] = search_query
        elif query_type == "unread":
            query_params["q"] = "is:unread"
        elif query_type == "by_sender":
            sender = email_intent.get("sender", "")
            if sender:
                query_params["q"] = f"from:{sender}"
        elif query_type == "by_date":
            date_range = email_intent.get("date_range", "")
            if date_range:
                # Gmail date query format (simplified - may need enhancement)
                query_params["q"] = f"after:{date_range}"
        elif query_type == "by_thread":
            thread_id = email_intent.get("thread_id", "")
            if thread_id:
                query_params["q"] = f"rfc822msgid:{thread_id}"
        
        # Apply read_status filter if specified
        read_status = email_intent.get("read_status", "all")
        if read_status == "unread" and "q" not in query_params:
            query_params["q"] = "is:unread"
        elif read_status == "unread" and "q" in query_params:
            query_params["q"] = f"{query_params['q']} is:unread"
        elif read_status == "read" and "q" not in query_params:
            query_params["q"] = "is:read"
        elif read_status == "read" and "q" in query_params:
            query_params["q"] = f"{query_params['q']} is:read"
        
        # Fetch emails (Pattern: Gmail API direct call)
        logger.debug(f"[EMAIL_FETCHER] Fetching emails from Gmail API with query: {query_params.get('q', 'none')}")
        messages_result = service.users().messages().list(**query_params).execute()
        
        messages = messages_result.get('messages', [])
        if not messages:
            logger.info(f"[EMAIL_FETCHER] No emails found")
            return {
                "success": False,
                "error": "No emails found"
            }
        
        # Fetch full message data for all messages
        fetched_emails = []
        for msg in messages:
            message_id = msg['id']
            message = service.users().messages().get(
                userId='me',
                id=message_id,
                format='full'
            ).execute()
            
            # Extract email data
            sender = extract_sender(message)
            subject = extract_subject(message)
            body = _extract_message_body(message)
            snippet = message.get('snippet', '')
            timestamp = extract_date(message)
            thread_id = message.get('threadId', '')
            
            fetched_emails.append({
                "from": sender,
                "subject": subject,
                "body": body,
                "snippet": snippet,
                "timestamp": timestamp,
                "messageId": message_id,
                "threadId": thread_id
            })
            
            logger.info(f"[EMAIL_FETCHER] Fetched email {len(fetched_emails)}/{len(messages)}: from={sender}, subject={subject[:50]}")
        
        # Store in A2A notes (Pattern 6: Toolkit Usage)
        # Support multiple emails: emails array + latestEmail for backward compatibility
        email_context = {
            "emailContext": {
                "emails": fetched_emails,
                "latestEmail": fetched_emails[0] if fetched_emails else None  # Backward compatibility
            }
        }
        
        a2a_result = await store_a2a_note(
            agent_id="email_fetcher",
            report=email_context,
            conversation_id=conversation_id,
            project_id=project_id
        )
        
        if not a2a_result.success:
            logger.error(f"[EMAIL_FETCHER] Failed to store A2A note: {a2a_result.error}")
            return {
                "success": False,
                "error": f"Failed to store A2A note: {a2a_result.error}"
            }
        
        logger.info(f"[EMAIL_FETCHER] ✅ Email context stored in A2A notes ({len(fetched_emails)} emails)")
        
        return {
            "success": True,
            "emails": fetched_emails,
            "email": fetched_emails[0] if fetched_emails else None  # Backward compatibility
        }
        
    except Exception as e:
        logger.error(f"[EMAIL_FETCHER] Error fetching email: {e}", exc_info=True)
        return {
            "success": False,
            "error": str(e)
        }

