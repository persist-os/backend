"""
Input validation for chat agent.

Validates and sanitizes user inputs to ensure data integrity and security.
"""

from typing import Tuple, Optional


def validate_chat_inputs(
    user_id: str,
    session_id: Optional[str]
) -> Tuple[str, Optional[str]]:
    """
    Validate and sanitize chat inputs.
    
    Args:
        user_id: User identifier (must be non-empty string)
        session_id: Optional session identifier (must be non-empty string if provided)
        
    Returns:
        Tuple of (sanitized_user_id, sanitized_session_id)
        
    Raises:
        ValueError: If inputs are invalid
    """
    # Validate user_id
    if not isinstance(user_id, str) or not user_id.strip():
        raise ValueError("user_id must be a non-empty string")
    safe_user_id = user_id.strip()
    
    # Validate session_id if provided
    safe_session_id = None
    if session_id is not None:
        if not isinstance(session_id, str) or not session_id.strip():
            raise ValueError("session_id must be a non-empty string when provided")
        safe_session_id = session_id.strip()
    
    return safe_user_id, safe_session_id
