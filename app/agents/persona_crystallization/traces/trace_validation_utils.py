"""
Trace Validation Utilities for Persona Crystallization System.

This module provides validation functions for PersonaTrace objects and
trace data structures, following established patterns from response_validation.py.

# Aligned with current schema and provides specific trace validation functionality
"""

import re
from typing import List, Dict, Any, Tuple, Optional
from app.models.persona_crystallization import PersonaTrace, TraceType


def validate_trace_data(trace_data: Dict[str, Any]) -> List[str]:
    """
    Validate trace data before creating PersonaTrace objects.
    
    Args:
        trace_data: Dictionary containing trace fields
        
    Returns:
        List of validation error messages (empty if valid)
    """
    errors = []
    
    # Required fields validation
    required_fields = [
        'trace_type', 'verbatim_quote', 'extracted_insight', 
        'confidence', 'context', 'temporal_weight', 'preference_strength'
    ]
    
    for field in required_fields:
        if field not in trace_data:
            errors.append(f"Missing required field: {field}")
        elif trace_data[field] is None:
            errors.append(f"Field {field} cannot be None")
    
    # Type validation
    if 'trace_type' in trace_data:
        valid_types = [t.value for t in TraceType]
        if trace_data['trace_type'] not in valid_types:
            errors.append(f"Invalid trace type: {trace_data['trace_type']}. Must be one of: {valid_types}")
    
    # Numeric fields validation
    numeric_fields = ['confidence', 'temporal_weight', 'preference_strength']
    for field in numeric_fields:
        if field in trace_data:
            value = trace_data[field]
            if not isinstance(value, (int, float)):
                errors.append(f"Field {field} must be a number")
            elif not 0.0 <= value <= 1.0:
                errors.append(f"Field {field} must be between 0.0 and 1.0")
    
    # String fields validation
    string_fields = ['verbatim_quote', 'extracted_insight', 'context']
    for field in string_fields:
        if field in trace_data:
            value = trace_data[field]
            if not isinstance(value, str):
                errors.append(f"Field {field} must be a string")
            elif len(value.strip()) == 0:
                errors.append(f"Field {field} cannot be empty")
    
    return errors


def validate_trace_for_convex(trace: PersonaTrace) -> bool:
    """
    Validate that a PersonaTrace object is compatible with Convex schema.
    
    Args:
        trace: PersonaTrace object to validate
        
    Returns:
        bool: True if valid for Convex storage
    """
    try:
        # Check required fields
        if not trace.trace_id or not isinstance(trace.trace_id, str):
            print(f"[TraceValidation] Invalid trace_id: {trace.trace_id}")
            return False
        
        if not trace.trace_type or trace.trace_type not in TraceType:
            print(f"[TraceValidation] Invalid trace_type: {trace.trace_type}")
            return False
        
        if not trace.verbatim_quote or not isinstance(trace.verbatim_quote, str):
            print(f"[TraceValidation] Invalid verbatim_quote: {trace.verbatim_quote}")
            return False
        
        if not trace.extracted_insight or not isinstance(trace.extracted_insight, str):
            print(f"[TraceValidation] Invalid extracted_insight: {trace.extracted_insight}")
            return False
        
        # Check numeric ranges
        if not (0.0 <= trace.confidence <= 1.0):
            print(f"[TraceValidation] Invalid confidence: {trace.confidence}")
            return False
        
        if not (0.0 <= trace.temporal_weight <= 1.0):
            print(f"[TraceValidation] Invalid temporal_weight: {trace.temporal_weight}")
            return False
        
        if not (0.0 <= trace.preference_strength <= 1.0):
            print(f"[TraceValidation] Invalid preference_strength: {trace.preference_strength}")
            return False
        
        # Check metadata
        if not trace.metadata or not trace.metadata.user_id:
            print(f"[TraceValidation] Invalid metadata: {trace.metadata}")
            return False
        
        # Check user_id and conversation_id at trace level
        if not trace.user_id or not isinstance(trace.user_id, str):
            print(f"[TraceValidation] Invalid user_id: {trace.user_id}")
            return False
            
        if not trace.conversation_id or not isinstance(trace.conversation_id, str):
            print(f"[TraceValidation] Invalid conversation_id: {trace.conversation_id}")
            return False
        
        # Validate optional fields if present (0.0-1.0 range)
        optional_score_fields = [
            'behavioral_consistency', 'contextual_relevance', 'crystallization_priority',
            'quality_score'
        ]
        
        for field_name in optional_score_fields:
            field_value = getattr(trace, field_name, None)
            if field_value is not None:
                if not isinstance(field_value, (int, float)) or not (0.0 <= field_value <= 1.0):
                    print(f"[TraceValidation] Invalid {field_name}: {field_value}")
                    return False
        
        # Validate source_message_index (can be any non-negative float)
        if trace.source_message_index is not None:
            if not isinstance(trace.source_message_index, (int, float)) or trace.source_message_index < 0:
                print(f"[TraceValidation] Invalid source_message_index: {trace.source_message_index}")
                return False
        
        # Validate emotional_valence if present
        if trace.emotional_valence is not None:
            if not isinstance(trace.emotional_valence, (int, float)) or not (-1.0 <= trace.emotional_valence <= 1.0):
                print(f"[TraceValidation] Invalid emotional_valence: {trace.emotional_valence}")
                return False
        
        # Validate lists if present
        if trace.semantic_tags is not None:
            if not isinstance(trace.semantic_tags, list) or not all(isinstance(tag, str) for tag in trace.semantic_tags):
                print(f"[TraceValidation] Invalid semantic_tags: {trace.semantic_tags}")
                return False
        
        if trace.contradiction_flags is not None:
            if not isinstance(trace.contradiction_flags, list) or not all(isinstance(flag, str) for flag in trace.contradiction_flags):
                print(f"[TraceValidation] Invalid contradiction_flags: {trace.contradiction_flags}")
                return False
        
        return True
        
    except Exception as e:
        print(f"[TraceValidation] Error validating trace: {str(e)}")
        return False


def validate_trace_id_format(trace_id: str) -> bool:
    """
    Validate that a trace ID follows the standardized format.
    
    Expected format: trace_{timestamp_sec}_{user_hash}_{unique_id}
    - timestamp_sec: 10-digit Unix timestamp in seconds
    - user_hash: 8-character hexadecimal string
    - unique_id: 8-character hexadecimal string
    
    Args:
        trace_id: Trace ID to validate
        
    Returns:
        bool: True if format is valid
    """
    # Pattern: trace_ + 10 digits + _ + 8 hex chars + _ + 8 hex chars
    pattern = r'^trace_\d{10}_[a-f0-9]{8}_[a-f0-9]{8}$'
    return bool(re.match(pattern, trace_id))


def validate_conversation_structure(conversation_data: Dict[str, Any]) -> Tuple[bool, List[str]]:
    """
    Validate conversation data structure for trace extraction.
    
    Args:
        conversation_data: Dictionary containing conversation and messages
        
    Returns:
        Tuple of (is_valid, list_of_warnings)
    """
    warnings = []
    
    if not isinstance(conversation_data, dict):
        return False, ["Conversation data must be a dictionary"]
    
    messages = conversation_data.get('messages', [])
    if not isinstance(messages, list):
        return False, ["Messages must be a list"]
    
    if len(messages) == 0:
        warnings.append("No messages found in conversation")
    
    # Validate individual messages
    for i, message in enumerate(messages):
        if not isinstance(message, dict):
            warnings.append(f"Message {i} is not a dictionary")
            continue
            
        if 'content' not in message:
            warnings.append(f"Message {i} missing content field")
        elif not isinstance(message['content'], str):
            warnings.append(f"Message {i} content is not a string")
        elif len(message['content'].strip()) == 0:
            warnings.append(f"Message {i} has empty content")
    
    return True, warnings
