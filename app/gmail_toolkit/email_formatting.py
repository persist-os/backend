"""
Email Formatting Utilities

Provides validation, sanitization, and formatting utilities for email content
to ensure emails are never sent with broken formatting.
"""

import re
import logging
from typing import Tuple, Optional
from html.parser import HTMLParser
from html import unescape

logger = logging.getLogger(__name__)


class HTMLValidator(HTMLParser):
    """HTML parser to validate HTML structure."""
    
    def __init__(self):
        super().__init__()
        self.errors = []
        self.tag_stack = []
    
    def handle_starttag(self, tag, attrs):
        # Track self-closing tags
        self_closing_tags = {'br', 'hr', 'img', 'input', 'meta', 'link', 'area', 'base', 'col', 'embed', 'source', 'track', 'wbr'}
        if tag.lower() not in self_closing_tags:
            self.tag_stack.append(tag.lower())
    
    def handle_endtag(self, tag):
        tag_lower = tag.lower()
        if self.tag_stack and self.tag_stack[-1] == tag_lower:
            self.tag_stack.pop()
        elif tag_lower in self.tag_stack:
            # Mismatched tag
            self.errors.append(f"Mismatched tag: </{tag}>")
            # Try to fix by removing from stack
            if tag_lower in self.tag_stack:
                self.tag_stack.remove(tag_lower)
        else:
            self.errors.append(f"Unexpected closing tag: </{tag}>")
    
    def error(self, message):
        self.errors.append(message)


def validate_email_address(email: str) -> Tuple[bool, Optional[str]]:
    """
    Validate email address format.
    
    Args:
        email: Email address to validate
    
    Returns:
        (is_valid, error_message)
    """
    if not email or not email.strip():
        return False, "Email address is empty"
    
    email = email.strip()
    
    # Basic email regex pattern
    pattern = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
    
    if not re.match(pattern, email):
        return False, f"Invalid email address format: {email}"
    
    # Additional checks
    if len(email) > 254:  # RFC 5321 limit
        return False, "Email address exceeds maximum length (254 characters)"
    
    if email.count('@') != 1:
        return False, "Email address must contain exactly one @ symbol"
    
    local_part, domain = email.split('@')
    if len(local_part) > 64:  # RFC 5321 limit
        return False, "Email local part exceeds maximum length (64 characters)"
    
    return True, None


def detect_html_content(body: str) -> bool:
    """
    Detect if body content contains HTML tags.
    
    Args:
        body: Email body content
    
    Returns:
        True if HTML detected, False if plain text
    """
    if not body or not body.strip():
        return False
    
    # Check for HTML tags
    html_tag_pattern = r'<[^>]+>'
    has_html_tags = bool(re.search(html_tag_pattern, body))
    
    if not has_html_tags:
        return False
    
    # Additional check: look for common HTML entities
    html_entities = ['&nbsp;', '&amp;', '&lt;', '&gt;', '&quot;', '&#39;']
    has_entities = any(entity in body for entity in html_entities)
    
    return has_html_tags or has_entities


def sanitize_html(html_body: str) -> str:
    """
    Sanitize HTML content by removing dangerous elements.
    
    Args:
        html_body: HTML content to sanitize
    
    Returns:
        Sanitized HTML content
    """
    if not html_body:
        return ""
    
    # Remove script tags and content
    sanitized = re.sub(
        r'<script[^>]*>.*?</script>',
        '',
        html_body,
        flags=re.IGNORECASE | re.DOTALL
    )
    
    # Remove style tags with potentially dangerous content
    sanitized = re.sub(
        r'<style[^>]*>.*?</style>',
        '',
        sanitized,
        flags=re.IGNORECASE | re.DOTALL
    )
    
    # Remove event handlers (onclick, onerror, etc.)
    sanitized = re.sub(r'\s*on\w+\s*=\s*["\'][^"\']*["\']', '', sanitized, flags=re.IGNORECASE)
    
    # Remove javascript: URLs
    sanitized = re.sub(r'javascript:\s*[^\s"\'<>]*', '', sanitized, flags=re.IGNORECASE)
    
    # Remove data: URLs that might contain scripts
    sanitized = re.sub(r'data:\s*text/html[^;]*;base64[^"\'<>]*', '', sanitized, flags=re.IGNORECASE)
    
    return sanitized


def validate_html_structure(html_body: str) -> Tuple[bool, Optional[str]]:
    """
    Validate HTML structure for common issues.
    
    Args:
        html_body: HTML content to validate
    
    Returns:
        (is_valid, error_message)
    """
    if not html_body:
        return True, None
    
    try:
        parser = HTMLValidator()
        parser.feed(html_body)
        
        if parser.errors:
            # Log errors but don't fail - email clients are forgiving
            logger.warning(f"HTML validation warnings: {parser.errors}")
        
        # Check for unclosed tags
        if parser.tag_stack:
            unclosed_tags = ', '.join(parser.tag_stack)
            return False, f"Unclosed HTML tags detected: {unclosed_tags}"
        
        return True, None
    
    except Exception as e:
        logger.warning(f"HTML validation error: {str(e)}")
        # Don't fail on validation errors - email clients handle malformed HTML
        return True, None


def validate_and_prepare_email_body(body: str, is_html: Optional[bool] = None) -> Tuple[str, bool, Optional[str]]:
    """
    Validate and prepare email body for sending.
    
    Args:
        body: Email body content
        is_html: Optional flag indicating if body is HTML (auto-detected if None)
    
    Returns:
        (prepared_body, is_html_content, error_message)
    """
    if not body or not body.strip():
        return "", False, "Email body is empty"
    
    # Auto-detect HTML if not specified
    if is_html is None:
        is_html_content = detect_html_content(body)
    else:
        is_html_content = is_html
    
    # Sanitize HTML if detected
    if is_html_content:
        sanitized_body = sanitize_html(body)
        
        # Validate HTML structure
        is_valid, error_msg = validate_html_structure(sanitized_body)
        if not is_valid:
            logger.warning(f"HTML validation warning: {error_msg}. Proceeding with sanitized HTML.")
        
        return sanitized_body, True, None
    else:
        # Plain text - return as-is
        return body.strip(), False, None


def validate_email_body_length(body: str, max_size_mb: int = 25) -> Tuple[bool, Optional[str]]:
    """
    Validate email body length against Gmail's limit.
    
    Args:
        body: Email body content
        max_size_mb: Maximum size in MB (Gmail limit is 25MB)
    
    Returns:
        (is_valid, error_message)
    """
    if not body:
        return True, None
    
    # Calculate size in bytes (UTF-8 encoding)
    body_bytes = len(body.encode('utf-8'))
    max_bytes = max_size_mb * 1024 * 1024
    
    if body_bytes > max_bytes:
        size_mb = body_bytes / (1024 * 1024)
        return False, f"Email body exceeds size limit ({size_mb:.2f}MB > {max_size_mb}MB)"
    
    return True, None

