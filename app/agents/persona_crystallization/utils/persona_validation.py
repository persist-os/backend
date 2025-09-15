"""
Validation utilities for Persona Crystallization endpoints.

This module provides reusable validation functions to ensure request data
meets the requirements for psychological trace extraction and insight crystallization.
"""

from typing import List, Dict, Any, Tuple, Optional
from app.models.persona_crystallization_errors import (
    ValidationError, ConversationDataError
)


def validate_extract_traces_request(
    user_id: str,
    conversation_data: Dict[str, Any],
    request_id: str
) -> None:
    """
    Validate extract traces request parameters.
    
    Args:
        user_id: User ID from request
        conversation_data: Conversation data from request
        request_id: Request ID for error tracking
        
    Raises:
        ValidationError: If validation fails
        ConversationDataError: If conversation data is invalid
    """
    validation_errors = []
    
    # Validate required fields
    if not user_id or not user_id.strip():
        validation_errors.append("user_id is required and cannot be empty")
    
    if not conversation_data:
        validation_errors.append("conversation_data is required")
    
    if validation_errors:
        raise ValidationError(
            detail="Request validation failed",
            field_errors=validation_errors,
            request_id=request_id
        )
    
    # Validate conversation data structure
    _validate_conversation_data(conversation_data, request_id)


def validate_crystallize_insights_request(
    user_id: str,
    min_confidence: float,
    trace_ids: Optional[List[str]],
    request_id: str
) -> None:
    """
    Validate crystallize insights request parameters.
    
    Args:
        user_id: User ID from request
        min_confidence: Minimum confidence threshold
        trace_ids: Optional list of specific trace IDs
        request_id: Request ID for error tracking
        
    Raises:
        ValidationError: If validation fails
    """
    validation_errors = []
    
    # Validate required fields
    if not user_id or not user_id.strip():
        validation_errors.append("user_id is required and cannot be empty")
    
    # Validate confidence threshold
    if not 0.0 <= min_confidence <= 1.0:
        validation_errors.append("Minimum confidence must be between 0.0 and 1.0")
    
    # Validate trace_ids if provided
    if trace_ids is not None:
        if not isinstance(trace_ids, list):
            validation_errors.append("trace_ids must be a list")
        elif len(trace_ids) > 0:
            # Only validate trace ID format if the array is not empty
            # Empty arrays are allowed and mean "use all traces"
            for i, trace_id in enumerate(trace_ids):
                if not isinstance(trace_id, str) or not trace_id.strip():
                    validation_errors.append(f"trace_ids[{i}] must be a non-empty string")
    
    if validation_errors:
        raise ValidationError(
            detail="Request validation failed",
            field_errors=validation_errors,
            request_id=request_id
        )


def validate_get_insights_parameters(
    user_id: str,
    min_confidence: float,
    limit: int,
    request_id: str
) -> None:
    """
    Validate get insights endpoint parameters.
    
    Args:
        user_id: User ID from request
        min_confidence: Minimum confidence threshold
        limit: Maximum number of insights to return
        request_id: Request ID for error tracking
        
    Raises:
        ValidationError: If validation fails
    """
    validation_errors = []
    
    # Validate user_id
    if not user_id or not user_id.strip():
        validation_errors.append("user_id cannot be empty")
    
    # Validate min_confidence
    if not 0.0 <= min_confidence <= 1.0:
        validation_errors.append("Minimum confidence must be between 0.0 and 1.0")
    
    # Validate limit
    if limit <= 0 or limit > 1000:
        validation_errors.append("Limit must be between 1 and 1000")
    
    if validation_errors:
        raise ValidationError(
            detail="Parameter validation failed",
            field_errors=validation_errors,
            request_id=request_id
        )


def _validate_conversation_data(conversation_data: Dict[str, Any], request_id: str) -> None:
    """
    Internal function to validate conversation data structure.
    
    Args:
        conversation_data: Conversation data to validate
        request_id: Request ID for error tracking
        
    Raises:
        ConversationDataError: If conversation data is invalid
    """
    conversation_issues = []
    
    if not isinstance(conversation_data, dict):
        conversation_issues.append("Conversation data must be a dictionary")
    else:
        messages = conversation_data.get('messages', [])
        
        if not isinstance(messages, list):
            conversation_issues.append("Messages must be an array")
        elif not messages:
            conversation_issues.append("Messages array cannot be empty")
        else:
            # Validate message structure
            for i, message in enumerate(messages):
                if not isinstance(message, dict):
                    conversation_issues.append(f"Message {i} must be a dictionary")
                    continue
                
                if 'content' not in message or not message['content']:
                    conversation_issues.append(f"Message {i} must have non-empty content")
                
                if 'role' not in message:
                    conversation_issues.append(f"Message {i} must have a role")
        
        # Check for conversation_id
        if 'conversation_id' not in conversation_data:
            conversation_issues.append("conversation_id is recommended for tracking")
    
    if conversation_issues:
        raise ConversationDataError(
            detail="Invalid conversation data format",
            conversation_issues=conversation_issues,
            request_id=request_id
        )
