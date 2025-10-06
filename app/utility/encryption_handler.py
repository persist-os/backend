"""
Backend Encryption Handler

For zero-knowledge encryption architecture:
- Frontend encrypts data before storing in Convex
- Frontend decrypts data when displaying to user
- Backend receives DECRYPTED data from frontend for AI processing

This handler provides utilities for the backend to work with
the encrypted data architecture without needing the encryption keys.
"""

from typing import Dict, Any, List, Optional
from agno.utils.log import logger


class EncryptionHandler:
    """
    Handler for working with encrypted data in the backend.
    
    In the zero-knowledge architecture:
    1. Frontend encrypts sensitive data before storing
    2. Frontend decrypts data when needed for processing
    3. Frontend sends DECRYPTED data to backend for AI operations
    4. Backend never stores or accesses encrypted data directly
    """
    
    @staticmethod
    def is_encrypted_marker(value: str) -> bool:
        """
        Check if a string has the encrypted data marker.
        This is a basic heuristic - encrypted values are base64 and longer.
        
        Args:
            value: String to check
            
        Returns:
            bool: True if likely encrypted
        """
        if not value or len(value) < 40:
            return False
        
        # Check if it looks like base64
        import re
        base64_pattern = re.compile(r'^[A-Za-z0-9+/]+={0,2}$')
        return bool(base64_pattern.match(value))
    
    @staticmethod
    def validate_decrypted_data(data: Dict[str, Any], required_fields: List[str]) -> bool:
        """
        Validate that data has been decrypted before processing.
        
        Args:
            data: Data dictionary to validate
            required_fields: Fields that must be present and decrypted
            
        Returns:
            bool: True if all required fields are decrypted
            
        Raises:
            ValueError: If encrypted data is detected
        """
        for field in required_fields:
            if field not in data:
                raise ValueError(f"Missing required field: {field}")
            
            value = data[field]
            if isinstance(value, str) and EncryptionHandler.is_encrypted_marker(value):
                raise ValueError(
                    f"Field '{field}' appears to be encrypted. "
                    "Frontend must decrypt data before sending to backend."
                )
        
        return True
    
    @staticmethod
    def prepare_for_ai_processing(data: Dict[str, Any], fields: List[str]) -> str:
        """
        Prepare decrypted data for AI processing.
        
        Args:
            data: Decrypted data dictionary
            fields: Fields to include in AI prompt
            
        Returns:
            str: Formatted string for AI processing
        """
        # Validate data is decrypted
        EncryptionHandler.validate_decrypted_data(data, fields)
        
        # Format for AI processing
        formatted_parts = []
        for field in fields:
            if field in data and data[field]:
                formatted_parts.append(f"{field}: {data[field]}")
        
        return "\n".join(formatted_parts)
    
    @staticmethod
    def log_encrypted_data_access(user_id: str, operation: str, data_type: str):
        """
        Log access to encrypted data for audit purposes.
        
        Args:
            user_id: User ID accessing the data
            operation: Operation being performed (e.g., 'ai_processing', 'search')
            data_type: Type of data (e.g., 'note', 'message')
        """
        logger.info(
            f"Encrypted data access",
            extra={
                "user_id": user_id,
                "operation": operation,
                "data_type": data_type,
            }
        )


def handle_encrypted_note_for_ai(note_data: Dict[str, Any], user_id: str) -> str:
    """
    Process an encrypted note for AI operations.
    Frontend must decrypt note data before calling backend.
    
    Args:
        note_data: Note data with decrypted fields
        user_id: User ID for audit logging
        
    Returns:
        str: Formatted note content for AI processing
        
    Raises:
        ValueError: If data appears to be encrypted
    """
    handler = EncryptionHandler()
    
    # Validate that sensitive fields are decrypted
    handler.validate_decrypted_data(note_data, ['title', 'content'])
    
    # Log access
    handler.log_encrypted_data_access(user_id, 'ai_processing', 'note')
    
    # Format for AI
    return handler.prepare_for_ai_processing(note_data, ['title', 'content'])


def handle_encrypted_message_for_ai(message_data: Dict[str, Any], user_id: str) -> str:
    """
    Process an encrypted message for AI operations.
    Frontend must decrypt message data before calling backend.
    
    Args:
        message_data: Message data with decrypted fields
        user_id: User ID for audit logging
        
    Returns:
        str: Formatted message content for AI processing
        
    Raises:
        ValueError: If data appears to be encrypted
    """
    handler = EncryptionHandler()
    
    # Validate that content is decrypted
    handler.validate_decrypted_data(message_data, ['content'])
    
    # Log access
    handler.log_encrypted_data_access(user_id, 'ai_processing', 'message')
    
    # Return formatted content
    return message_data['content']


# Example usage in chat endpoint
def process_chat_with_encrypted_context(
    user_message: str,
    context_notes: List[Dict[str, Any]],
    user_id: str
) -> str:
    """
    Example: Process chat with encrypted notes as context.
    
    Flow:
    1. Frontend fetches encrypted notes from Convex
    2. Frontend decrypts notes locally
    3. Frontend sends decrypted notes to backend
    4. Backend validates decryption and processes
    
    Args:
        user_message: User's message (not encrypted)
        context_notes: List of notes (already decrypted by frontend)
        user_id: User ID
        
    Returns:
        str: Formatted context for AI
    """
    handler = EncryptionHandler()
    
    context_parts = [f"User message: {user_message}"]
    
    # Process each note
    for note in context_notes:
        try:
            note_content = handle_encrypted_note_for_ai(note, user_id)
            context_parts.append(f"Note context:\n{note_content}")
        except ValueError as e:
            logger.error(f"Skipping encrypted note: {e}")
            # Skip notes that weren't properly decrypted
            continue
    
    return "\n\n".join(context_parts)

