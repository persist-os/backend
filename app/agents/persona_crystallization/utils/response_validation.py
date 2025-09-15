"""
Response validation utilities for Persona Crystallization System.

This module provides functions to validate and enrich response data
to ensure consistency with frontend expectations.
"""

from typing import List, Dict, Any, Optional, Tuple
from app.models.persona_crystallization import (
    PersonaTrace, CrystallizedInsight, ExtractTracesResponse,
    CrystallizeInsightsResponse, GetInsightsResponse
)


def validate_trace_data(trace: PersonaTrace) -> Tuple[bool, List[str]]:
    """
    Validate a PersonaTrace object for completeness and correctness.
    
    Args:
        trace: PersonaTrace object to validate
        
    Returns:
        Tuple of (is_valid, list_of_errors)
    """
    errors = []
    
    # Check required fields
    if not trace.trace_id:
        errors.append("trace_id is required")
    
    if not trace.verbatim_quote or not trace.verbatim_quote.strip():
        errors.append("verbatim_quote cannot be empty")
    
    if not trace.extracted_insight or not trace.extracted_insight.strip():
        errors.append("extracted_insight cannot be empty")
    
    if not trace.context or not trace.context.strip():
        errors.append("context cannot be empty")
    
    # Check score ranges
    if not 0.0 <= trace.confidence <= 1.0:
        errors.append(f"confidence must be between 0.0 and 1.0, got {trace.confidence}")
    
    if not 0.0 <= trace.temporal_weight <= 1.0:
        errors.append(f"temporal_weight must be between 0.0 and 1.0, got {trace.temporal_weight}")
    
    if not 0.0 <= trace.preference_strength <= 1.0:
        errors.append(f"preference_strength must be between 0.0 and 1.0, got {trace.preference_strength}")
    
    # Check metadata
    if not trace.metadata:
        errors.append("metadata is required")
    else:
        if not trace.metadata.user_id:
            errors.append("metadata.user_id is required")
        
        if not trace.metadata.conversation_id:
            errors.append("metadata.conversation_id is required")
        
        if trace.metadata.context_length <= 0:
            errors.append("metadata.context_length must be positive")
    
    return len(errors) == 0, errors


def validate_insight_data(insight: CrystallizedInsight) -> Tuple[bool, List[str]]:
    """
    Validate a CrystallizedInsight object for completeness and correctness.
    
    Args:
        insight: CrystallizedInsight object to validate
        
    Returns:
        Tuple of (is_valid, list_of_errors)
    """
    errors = []
    
    # Check required fields
    if not insight.insight_id:
        errors.append("insight_id is required")
    
    if not insight.insight_type or not insight.insight_type.strip():
        errors.append("insight_type cannot be empty")
    
    if not insight.crystallized_insight or not insight.crystallized_insight.strip():
        errors.append("crystallized_insight cannot be empty")
    
    if not insight.user_id:
        errors.append("user_id is required")
    
    # Check score ranges
    if not 0.0 <= insight.confidence <= 1.0:
        errors.append(f"confidence must be between 0.0 and 1.0, got {insight.confidence}")
    
    if not 0.0 <= insight.temporal_stability <= 1.0:
        errors.append(f"temporal_stability must be between 0.0 and 1.0, got {insight.temporal_stability}")
    
    # Check supporting traces
    if not insight.supporting_traces:
        errors.append("supporting_traces cannot be empty")
    
    # Check timestamps
    if insight.creation_timestamp <= 0:
        errors.append("creation_timestamp must be positive")
    
    if insight.last_updated <= 0:
        errors.append("last_updated must be positive")
    
    if insight.last_updated < insight.creation_timestamp:
        errors.append("last_updated cannot be before creation_timestamp")
    
    return len(errors) == 0, errors


def enrich_trace_metadata(trace: PersonaTrace, additional_metadata: Optional[Dict[str, Any]] = None) -> PersonaTrace:
    """
    Enrich trace metadata with additional information for frontend consumption.
    
    Args:
        trace: PersonaTrace object to enrich
        additional_metadata: Optional additional metadata to include
        
    Returns:
        Enriched PersonaTrace object
    """
    if additional_metadata:
        # Create a copy to avoid mutating the original
        enriched_trace = trace.copy()
        
        # Add display-friendly metadata
        if 'display_confidence' not in enriched_trace.metadata.dict():
            enriched_trace.metadata.linguistic_markers.extend([
                f"confidence_{int(trace.confidence * 100)}%",
                f"strength_{int(trace.preference_strength * 100)}%"
            ])
        
        return enriched_trace
    
    return trace


def enrich_insight_metadata(insight: CrystallizedInsight, additional_metadata: Optional[Dict[str, Any]] = None) -> CrystallizedInsight:
    """
    Enrich insight metadata with additional information for frontend consumption.
    
    Args:
        insight: CrystallizedInsight object to enrich
        additional_metadata: Optional additional metadata to include
        
    Returns:
        Enriched CrystallizedInsight object
    """
    if additional_metadata:
        # Create a copy to avoid mutating the original
        enriched_insight = insight.copy()
        
        # Add calculated fields that frontend might need
        enriched_insight.cross_pattern_correlations = list(set(enriched_insight.cross_pattern_correlations))
        
        return enriched_insight
    
    return insight


def validate_extract_traces_response(response: ExtractTracesResponse) -> Tuple[bool, List[str]]:
    """
    Validate an ExtractTracesResponse for completeness and frontend compatibility.
    
    Args:
        response: ExtractTracesResponse to validate
        
    Returns:
        Tuple of (is_valid, list_of_errors)
    """
    errors = []
    
    # Validate each trace
    for i, trace in enumerate(response.traces):
        is_valid, trace_errors = validate_trace_data(trace)
        if not is_valid:
            errors.extend([f"trace[{i}]: {error}" for error in trace_errors])
    
    # Validate metadata
    if not response.extraction_metadata:
        errors.append("extraction_metadata is required")
    else:
        required_metadata_fields = [
            "total_messages_analyzed", "traces_found", "average_confidence",
            "trace_types_found", "request_id"
        ]
        for field in required_metadata_fields:
            if field not in response.extraction_metadata:
                errors.append(f"extraction_metadata.{field} is required")
    
    # Validate processing time
    if response.processing_time_ms <= 0:
        errors.append("processing_time_ms must be positive")
    
    return len(errors) == 0, errors


def validate_crystallize_insights_response(response: CrystallizeInsightsResponse) -> Tuple[bool, List[str]]:
    """
    Validate a CrystallizeInsightsResponse for completeness and frontend compatibility.
    
    Args:
        response: CrystallizeInsightsResponse to validate
        
    Returns:
        Tuple of (is_valid, list_of_errors)
    """
    errors = []
    
    # Validate each insight
    for i, insight in enumerate(response.insights):
        is_valid, insight_errors = validate_insight_data(insight)
        if not is_valid:
            errors.extend([f"insight[{i}]: {error}" for error in insight_errors])
    
    # Validate metadata
    if not response.crystallization_metadata:
        errors.append("crystallization_metadata is required")
    else:
        required_metadata_fields = [
            "traces_processed", "insights_created", "insights_updated",
            "total_insights", "request_id"
        ]
        for field in required_metadata_fields:
            if field not in response.crystallization_metadata:
                errors.append(f"crystallization_metadata.{field} is required")
    
    # Validate processing time
    if response.processing_time_ms <= 0:
        errors.append("processing_time_ms must be positive")
    
    return len(errors) == 0, errors


def validate_get_insights_response(response: GetInsightsResponse) -> Tuple[bool, List[str]]:
    """
    Validate a GetInsightsResponse for completeness and frontend compatibility.
    
    Args:
        response: GetInsightsResponse to validate
        
    Returns:
        Tuple of (is_valid, list_of_errors)
    """
    errors = []
    
    # Validate each insight
    for i, insight in enumerate(response.insights):
        is_valid, insight_errors = validate_insight_data(insight)
        if not is_valid:
            errors.extend([f"insight[{i}]: {error}" for error in insight_errors])
    
    # Validate user metadata
    if not response.user_metadata:
        errors.append("user_metadata is required")
    else:
        required_metadata_fields = [
            "total_insights", "most_recent_update", "average_confidence", "stability_score"
        ]
        for field in required_metadata_fields:
            if field not in response.user_metadata:
                errors.append(f"user_metadata.{field} is required")
    
    return len(errors) == 0, errors


def sanitize_response_for_frontend(response_data: Dict[str, Any], response_type: str) -> Dict[str, Any]:
    """
    Sanitize response data to ensure frontend compatibility.
    
    Args:
        response_data: Raw response data
        response_type: Type of response (extract_traces, crystallize_insights, get_insights)
        
    Returns:
        Sanitized response data
    """
    sanitized = response_data.copy()
    
    # Ensure all numeric values are finite
    def sanitize_numeric(obj):
        if isinstance(obj, dict):
            return {k: sanitize_numeric(v) for k, v in obj.items()}
        elif isinstance(obj, list):
            return [sanitize_numeric(item) for item in obj]
        elif isinstance(obj, float):
            if not (0.0 <= obj <= 1.0) and obj != float('inf') and obj != float('-inf'):
                # Clamp confidence and similar scores to valid range
                return max(0.0, min(1.0, obj))
            return obj
        return obj
    
    sanitized = sanitize_numeric(sanitized)
    
    # Add frontend-specific metadata
    if response_type == "extract_traces":
        if "extraction_metadata" in sanitized:
            sanitized["extraction_metadata"]["frontend_version"] = "1.0"
            sanitized["extraction_metadata"]["response_type"] = "extract_traces"
    
    elif response_type == "crystallize_insights":
        if "crystallization_metadata" in sanitized:
            sanitized["crystallization_metadata"]["frontend_version"] = "1.0"
            sanitized["crystallization_metadata"]["response_type"] = "crystallize_insights"
    
    elif response_type == "get_insights":
        if "user_metadata" in sanitized:
            sanitized["user_metadata"]["frontend_version"] = "1.0"
            sanitized["user_metadata"]["response_type"] = "get_insights"
    
    return sanitized
