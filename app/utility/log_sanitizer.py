"""
Log Sanitizer Utility

Provides functions to sanitize sensitive user data from logs to protect privacy.
"""
import hashlib
from typing import Any, Dict, List, Optional


def hash_user_id(user_id: str) -> str:
    """
    Create a consistent hash of user_id for logging purposes.
    
    Args:
        user_id: The user ID to hash
        
    Returns:
        First 8 characters of SHA256 hash
    """
    if not user_id:
        return "unknown"
    return hashlib.sha256(user_id.encode()).hexdigest()[:8]


def truncate_text(text: str, max_length: int = 50) -> str:
    """
    Truncate text to a maximum length for logging.
    
    Args:
        text: The text to truncate
        max_length: Maximum length before truncation
        
    Returns:
        Truncated text with ellipsis if needed
    """
    if not text:
        return ""
    if len(text) <= max_length:
        return text
    return text[:max_length] + "..."


def sanitize_query(query: str) -> str:
    """
    Sanitize user query for logging - only show length, not content.
    
    Args:
        query: The user query
        
    Returns:
        Safe representation of the query
    """
    if not query:
        return "<empty>"
    return f"<{len(query)} chars>"


def sanitize_request_data(request_dict: Dict[str, Any]) -> Dict[str, Any]:
    """
    Sanitize request data for logging, removing or masking sensitive fields.
    
    Args:
        request_dict: The request dictionary
        
    Returns:
        Sanitized dictionary safe for logging
    """
    # Fields that should be completely removed
    sensitive_fields = [
        'query',  # User's actual message content
        'user_id',  # Actual user ID
        'session_id',  # Session identifier
        'notepad_context',  # User's notepad content
        'content_context',  # User's content
        'file_attachments',  # User's files
        'user_context',  # User's context
    ]
    
    # Create a sanitized copy
    sanitized = {}
    
    for key, value in request_dict.items():
        if key in sensitive_fields:
            if key == 'query':
                sanitized[key] = sanitize_query(value)
            elif key == 'user_id':
                sanitized[key] = hash_user_id(value) if value else None
            elif key == 'session_id':
                sanitized[key] = "<redacted>" if value else None
            elif key in ['notepad_context', 'content_context', 'user_context']:
                sanitized[key] = "<present>" if value else None
            elif key == 'file_attachments':
                sanitized[key] = f"<{len(value)} files>" if value else None
        else:
            # Keep non-sensitive fields
            sanitized[key] = value
    
    return sanitized


def log_request_metadata(
    component: str,
    event: str,
    user_id: Optional[str] = None,
    has_session: bool = False,
    has_context: bool = False,
    query_length: int = 0,
    **kwargs
) -> Dict[str, Any]:
    """
    Create a sanitized log entry for request metadata.
    
    Args:
        component: Component name
        event: Event name
        user_id: Optional user ID (will be hashed)
        has_session: Whether a session exists
        has_context: Whether context is present
        query_length: Length of user query
        **kwargs: Additional non-sensitive metadata
        
    Returns:
        Sanitized log dictionary
    """
    log_entry = {
        "component": component,
        "event": event,
    }
    
    if user_id:
        log_entry["user_hash"] = hash_user_id(user_id)
    
    if has_session:
        log_entry["has_session"] = True
        
    if has_context:
        log_entry["has_context"] = True
        
    if query_length > 0:
        log_entry["query_length"] = query_length
    
    # Add any additional non-sensitive metadata
    log_entry.update(kwargs)
    
    return log_entry


def sanitize_user_id_for_log(user_id: str) -> str:
    """
    Create a consistent but privacy-preserving representation of user_id.
    Shows only the first 8 chars of the hash for correlation in logs.
    
    Args:
        user_id: The user ID
        
    Returns:
        Hashed user ID prefix
    """
    return hash_user_id(user_id)


def sanitize_exception(
    exception: Exception,
    user_id: Optional[str] = None,
    sanitize_message: bool = True
) -> str:
    """
    Sanitize exception message to remove PII before logging.
    
    Args:
        exception: The exception to sanitize
        user_id: Optional user ID to remove from message
        sanitize_message: Whether to sanitize the exception message
        
    Returns:
        Sanitized error message safe for logging
    """
    error_message = str(exception)
    
    if not sanitize_message:
        return error_message
    
    # Remove user_id if present in message
    if user_id and user_id in error_message:
        error_message = error_message.replace(user_id, hash_user_id(user_id))
    
    # Remove common PII patterns
    import re
    # Remove email addresses
    error_message = re.sub(r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b', '<email>', error_message)
    # Remove potential user IDs (long alphanumeric strings)
    error_message = re.sub(r'\b[a-zA-Z0-9]{20,}\b', '<id>', error_message)
    
    return error_message


def safe_log_error(
    logger,
    message: str,
    exception: Optional[Exception] = None,
    user_id: Optional[str] = None,
    include_stack_trace: bool = False
) -> None:
    """
    Safely log an error with automatic PII sanitization.
    
    Args:
        logger: Logger instance to use
        message: Error message (will sanitize user_id if present)
        exception: Optional exception to log
        user_id: Optional user ID to sanitize in message
        include_stack_trace: Whether to include stack trace (use sparingly)
    """
    # Sanitize user_id in message
    if user_id:
        user_hash = hash_user_id(user_id)
        message = message.replace(user_id, user_hash)
    
    # Sanitize exception if provided
    if exception:
        sanitized_error = sanitize_exception(exception, user_id=user_id)
        full_message = f"{message}: {sanitized_error}"
    else:
        full_message = message
    
    # Log with or without stack trace
    if include_stack_trace and exception:
        logger.error(full_message, exc_info=True)
    else:
        logger.error(full_message)

