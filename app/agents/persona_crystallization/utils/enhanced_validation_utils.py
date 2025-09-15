"""
Enhanced validation utilities for enhanced trace data storage.

This module provides validation functions for enhanced trace fields including
psychological analysis and processing context data.
"""

from typing import Dict, Any
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum


class ValidationStatus(Enum):
    """Validation status enumeration"""
    VALID = "valid"
    INVALID = "invalid"


@dataclass
class ValidationResult:
    """Result of enhanced trace data validation"""
    is_valid: bool
    error_message: str = ""
    timestamp: float = field(default_factory=lambda: datetime.now().timestamp())


def validate_enhanced_trace_data(trace_data: dict) -> ValidationResult:
    """
    Validate enhanced trace data fields for storage.
    
    Args:
        trace_data: Dictionary containing enhanced trace fields
        
    Returns:
        ValidationResult with validation status and error message
    """
    if not isinstance(trace_data, dict):
        return ValidationResult(False, "trace_data must be a dictionary")
    
    required_fields = ['psychological_markers', 'processing_metadata', 'enhancement_confidence']
    for field in required_fields:
        if field not in trace_data:
            return ValidationResult(False, f"Missing required field: {field}")
    
    return ValidationResult(True)


def validate_psychological_fields(fields: dict) -> bool:
    """
    Validate psychological analysis fields.
    
    Args:
        fields: Dictionary containing psychological analysis data
        
    Returns:
        bool: True if fields are valid, False otherwise
    """
    if not isinstance(fields, dict):
        return False
    
    required_keys = ['emotional_indicators', 'behavioral_patterns', 'cognitive_style']
    return all(key in fields and isinstance(fields[key], (str, list)) for key in required_keys)


def validate_processing_context(context: dict) -> bool:
    """
    Validate processing context metadata.
    
    Args:
        context: Dictionary containing processing context data
        
    Returns:
        bool: True if context is valid, False otherwise
    """
    if not isinstance(context, dict):
        return False
    
    required_keys = ['processing_timestamp', 'analysis_version', 'data_sources']
    return all(key in context for key in required_keys) and isinstance(context.get('processing_timestamp'), (int, float))
