"""
Temporal analysis utilities for insight crystallization.

This module contains utilities for analyzing temporal patterns and stability
of crystallized insights based on trace timing and consistency.
"""

import logging
from typing import List
from app.models.persona_crystallization import PersonaTrace


logger = logging.getLogger(__name__)


def calculate_temporal_stability(traces: List[PersonaTrace]) -> float:
    """
    Calculate how stable the insight is over time based on trace distribution.
    
    Args:
        traces: List of PersonaTrace objects with timestamps
        
    Returns:
        Stability score between 0.0 and 1.0
    """
    if len(traces) < 2:
        return 0.5  # Default for single trace
        
    # Calculate time span of traces
    timestamps = [trace.metadata.extraction_timestamp for trace in traces]
    time_span = max(timestamps) - min(timestamps)
    
    # More traces over longer time = higher stability
    if time_span > 86400 * 30:  # More than 30 days
        base_stability = 0.8
    elif time_span > 86400 * 7:  # More than 7 days
        base_stability = 0.6
    else:
        base_stability = 0.4
        
    # Boost for more traces
    trace_boost = min(0.2, (len(traces) - 2) * 0.05)
    
    # Consider confidence consistency
    confidences = [trace.confidence for trace in traces]
    confidence_variance = sum((c - sum(confidences)/len(confidences))**2 for c in confidences) / len(confidences)
    consistency_factor = 1.0 - min(1.0, confidence_variance * 2)
    
    return min(1.0, (base_stability + trace_boost) * consistency_factor)


def calculate_time_span_days(traces: List[PersonaTrace]) -> float:
    """
    Calculate the time span of traces in days.
    
    Args:
        traces: List of PersonaTrace objects with timestamps
        
    Returns:
        Time span in days between earliest and latest traces
    """
    if len(traces) < 2:
        return 0.0
        
    timestamps = [trace.metadata.extraction_timestamp for trace in traces]
    time_span_seconds = max(timestamps) - min(timestamps)
    return time_span_seconds / 86400  # Convert to days


def calculate_confidence_consistency(traces: List[PersonaTrace]) -> float:
    """
    Calculate how consistent the confidence scores are across traces.
    
    Args:
        traces: List of PersonaTrace objects
        
    Returns:
        Consistency score between 0.0 and 1.0 (higher = more consistent)
    """
    if len(traces) <= 1:
        return 1.0  # Single trace is perfectly consistent
        
    confidences = [trace.confidence for trace in traces if 0.0 <= trace.confidence <= 1.0]
    if not confidences:
        return 0.0
        
    mean_confidence = sum(confidences) / len(confidences)
    variance = sum((c - mean_confidence)**2 for c in confidences) / len(confidences)
    
    # Convert variance to consistency score (lower variance = higher consistency)
    consistency_factor = 1.0 - min(1.0, variance * 2)
    return max(0.0, consistency_factor)


def is_temporally_stable(
    traces: List[PersonaTrace], 
    min_stability_threshold: float = 0.6
) -> bool:
    """
    Determine if an insight is temporally stable enough for crystallization.
    
    Args:
        traces: List of PersonaTrace objects
        min_stability_threshold: Minimum stability score required
        
    Returns:
        True if the insight meets temporal stability requirements
    """
    stability = calculate_temporal_stability(traces)
    return stability >= min_stability_threshold


def get_temporal_distribution_stats(traces: List[PersonaTrace]) -> dict:
    """
    Get comprehensive statistics about the temporal distribution of traces.
    
    Args:
        traces: List of PersonaTrace objects
        
    Returns:
        Dictionary containing temporal statistics
    """
    if not traces:
        return {
            "count": 0,
            "time_span_days": 0.0,
            "stability_score": 0.0,
            "confidence_consistency": 0.0
        }
    
    return {
        "count": len(traces),
        "time_span_days": calculate_time_span_days(traces),
        "stability_score": calculate_temporal_stability(traces),
        "confidence_consistency": calculate_confidence_consistency(traces)
    }
