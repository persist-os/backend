"""
Gmail Thread Cleaning Utility

This module provides functions to clean Gmail thread data before storing in Convex.
It extracts only relevant content and removes unnecessary data like HTML, CSS, 
large attachments, and complex payload structures.
"""

import base64
import re
import logging
from typing import Dict, Any, List, Optional, Tuple
from datetime import datetime

logger = logging.getLogger(__name__)

# Essential headers to keep
ESSENTIAL_HEADERS = {
    'from', 'to', 'subject', 'date', 'message-id', 'reply-to', 'cc', 'bcc'
}

# Maximum content length to prevent storage bloat
MAX_CONTENT_LENGTH = 10000
MAX_SNIPPET_LENGTH = 500

def decode_base64_content(data: str) -> str:
    """
    Safely decode base64 content from Gmail API.
    
    Args:
        data: Base64 encoded string
        
    Returns:
        Decoded string or original data if decoding fails
    """
    try:
        # Add padding if needed
        padding = 4 - (len(data) % 4)
        if padding != 4:
            data += '=' * padding
        
        decoded = base64.urlsafe_b64decode(data).decode('utf-8', errors='replace')
        return decoded
    except Exception as e:
        logger.debug(f"Failed to decode base64 content: {str(e)}")
        return data

def extract_plain_text_from_html(html_content: str) -> str:
    """
    Extract plain text from HTML content, removing tags and entities.
    
    Args:
        html_content: HTML string
        
    Returns:
        Clean plain text
    """
    if not html_content:
        return ""
    
    # Remove HTML tags
    text = re.sub(r'<[^>]+>', ' ', html_content)
    
    # Replace common HTML entities
    entities = {
        '&nbsp;': ' ',
        '&amp;': '&',
        '&lt;': '<',
        '&gt;': '>',
        '&quot;': '"',
        '&#39;': "'",
        '&apos;': "'",
        '&hellip;': '...',
        '&mdash;': '—',
        '&ndash;': '–',
        '&copy;': '©',
        '&reg;': '®',
        '&trade;': '™'
    }
    
    for entity, replacement in entities.items():
        text = text.replace(entity, replacement)
    
    # Clean up whitespace
    text = re.sub(r'\s+', ' ', text)
    return text.strip()

def clean_headers(headers: List[Dict[str, str]]) -> List[Dict[str, str]]:
    """
    Clean and filter headers to keep only essential ones.
    
    Args:
        headers: List of header dictionaries with 'name' and 'value' keys
        
    Returns:
        Filtered list of essential headers
    """
    if not headers:
        return []
    
    cleaned_headers = []
    for header in headers:
        name = header.get('name', '').lower()
        value = header.get('value', '')
        
        # Keep only essential headers
        if name in ESSENTIAL_HEADERS and value.strip():
            cleaned_headers.append({
                'name': header['name'],  # Keep original case
                'value': value.strip()
            })
    
    return cleaned_headers

def extract_text_from_payload_part(part: Dict[str, Any]) -> Optional[str]:
    """
    Extract plain text content from a payload part.
    
    Args:
        part: Gmail API payload part
        
    Returns:
        Extracted text content or None if no text found
    """
    try:
        mime_type = part.get('mimeType', '').lower()
        
        # Skip non-text parts
        if not mime_type.startswith('text/'):
            return None
        
        # Get body data
        body = part.get('body', {})
        data = body.get('data')
        
        if not data:
            return None
        
        # Decode base64 content
        content = decode_base64_content(data)
        
        # If it's HTML, extract plain text
        if mime_type == 'text/html':
            content = extract_plain_text_from_html(content)
        
        return content.strip() if content else None
        
    except Exception as e:
        logger.debug(f"Error extracting text from payload part: {str(e)}")
        return None

def extract_content_from_payload(payload: Dict[str, Any]) -> Tuple[str, str]:
    """
    Extract both plain text and HTML content from Gmail payload.
    
    Args:
        payload: Gmail API payload
        
    Returns:
        Tuple of (plain_text, html_content)
    """
    plain_text = ""
    html_content = ""
    
    try:
        # Check if payload has direct body
        if payload.get('body', {}).get('data'):
            mime_type = payload.get('mimeType', '').lower()
            data = payload['body']['data']
            content = decode_base64_content(data)
            
            if mime_type == 'text/plain':
                plain_text = content
            elif mime_type == 'text/html':
                html_content = content
                plain_text = extract_plain_text_from_html(content)
        
        # Check parts for multipart content
        parts = payload.get('parts', [])
        for part in parts:
            mime_type = part.get('mimeType', '').lower()
            
            if mime_type == 'text/plain':
                text = extract_text_from_payload_part(part)
                if text:
                    plain_text = text
            elif mime_type == 'text/html':
                text = extract_text_from_payload_part(part)
                if text:
                    html_content = text
                    if not plain_text:
                        plain_text = extract_plain_text_from_html(text)
            
            # Recursively check nested parts
            elif mime_type.startswith('multipart/'):
                nested_parts = part.get('parts', [])
                for nested_part in nested_parts:
                    nested_mime_type = nested_part.get('mimeType', '').lower()
                    
                    if nested_mime_type == 'text/plain':
                        text = extract_text_from_payload_part(nested_part)
                        if text:
                            plain_text = text
                    elif nested_mime_type == 'text/html':
                        text = extract_text_from_payload_part(nested_part)
                        if text:
                            html_content = text
                            if not plain_text:
                                plain_text = extract_plain_text_from_html(text)
        
        # Truncate content if too long
        if len(plain_text) > MAX_CONTENT_LENGTH:
            plain_text = plain_text[:MAX_CONTENT_LENGTH] + "..."
        
        if len(html_content) > MAX_CONTENT_LENGTH:
            html_content = html_content[:MAX_CONTENT_LENGTH] + "..."
        
        return plain_text, html_content
        
    except Exception as e:
        logger.error(f"Error extracting content from payload: {str(e)}")
        return "", ""

def clean_message(message: Dict[str, Any]) -> Dict[str, Any]:
    """
    Clean a single Gmail message, extracting only relevant content.
    
    Args:
        message: Raw Gmail message from API
        
    Returns:
        Cleaned message with simplified structure
    """
    try:
        # Extract basic message info
        message_id = message.get('id', '')
        thread_id = message.get('threadId', '')
        snippet = message.get('snippet', '')
        
        # Clean headers
        payload = message.get('payload', {})
        headers = payload.get('headers', [])
        cleaned_headers = clean_headers(headers)
        
        # Extract essential header values
        header_dict = {h['name'].lower(): h['value'] for h in cleaned_headers}
        
        from_value = header_dict.get('from', 'Unknown Sender')
        to_value = header_dict.get('to', '')
        subject_value = header_dict.get('subject', 'No Subject')
        date_value = header_dict.get('date', '')
        message_id_header = header_dict.get('message-id', '')
        
        # Extract content from payload
        plain_text, html_content = extract_content_from_payload(payload)
        
        # Use plain text as body, fallback to snippet if no content
        body = plain_text if plain_text else snippet
        
        # Truncate snippet if too long
        if len(snippet) > MAX_SNIPPET_LENGTH:
            snippet = snippet[:MAX_SNIPPET_LENGTH] + "..."
        
        # Create cleaned message structure
        cleaned_message = {
            'id': message_id,
            'threadId': thread_id,
            'from': from_value,
            'to': to_value,
            'subject': subject_value,
            'date': date_value,
            'messageId': message_id_header,
            'snippet': snippet,
            'body': body,
            'htmlBody': html_content if html_content else None,
            'headers': cleaned_headers,
            'labelIds': message.get('labelIds', []),
            'internalDate': message.get('internalDate'),
            # Keep minimal payload info for reference
            'payload': {
                'mimeType': payload.get('mimeType'),
                'headers': cleaned_headers,
                'body': {
                    'size': payload.get('body', {}).get('size', 0)
                } if payload.get('body') else None
            }
        }
        
        # Remove None values to reduce storage
        cleaned_message = {k: v for k, v in cleaned_message.items() if v is not None}
        
        return cleaned_message
        
    except Exception as e:
        logger.error(f"Error cleaning message {message.get('id', 'unknown')}: {str(e)}")
        # Return minimal message structure on error
        return {
            'id': message.get('id', ''),
            'threadId': message.get('threadId', ''),
            'from': 'Error Processing',
            'subject': 'Error Processing Message',
            'snippet': 'Error occurred while processing this message',
            'body': '',
            'labelIds': message.get('labelIds', [])
        }

def clean_thread(thread: Dict[str, Any]) -> Dict[str, Any]:
    """
    Clean a Gmail thread, simplifying the structure and removing unnecessary data.
    
    Args:
        thread: Raw Gmail thread from API
        
    Returns:
        Cleaned thread with simplified message structure
    """
    try:
        thread_id = thread.get('id', '')
        messages = thread.get('messages', [])
        
        # Clean each message in the thread
        cleaned_messages = []
        for message in messages:
            cleaned_message = clean_message(message)
            cleaned_messages.append(cleaned_message)
        
        # Create cleaned thread structure
        cleaned_thread = {
            'id': thread_id,
            'threadId': thread_id,
            'historyId': thread.get('historyId'),
            'snippet': thread.get('snippet', ''),
            'messages': cleaned_messages,
            'messageCount': len(cleaned_messages)
        }
        
        # Add subject and from info from first message if available
        if cleaned_messages:
            first_message = cleaned_messages[0]
            cleaned_thread['subject'] = first_message.get('subject', '')
            cleaned_thread['from'] = first_message.get('from', '')
        
        # Remove None values
        cleaned_thread = {k: v for k, v in cleaned_thread.items() if v is not None}
        
        return cleaned_thread
        
    except Exception as e:
        logger.error(f"Error cleaning thread {thread.get('id', 'unknown')}: {str(e)}")
        # Return minimal thread structure on error
        return {
            'id': thread.get('id', ''),
            'threadId': thread.get('id', ''),
            'snippet': 'Error Processing Thread',
            'messages': [],
            'messageCount': 0
        }

def clean_threads(threads: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    Clean a list of Gmail threads.
    
    Args:
        threads: List of raw Gmail threads from API
        
    Returns:
        List of cleaned threads
    """
    cleaned_threads = []
    
    for thread in threads:
        try:
            cleaned_thread = clean_thread(thread)
            cleaned_threads.append(cleaned_thread)
        except Exception as e:
            logger.error(f"Error cleaning thread {thread.get('id', 'unknown')}: {str(e)}")
            continue
    
    logger.info(f"Cleaned {len(cleaned_threads)} out of {len(threads)} threads")
    return cleaned_threads

def get_cleaning_stats(original_threads: List[Dict[str, Any]], cleaned_threads: List[Dict[str, Any]]) -> Dict[str, Any]:
    """
    Get statistics about the cleaning process.
    
    Args:
        original_threads: Original threads before cleaning
        cleaned_threads: Threads after cleaning
        
    Returns:
        Dictionary with cleaning statistics
    """
    try:
        original_size = sum(len(str(thread)) for thread in original_threads)
        cleaned_size = sum(len(str(thread)) for thread in cleaned_threads)
        
        original_message_count = sum(len(thread.get('messages', [])) for thread in original_threads)
        cleaned_message_count = sum(len(thread.get('messages', [])) for thread in cleaned_threads)
        
        size_reduction = ((original_size - cleaned_size) / original_size * 100) if original_size > 0 else 0
        
        return {
            'original_threads': len(original_threads),
            'cleaned_threads': len(cleaned_threads),
            'original_messages': original_message_count,
            'cleaned_messages': cleaned_message_count,
            'original_size_bytes': original_size,
            'cleaned_size_bytes': cleaned_size,
            'size_reduction_percent': round(size_reduction, 2),
            'size_reduction_bytes': original_size - cleaned_size
        }
    except Exception as e:
        logger.error(f"Error calculating cleaning stats: {str(e)}")
        return {} 