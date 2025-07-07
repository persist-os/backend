import logging
from typing import Dict, Any, List, Optional, Tuple
from datetime import datetime

logger = logging.getLogger(__name__)

def extract_sender(message: Dict[str, Any]) -> str:
    """
    Extract the sender from a Gmail message dict.
    
    Args:
        message: Gmail message dictionary
        
    Returns:
        str: Extracted sender or 'Unknown Sender' if not found
    """
    try:
        # 1. top-level from
        if message.get('from'):
            return message['from']
            
        # 2. payload.headers
        payload = message.get('payload', {})
        headers = payload.get('headers', [])
        if isinstance(headers, list):
            for h in headers:
                if h.get('name', '').lower() == 'from' and h.get('value'):
                    return h['value']
                    
        # 3. payload.from
        if payload.get('from'):
            return payload['from']
            
    except Exception as e:
        logger.error(f"Error extracting sender: {str(e)}", exc_info=True)
        
    return 'Unknown Sender'

def extract_subject(message: Dict[str, Any]) -> str:
    """
    Extract the subject from a Gmail message dict.
    
    Args:
        message: Gmail message dictionary
        
    Returns:
        str: Extracted subject or 'No Subject' if not found
    """
    try:
        # 1. top-level subject
        if message.get('subject'):
            return message['subject']
            
        # 2. payload.headers
        payload = message.get('payload', {})
        headers = payload.get('headers', [])
        if isinstance(headers, list):
            for h in headers:
                if h.get('name', '').lower() == 'subject' and h.get('value'):
                    return h['value']
                    
        # 3. payload.subject
        if payload.get('subject'):
            return payload['subject']
            
    except Exception as e:
        logger.error(f"Error extracting subject: {str(e)}", exc_info=True)
        
    return 'No Subject'

def extract_date(message: Dict[str, Any]) -> int:
    """
    Extract and convert date from Gmail message to timestamp.
    
    Args:
        message: Gmail message dictionary
        
    Returns:
        int: Unix timestamp in milliseconds, or current time if not found
    """
    try:
        # Try to get date from internalDate first (Unix timestamp in ms)
        if 'internalDate' in message:
            return int(message['internalDate'])
            
        # Then try payload.headers
        payload = message.get('payload', {})
        headers = payload.get('headers', [])
        if isinstance(headers, list):
            for h in headers:
                if h.get('name', '').lower() == 'date' and h.get('value'):
                    try:
                        # Try to parse the date string
                        from email.utils import parsedate_to_datetime
                        dt = parsedate_to_datetime(h['value'])
                        return int(dt.timestamp() * 1000)
                    except (ValueError, TypeError):
                        continue
                        
    except Exception as e:
        logger.error(f"Error extracting date: {str(e)}", exc_info=True)
        
    # Return current time as fallback
    return int(datetime.utcnow().timestamp() * 1000)

def normalize_gmail_message(message: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """
    Normalize a Gmail message to match the Convex schema, storing all user-visible fields only in the 'data' field.
    Returns None if the email is missing required fields.
    
    Args:
        message: Raw Gmail message dictionary
    Returns:
        Optional[Dict]: Normalized message with all required fields, or None if missing required fields
    """
    try:
        def get_header(headers, name):
            for h in headers:
                if h.get('name', '').lower() == name.lower() and h.get('value'):
                    return h['value']
            return None

        def clean_value(value: Optional[str], fallback: str) -> str:
            if not value or value.strip() == '' or value.strip().lower() == 'unknown':
                return fallback
            return value.strip()

        # Clean up payload headers
        payload = message.get("payload", {})
        headers = payload.get("headers", [])
        # Filter out headers with value 'unknown' or ''
        filtered_headers = [h for h in headers if h.get("value") not in ("unknown", "")]
        payload["headers"] = filtered_headers

        from_value = clean_value(
            get_header(filtered_headers, 'From') or message.get('from') or payload.get('from'),
            'Unknown Sender'
        )
        subject_value = clean_value(
            get_header(filtered_headers, 'Subject') or message.get('subject') or payload.get('subject'),
            'No Subject'
        )
        snippet_value = message.get('snippet', '')
        if not snippet_value:
            snippet_value = ''

        # Enhanced snippet extraction with body fallback
        def extract_snippet_with_fallback(message: Dict[str, Any]) -> str:
            # 1. Try Gmail's built-in snippet first
            snippet = message.get('snippet', '').strip()
            if snippet:
                return snippet
            
            # 2. Fallback: extract from message body
            payload = message.get("payload", {})
            
            # Try main body first
            if payload.get("body", {}).get("data"):
                try:
                    import base64
                    data = payload["body"]["data"]
                    body_text = base64.urlsafe_b64decode(data + '==').decode("utf-8", errors="replace")
                    # Clean and truncate to create snippet
                    clean_text = ' '.join(body_text.strip().split())  # Remove extra whitespace
                    return clean_text[:150] if clean_text else ''
                except Exception:
                    pass
            
            # Try parts (for multipart emails)
            if "parts" in payload:
                for part in payload["parts"]:
                    if part.get("mimeType") == "text/plain" and part.get("body", {}).get("data"):
                        try:
                            import base64
                            data = part["body"]["data"]
                            body_text = base64.urlsafe_b64decode(data + '==').decode("utf-8", errors="replace")
                            # Clean and truncate to create snippet
                            clean_text = ' '.join(body_text.strip().split())  # Remove extra whitespace
                            return clean_text[:150] if clean_text else ''
                        except Exception:
                            continue
            
            return ''
        
        snippet_value = extract_snippet_with_fallback(message)
        label_ids = message.get("labelIds", [])

        normalized = {
            "id": message.get("id", ""),
            "messageId": message.get("id", ""),
            "threadId": message.get("threadId", ""),
            "labelIds": label_ids,
            "payload": payload,
            "resourceId": message.get("id", ""),
            "resourceType": "message",
            "createdAt": extract_date(message),
            "updatedAt": extract_date(message),
            "email": "",  # Will be set by the caller
            "userId": "",  # Will be set by the caller
            "data": {
                "from": from_value,
                "id": message.get("id", ""),
                "label_ids": label_ids,
                "payload": payload,
                "resourceId": message.get("id", ""),
                "resourceType": "message",
                "snippet": snippet_value,
                "subject": subject_value,
                "threadId": message.get("threadId", "")
            }
        }

        # Only validate required fields, no content-based filtering
        is_valid, error_msg = validate_message({
            "id": normalized["id"],
            "threadId": normalized["threadId"],
            "snippet": normalized["data"]["snippet"],
            "subject": normalized["data"]["subject"],
            "from": normalized["data"]["from"]
        })
        if not is_valid:
            logger.warning(f"Skipping invalid message {message.get('id', 'unknown')}: {error_msg}")
            return None

        logger.debug(f"Email passed required field validation and will be stored", extra={
            "message_id": message.get("id", "unknown"),
            "subject": subject_value[:50] + "..." if len(subject_value) > 50 else subject_value,
            "sender": from_value[:30] + "..." if len(from_value) > 30 else from_value
        })

        return normalized
    except Exception as e:
        logger.error(f"Error normalizing message: {str(e)}", exc_info=True)
        raise

def validate_message(message: Dict[str, Any]) -> Tuple[bool, str]:
    """
    Validate that a message has all required fields.
    
    Args:
        message: Message dictionary to validate
        
    Returns:
        Tuple[bool, str]: (is_valid, error_message)
    """
    required_fields = ["id", "threadId", "snippet", "subject", "from"]
    missing_fields = [field for field in required_fields if not message.get(field)]
    
    if missing_fields:
        return False, f"Missing required fields: {', '.join(missing_fields)}"
        
    return True, ""

def link_messages_to_threads(messages: List[Dict[str, Any]], 
                          threads: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    Ensure all messages are properly linked to their threads.
    
    Args:
        messages: List of message dictionaries
        threads: List of thread dictionaries
        
    Returns:
        List of updated threads with messages
    """
    try:
        # Group messages by threadId
        messages_by_thread = {}
        for msg in messages:
            thread_id = msg.get("threadId")
            if thread_id:
                messages_by_thread.setdefault(thread_id, []).append(msg)
        
        # Update threads with their messages
        for thread in threads:
            thread_id = thread.get("id")
            if thread_id in messages_by_thread:
                thread["messages"] = messages_by_thread[thread_id]
        
        return threads
    except Exception as e:
        logger.error(f"Error linking messages to threads: {str(e)}", exc_info=True)
        return threads
