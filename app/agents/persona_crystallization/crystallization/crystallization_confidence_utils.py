"""
Confidence calculation utilities for insight crystallization.

This module contains utilities for calculating and validating confidence scores
for crystallized insights based on supporting traces.
"""

import math
import time
import logging
from typing import List
from app.models.persona_crystallization import PersonaTrace
from app.agents.persona_crystallization.traces.psychological_analysis import calculate_temporal_decay


logger = logging.getLogger(__name__)


def calculate_aggregated_confidence(
    traces: List[PersonaTrace], 
    max_confidence_threshold: float = 0.95
) -> float:
    """
    Calculate aggregated confidence from multiple traces with proper bounds checking.
    
    Args:
        traces: List of PersonaTrace objects
        max_confidence_threshold: Maximum allowed confidence value
        
    Returns:
        Aggregated confidence score between 0.0 and 1.0
    """
    if not traces:
        return 0.0
        
    # Ensure all input confidences are valid
    valid_traces = [trace for trace in traces if 0.0 <= trace.confidence <= 1.0]
    if not valid_traces:
        return 0.0
        
    # Base confidence is weighted average of individual confidences
    base_confidence = sum(trace.confidence for trace in valid_traces) / len(valid_traces)
    
    # Apply multiplicative adjustments instead of additive to prevent inflation
    confidence_multiplier = 1.0
    
    # Boost confidence for multiple supporting traces (diminishing returns)
    if len(valid_traces) > 1:
        # Use logarithmic scaling for trace count boost
        trace_count_factor = min(1.20, 1.0 + (math.log(len(valid_traces)) * 0.05))
        confidence_multiplier *= trace_count_factor
    
    # Consider preference strength with bounded impact
    preference_strengths = [trace.preference_strength for trace in valid_traces 
                          if 0.0 <= trace.preference_strength <= 1.0]
    if preference_strengths:
        avg_preference_strength = sum(preference_strengths) / len(preference_strengths)
        # Cap preference strength impact at 10%
        strength_factor = 1.0 + (avg_preference_strength * 0.10)
        confidence_multiplier *= strength_factor
    
    # Apply confidence multiplier
    adjusted_confidence = base_confidence * confidence_multiplier
    
    # Apply temporal decay factor
    current_time = time.time()
    temporal_factors = []
    for trace in valid_traces:
        if hasattr(trace.metadata, 'extraction_timestamp'):
            decay = calculate_temporal_decay(trace.metadata.extraction_timestamp, current_time)
            temporal_factors.append(decay)
    
    if temporal_factors:
        avg_temporal_factor = sum(temporal_factors) / len(temporal_factors)
        # Ensure temporal factor doesn't eliminate confidence entirely
        avg_temporal_factor = max(0.1, min(1.0, avg_temporal_factor))
        final_confidence = adjusted_confidence * avg_temporal_factor
    else:
        final_confidence = adjusted_confidence
    
    # Final bounds check with service-defined limits
    return max(0.0, min(max_confidence_threshold, final_confidence))


def validate_confidence_score(confidence: float, min_threshold: float = 0.3) -> bool:
    """
    Validate a confidence score against minimum thresholds.
    
    Args:
        confidence: The confidence score to validate
        min_threshold: Minimum acceptable confidence threshold
        
    Returns:
        True if confidence meets the threshold, False otherwise
    """
    if not isinstance(confidence, (int, float)):
        logger.warning(f"Invalid confidence type: {type(confidence)}")
        return False
        
    if not (0.0 <= confidence <= 1.0):
        logger.warning(f"Confidence out of bounds: {confidence}")
        return False
        
    return confidence >= min_threshold


def calculate_confidence_improvement(old_confidence: float, new_confidence: float) -> float:
    """
    Calculate the improvement in confidence between old and new values.
    
    Args:
        old_confidence: Previous confidence score
        new_confidence: New confidence score
        
    Returns:
        Improvement ratio (positive = improvement, negative = degradation)
    """
    if old_confidence <= 0:
        return 1.0 if new_confidence > 0 else 0.0
        
    return (new_confidence - old_confidence) / old_confidence


def should_update_confidence(
    old_confidence: float, 
    new_confidence: float, 
    quality_update_threshold: float = 0.5
) -> bool:
    """
    Determine if confidence has improved enough to warrant an update.
    
    Args:
        old_confidence: Current confidence score
        new_confidence: Proposed new confidence score
        quality_update_threshold: Minimum improvement ratio required
        
    Returns:
        True if the update should be performed, False otherwise
    """
    improvement = calculate_confidence_improvement(old_confidence, new_confidence)
    return improvement >= quality_update_threshold
