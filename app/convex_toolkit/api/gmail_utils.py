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
    Returns None if the email should be filtered out for content analysis.
    
    Args:
        message: Raw Gmail message dictionary
    Returns:
        Optional[Dict]: Normalized message with all required fields, or None if filtered out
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

        # FILTER AT ENTRY LEVEL: Check if email is useful for content analysis
        is_useful, filter_reason = is_email_useful_for_content_analysis(
            subject_value, from_value, snippet_value, label_ids
        )
        
        if not is_useful:
            logger.info(f"Filtering out email at entry level: {filter_reason}", extra={
                "message_id": message.get("id", "unknown"),
                "subject": subject_value[:50] + "..." if len(subject_value) > 50 else subject_value,
                "sender": from_value[:30] + "..." if len(from_value) > 30 else from_value,
                "filter_reason": filter_reason
            })
            return None  # Return None to indicate this email should not be stored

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
        
        logger.debug(f"Email passed filtering and will be stored", extra={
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

def is_email_useful_for_content_analysis(subject: str, sender: str, snippet: str, label_ids: List[str] = None) -> Tuple[bool, str]:
    """
    Determine if an email is useful for content analysis based on subject, sender, snippet, and labels.
    
    Args:
        subject: Email subject line
        sender: Email sender
        snippet: Email snippet/preview
        label_ids: List of Gmail label IDs
        
    Returns:
        Tuple[bool, str]: (is_useful, reason_if_filtered)
    """
    try:
        # Normalize strings for checking
        normalized_subject = (subject or '').strip().lower()
        normalized_sender = (sender or '').strip().lower()
        normalized_snippet = (snippet or '').strip().lower()
        label_ids = label_ids or []
        
        # 1. Check Gmail labels - filter out spam, promotions, etc.
        spam_labels = ['SPAM', 'TRASH', 'CATEGORY_PROMOTIONS', 'CATEGORY_SOCIAL', 'CATEGORY_UPDATES']
        if any(label in label_ids for label in spam_labels):
            return False, f"Filtered by Gmail labels: {[l for l in spam_labels if l in label_ids]}"
        
        # 2. Check if email has no meaningful content
        has_no_subject = (not normalized_subject or 
                         normalized_subject in ['no subject', '(no subject)', 'untitled'] or
                         len(normalized_subject) <= 3)
        
        has_unknown_sender = (not normalized_sender or 
                             normalized_sender in ['unknown sender', 'unknown', 'no-reply', 'noreply'] or
                             len(normalized_sender) <= 3)
        
        has_no_snippet = (not normalized_snippet or 
                         normalized_snippet in ['no preview available', 'no content', ''] or
                         len(normalized_snippet) < 20)
        
        # Filter if email has no subject AND unknown sender AND no snippet
        if has_no_subject and has_unknown_sender and has_no_snippet:
            return False, "No meaningful content (no subject, unknown sender, no snippet)"
        
        # Filter if email has no subject AND no snippet (even with known sender)
        if has_no_subject and has_no_snippet:
            return False, "No meaningful content (no subject and no snippet)"
        
        # 3. Check for spam/promotional patterns
        spam_patterns = [
            # Unsubscribe and marketing
            'unsubscribe', 'click here', 'limited time offer', 'act now', 'buy now',
            'free trial', 'special offer', 'discount', 'sale ends', 'expires soon',
            'newsletter', 'promotional', 'marketing', 'advertisement', 'promo',
            
            # No-reply addresses
            'no-reply', 'noreply', 'donotreply', 'do-not-reply', 'auto-reply',
            
            # Common spam phrases
            'congratulations', 'you have won', 'claim your', 'exclusive deal',
            'limited time', 'hurry up', 'don\'t miss out', 'final notice',
            
            # Automated notifications that are usually not useful for content analysis
            'automated message', 'system notification', 'delivery failure',
            'out of office', 'vacation reply', 'auto-generated'
        ]
        
        # Check subject and snippet for spam patterns
        spam_in_subject = any(pattern in normalized_subject for pattern in spam_patterns)
        spam_in_sender = any(pattern in normalized_sender for pattern in spam_patterns)
        spam_in_snippet = any(pattern in normalized_snippet for pattern in spam_patterns)
        
        if spam_in_subject or spam_in_sender or spam_in_snippet:
            matched_patterns = []
            if spam_in_subject:
                matched_patterns.extend([p for p in spam_patterns if p in normalized_subject])
            if spam_in_sender:
                matched_patterns.extend([p for p in spam_patterns if p in normalized_sender])
            if spam_in_snippet:
                matched_patterns.extend([p for p in spam_patterns if p in normalized_snippet])
            return False, f"Spam/promotional patterns detected: {list(set(matched_patterns))[:3]}"
        
        # 4. Check for automated/system emails that lack meaningful content
        automated_patterns = [
            'notification', 'alert', 'reminder', 'confirmation', 'receipt', 
            'invoice', 'billing', 'payment', 'security', 'password', 'login', 
            'account', 'verification', 'activate', 'welcome to', 'thank you for'
        ]
        
        automated_in_subject = any(pattern in normalized_subject for pattern in automated_patterns)
        automated_in_snippet = any(pattern in normalized_snippet for pattern in automated_patterns)
        
        # Only filter automated emails if they also lack meaningful content
        if (automated_in_subject or automated_in_snippet) and (has_no_subject or has_no_snippet):
            matched_patterns = []
            if automated_in_subject:
                matched_patterns.extend([p for p in automated_patterns if p in normalized_subject])
            if automated_in_snippet:
                matched_patterns.extend([p for p in automated_patterns if p in normalized_snippet])
            return False, f"Automated email with insufficient content: {list(set(matched_patterns))[:2]}"
        
        # 5. Quality thresholds - ensure minimum content quality
        has_minimum_quality = (
            (len(normalized_subject) > 3 and normalized_subject not in ['no subject', '(no subject)']) or
            (len(normalized_snippet) > 20 and normalized_snippet not in ['no preview available', 'no content'])
        ) and (
            len(normalized_sender) > 3 and normalized_sender not in ['unknown sender', 'unknown']
        )
        
        if not has_minimum_quality:
            return False, "Below minimum quality threshold"
        
        # 6. Check for newsletter/bulk email patterns in sender
        bulk_sender_patterns = [
            'newsletter', 'news@', 'updates@', 'info@', 'support@', 'hello@',
            'team@', 'contact@', 'help@', 'service@', 'admin@', 'system@'
        ]
        
        is_bulk_sender = any(pattern in normalized_sender for pattern in bulk_sender_patterns)
        
        # Only filter bulk senders if the content is also promotional/low-value
        if is_bulk_sender and (spam_in_subject or spam_in_snippet or has_no_snippet):
            return False, "Bulk sender with low-value content"
        
        # Email passed all filters - it's useful for content analysis
        return True, "Passed all quality filters"
        
    except Exception as e:
        logger.error(f"Error in email filtering: {str(e)}", exc_info=True)
        # On error, err on the side of inclusion
        return True, f"Error in filtering (included): {str(e)}"
