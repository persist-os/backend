"""
Comprehensive validation utilities for insight crystallization.

This module consolidates validation logic for crystallization requests,
traces, insights, and related data structures.
"""

import logging
from typing import List, Dict, Any, Tuple, Optional
from app.models.persona_crystallization import PersonaTrace, CrystallizedInsight
from app.agents.persona_crystallization.utils.response_validation import validate_trace_data, validate_insight_data

# All validation functions reviewed to ensure valid traces are never filtered out


logger = logging.getLogger(__name__)


def validate_crystallization_request(
    user_id: str,
    trace_ids: Optional[List[str]] = None,
    min_confidence: float = 0.3
) -> Tuple[bool, List[str]]:
    """
    Validate crystallization request parameters.
    
    Args:
        user_id: User ID from request
        trace_ids: Optional list of specific trace IDs to crystallize
        min_confidence: Minimum confidence threshold
        
    Returns:
        Tuple of (is_valid, list_of_errors)
    """
    errors = []
    
    # Validate user_id
    if not user_id or not isinstance(user_id, str) or len(user_id.strip()) == 0:
        errors.append("user_id is required and cannot be empty")
    
    # Validate trace_ids if provided
    if trace_ids is not None:
        if not isinstance(trace_ids, list):
            errors.append("trace_ids must be a list")
        else:
            # Empty arrays are allowed - they trigger all-traces crystallization
            for i, trace_id in enumerate(trace_ids):
                if not isinstance(trace_id, str) or not trace_id.strip():
                    errors.append(f"trace_ids[{i}] must be a non-empty string")
    
    # Validate min_confidence
    if not isinstance(min_confidence, (int, float)):
        errors.append("min_confidence must be a number")
    elif not 0.0 <= min_confidence <= 1.0:
        errors.append("min_confidence must be between 0.0 and 1.0")
    
    return len(errors) == 0, errors


def validate_trace_list(traces: List[PersonaTrace], min_traces: int = 2) -> Tuple[bool, List[str]]:
    """
    Validate a list of traces for crystallization.
    
    Args:
        traces: List of PersonaTrace objects to validate
        min_traces: Minimum number of traces required
        
    Returns:
        Tuple of (is_valid, list_of_errors)
    """
    errors = []
    
    if not traces:
        errors.append("traces list cannot be empty")
        return False, errors
    
    if len(traces) < min_traces:
        errors.append(f"at least {min_traces} traces required for crystallization")
    
    # Validate each trace
    for i, trace in enumerate(traces):
        is_valid, trace_errors = validate_trace_data(trace)
        if not is_valid:
            for error in trace_errors:
                errors.append(f"trace[{i}]: {error}")
    
    # Check for duplicate trace IDs
    trace_ids = [trace.trace_id for trace in traces]
    if len(trace_ids) != len(set(trace_ids)):
        errors.append("duplicate trace IDs found in traces list")
    
    return len(errors) == 0, errors


def validate_insight_for_crystallization(
    insight: CrystallizedInsight,
    is_update: bool = False,
    max_supporting_traces: int = 100,
    max_evolution_history: int = 50
) -> Tuple[bool, List[str]]:
    """
    Validate a crystallized insight with crystallization-specific rules.
    
    Args:
        insight: CrystallizedInsight object to validate
        is_update: Whether this is an update operation
        max_supporting_traces: Maximum allowed supporting traces
        max_evolution_history: Maximum allowed evolution history entries
        
    Returns:
        Tuple of (is_valid, list_of_errors)
    """
    # Use existing validation from response_validation
    is_valid, errors = validate_insight_data(insight)
    
    # Add crystallization-specific validation
    if len(insight.supporting_traces) > max_supporting_traces:
        errors.append(f"too many supporting traces: {len(insight.supporting_traces)} > {max_supporting_traces}")
    
    if len(insight.evolution_history) > max_evolution_history:
        errors.append(f"evolution history too long: {len(insight.evolution_history)} > {max_evolution_history}")
    
    # Validate temporal stability
    if not 0.0 <= insight.temporal_stability <= 1.0:
        errors.append(f"temporal_stability must be between 0.0 and 1.0, got {insight.temporal_stability}")
    
    # For updates, ensure insight has history
    if is_update and not insight.evolution_history:
        errors.append("updated insights should have evolution history")
    
    return len(errors) == 0, errors


def validate_confidence_thresholds(
    min_confidence: float,
    max_confidence: float = 0.95,
    quality_update_threshold: float = 0.5
) -> Tuple[bool, List[str]]:
    """
    Validate confidence threshold settings.
    
    Args:
        min_confidence: Minimum confidence threshold
        max_confidence: Maximum confidence threshold
        quality_update_threshold: Minimum improvement for updates
        
    Returns:
        Tuple of (is_valid, list_of_errors)
    """
    errors = []
    
    if not 0.0 <= min_confidence <= 1.0:
        errors.append(f"min_confidence must be between 0.0 and 1.0, got {min_confidence}")
    
    if not 0.0 <= max_confidence <= 1.0:
        errors.append(f"max_confidence must be between 0.0 and 1.0, got {max_confidence}")
    
    if not 0.0 <= quality_update_threshold <= 1.0:
        errors.append(f"quality_update_threshold must be between 0.0 and 1.0, got {quality_update_threshold}")
    
    if min_confidence >= max_confidence:
        errors.append("min_confidence must be less than max_confidence")
    
    return len(errors) == 0, errors


def validate_similarity_threshold(threshold: float) -> Tuple[bool, List[str]]:
    """
    Validate similarity threshold value.
    
    Args:
        threshold: Similarity threshold to validate
        
    Returns:
        Tuple of (is_valid, list_of_errors)
    """
    errors = []
    
    if not isinstance(threshold, (int, float)):
        errors.append("similarity threshold must be a number")
    elif not 0.0 <= threshold <= 1.0:
        errors.append(f"similarity threshold must be between 0.0 and 1.0, got {threshold}")
    
    return len(errors) == 0, errors


def validate_service_configuration(config: Dict[str, Any]) -> Tuple[bool, List[str]]:
    """
    Validate service configuration parameters.
    
    Args:
        config: Configuration dictionary to validate
        
    Returns:
        Tuple of (is_valid, list_of_errors)
    """
    errors = []
    required_fields = [
        "min_traces_for_insight",
        "similarity_threshold",
        "contradiction_threshold",
        "min_confidence_threshold",
        "max_confidence_threshold"
    ]
    
    for field in required_fields:
        if field not in config:
            errors.append(f"missing required configuration field: {field}")
        elif not isinstance(config[field], (int, float)):
            errors.append(f"{field} must be a number")
    
    # Validate specific threshold ranges
    threshold_fields = [
        ("similarity_threshold", 0.0, 1.0),
        ("contradiction_threshold", 0.0, 1.0),
        ("min_confidence_threshold", 0.0, 1.0),
        ("max_confidence_threshold", 0.0, 1.0)
    ]
    
    for field, min_val, max_val in threshold_fields:
        if field in config:
            value = config[field]
            if not min_val <= value <= max_val:
                errors.append(f"{field} must be between {min_val} and {max_val}, got {value}")
    
    # Validate logical relationships
    if ("min_confidence_threshold" in config and 
        "max_confidence_threshold" in config and
        config["min_confidence_threshold"] >= config["max_confidence_threshold"]):
        errors.append("min_confidence_threshold must be less than max_confidence_threshold")
    
    return len(errors) == 0, errors


def log_validation_errors(errors: List[str], context: str = "validation") -> None:
    """
    Log validation errors in a consistent format.
    
    Args:
        errors: List of validation error messages
        context: Context string for the validation
    """
    if errors:
        logger.warning(f"Validation failed for {context}:")
        for i, error in enumerate(errors, 1):
            logger.warning(f"  {i}. {error}")


def create_validation_summary(
    total_items: int,
    valid_items: int,
    errors: List[str]
) -> Dict[str, Any]:
    """
    Create a validation summary dictionary.
    
    Args:
        total_items: Total number of items validated
        valid_items: Number of valid items
        errors: List of validation errors
        
    Returns:
        Dictionary containing validation summary
    """
    return {
        "total_items": total_items,
        "valid_items": valid_items,
        "invalid_items": total_items - valid_items,
        "success_rate": valid_items / total_items if total_items > 0 else 0.0,
        "errors": errors,
        "has_errors": len(errors) > 0
    }
