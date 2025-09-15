"""
Response utilities for Persona Crystallization endpoints.

This module provides helpers for creating consistent response metadata
and handling response validation across persona crystallization endpoints.
"""

from typing import Dict, Any, List
from datetime import datetime
from app.models.persona_crystallization import PersonaTrace, CrystallizedInsight


def create_extraction_metadata(
    messages: List[Dict[str, Any]],
    extracted_traces: List[PersonaTrace],
    session_id: str,
    request_id: str
) -> Dict[str, Any]:
    """
    Create metadata for trace extraction responses.
    
    Args:
        messages: List of conversation messages analyzed
        extracted_traces: List of extracted psychological traces
        session_id: Session ID for tracking
        request_id: Request ID for tracking
        
    Returns:
        Dictionary containing extraction metadata
    """
    return {
        "total_messages_analyzed": len(messages),
        "traces_found": len(extracted_traces),
        "average_confidence": (
            sum(trace.confidence for trace in extracted_traces) / len(extracted_traces)
            if extracted_traces else 0.0
        ),
        "trace_types_found": list(set(trace.trace_type.value for trace in extracted_traces)),
        "session_id": session_id,
        "request_id": request_id
    }


def create_crystallization_metadata(
    trace_ids: List[str],
    new_insights: List[CrystallizedInsight],
    updated_insights: List[CrystallizedInsight],
    pattern_correlations: List[Dict[str, Any]],
    contradiction_analysis: List[Dict[str, Any]],
    processing_metadata: Dict[str, Any],
    request_id: str
) -> Dict[str, Any]:
    """
    Create metadata for insight crystallization responses.
    
    Args:
        trace_ids: List of trace IDs processed (or None for all traces)
        new_insights: List of newly created insights
        updated_insights: List of updated insights
        pattern_correlations: List of pattern correlation results
        contradiction_analysis: List of contradiction analysis results
        processing_metadata: Additional processing metadata
        request_id: Request ID for tracking
        
    Returns:
        Dictionary containing crystallization metadata
    """
    metadata = {
        "traces_processed": len(trace_ids) if trace_ids else "all",
        "insights_created": len(new_insights),
        "insights_updated": len(updated_insights),
        "total_insights": len(new_insights) + len(updated_insights),
        "pattern_correlations_found": len(pattern_correlations),
        "contradictions_detected": len(contradiction_analysis),
        "request_id": request_id
    }
    metadata.update(processing_metadata)
    return metadata


def create_user_insights_metadata(insights: List[CrystallizedInsight], request_id: str) -> Dict[str, Any]:
    """
    Create metadata for user insights responses.
    
    Args:
        insights: List of user insights
        request_id: Request ID for tracking
        
    Returns:
        Dictionary containing user metadata
    """
    if insights:
        return {
            "total_insights": len(insights),
            "most_recent_update": max(insight.last_updated for insight in insights),
            "average_confidence": sum(insight.confidence for insight in insights) / len(insights),
            "stability_score": sum(insight.temporal_stability for insight in insights) / len(insights),
            "insight_types": list(set(insight.insight_type for insight in insights)),
            "evolution_events": sum(len(insight.evolution_history) for insight in insights),
            "request_id": request_id
        }
    else:
        return {
            "total_insights": 0,
            "most_recent_update": 0.0,
            "average_confidence": 0.0,
            "stability_score": 0.0,
            "insight_types": [],
            "evolution_events": 0,
            "request_id": request_id
        }


def add_convex_storage_metadata(
    metadata: Dict[str, Any],
    storage_success: bool,
    storage_result: Dict[str, Any] = None,
    storage_error: str = None,
    has_insights: bool = True
) -> None:
    """
    Add Convex storage metadata to existing metadata dictionary.
    
    Args:
        metadata: Existing metadata dictionary to update
        storage_success: Whether storage was successful
        storage_result: Storage result data from Convex
        storage_error: Storage error message if failed
        has_insights: Whether there were insights to store
    """
    if storage_success and storage_result:
        convex_data = storage_result.get("data", {})
        metadata["convex_storage"] = {
            "success": True,
            "new_insights_stored": convex_data.get("newInsights", 0),
            "insights_updated": convex_data.get("insightsUpdated", 0),
            "evolved_insights": convex_data.get("evolvedInsights", 0)
        }
    elif not storage_success and storage_error:
        metadata["convex_storage"] = {
            "success": False,
            "error": storage_error,
            "note": "Crystallization succeeded but storage failed - insights available in response"
        }
    elif not has_insights:
        metadata["convex_storage"] = {
            "success": True,
            "note": "No insights to store"
        }


def add_response_validation_metadata(
    metadata: Dict[str, Any],
    is_valid: bool,
    validation_errors: List[str] = None,
    validation_error: str = None,
    request_id: str = None
) -> None:
    """
    Add response validation metadata to existing metadata dictionary.
    
    Args:
        metadata: Existing metadata dictionary to update
        is_valid: Whether response validation passed
        validation_errors: List of validation errors if failed
        validation_error: Single validation error message
        request_id: Request ID for tracking
    """
    if is_valid:
        metadata["validation_status"] = "passed"
    elif validation_errors:
        metadata["validation_warnings"] = validation_errors
    elif validation_error:
        metadata["validation_error"] = validation_error
    
    if request_id and "request_id" not in metadata:
        metadata["request_id"] = request_id
