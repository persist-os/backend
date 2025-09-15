"""
Pattern analysis utilities for insight crystallization.

This module contains utilities for finding correlations and patterns
between traces and crystallized insights.
"""

import logging
from typing import List, Dict
from collections import Counter
from app.models.persona_crystallization import PersonaTrace, CrystallizedInsight
from app.agents.persona_crystallization.traces.psychological_analysis import extract_key_concepts


logger = logging.getLogger(__name__)


def find_pattern_correlations(
    group_traces: List[PersonaTrace], 
    all_traces: List[PersonaTrace],
    correlation_threshold: float = 2.0
) -> List[str]:
    """
    Find correlations between this pattern and others.
    
    Args:
        group_traces: Traces in the current pattern group
        all_traces: All available traces to check for correlations
        correlation_threshold: Minimum score for correlation inclusion
        
    Returns:
        List of trace IDs that correlate with the group pattern
    """
    try:
        logger.info(f"Finding pattern correlations for {len(group_traces)} traces")
        
        correlations = []
        
        # Extract concepts and trace types from this group
        group_concepts = []
        group_trace_types = set()
        for trace in group_traces:
            concepts = extract_key_concepts(trace.extracted_insight)
            group_concepts.extend(concepts)
            group_trace_types.add(trace.trace_type.value)
        
        group_concept_set = set(group_concepts)
        concept_frequency = Counter(group_concepts)
        
        # Check other traces for concept overlap and type similarity
        for trace in all_traces:
            if trace in group_traces:
                continue
            
            trace_concepts = set(extract_key_concepts(trace.extracted_insight))
            concept_overlap = len(group_concept_set & trace_concepts)
            
            # Calculate weighted overlap score
            overlap_score = 0
            for concept in trace_concepts:
                if concept in concept_frequency:
                    # Weight by frequency in the group
                    overlap_score += concept_frequency[concept] * 0.5
            
            # Consider type similarity
            type_bonus = 0.3 if trace.trace_type.value in group_trace_types else 0
            
            # Calculate final correlation score
            total_score = concept_overlap + overlap_score + type_bonus
            
            # Add correlation if score is significant
            if total_score >= correlation_threshold:
                correlations.append(trace.trace_id)
                logger.info(f"Found correlation with trace {trace.trace_id} (score: {total_score:.2f})")
        
        logger.info(f"Found {len(correlations)} pattern correlations")
        return correlations
        
    except Exception as e:
        logger.warning(f"Error in find_pattern_correlations: {str(e)}")
        return []


def calculate_cross_pattern_correlations(
    insights: List[CrystallizedInsight],
    pattern_correlations: Dict[str, List[str]],
    correlation_threshold: float = 1.5
) -> None:
    """
    Calculate correlations between different insights.
    
    Args:
        insights: List of crystallized insights to analyze
        pattern_correlations: Existing pattern correlations from trace analysis
        correlation_threshold: Minimum strength for correlation establishment
    """
    try:
        logger.info(f"Calculating cross-pattern correlations for {len(insights)} insights")
        
        for i, insight1 in enumerate(insights):
            for j, insight2 in enumerate(insights[i+1:], i+1):
                # Check for concept overlap between insights
                concepts1 = extract_key_concepts(insight1.crystallized_insight)
                concepts2 = extract_key_concepts(insight2.crystallized_insight)
                
                concept_overlap = len(set(concepts1) & set(concepts2))
                
                # Check for supporting trace overlap
                trace_overlap = len(set(insight1.supporting_traces) & set(insight2.supporting_traces))
                
                # Check for type similarity
                type_similarity = 1.0 if insight1.insight_type == insight2.insight_type else 0.5
                
                # Check for temporal proximity (insights created around the same time)
                time_diff = abs(insight1.creation_timestamp - insight2.creation_timestamp)
                temporal_proximity = max(0, 1.0 - (time_diff / (86400 * 7)))  # Decay over a week
                
                # Calculate correlation strength
                correlation_strength = (
                    concept_overlap * 0.4 +
                    trace_overlap * 0.3 +
                    type_similarity * 0.2 +
                    temporal_proximity * 0.1
                )
                
                # Establish correlation if strength is significant
                if correlation_strength >= correlation_threshold:
                    if insight2.insight_id not in insight1.cross_pattern_correlations:
                        insight1.cross_pattern_correlations.append(insight2.insight_id)
                    if insight1.insight_id not in insight2.cross_pattern_correlations:
                        insight2.cross_pattern_correlations.append(insight1.insight_id)
                    
                    logger.info(f"Correlated insights {insight1.insight_id} <-> {insight2.insight_id} (strength: {correlation_strength:.2f})")
        
        # Also consider external pattern correlations from trace analysis
        for insight in insights:
            related_traces = pattern_correlations.get(insight.insight_id, [])
            if related_traces:
                logger.info(f"Insight {insight.insight_id} has {len(related_traces)} related traces")
        
        logger.info("Cross-pattern correlation calculation complete")
        
    except Exception as e:
        logger.warning(f"Error in calculate_cross_pattern_correlations: {str(e)}")


def calculate_concept_overlap_score(concepts1: List[str], concepts2: List[str]) -> float:
    """
    Calculate the overlap score between two concept lists.
    
    Args:
        concepts1: First set of concepts
        concepts2: Second set of concepts
        
    Returns:
        Overlap score based on shared concepts
    """
    if not concepts1 or not concepts2:
        return 0.0
        
    set1, set2 = set(concepts1), set(concepts2)
    intersection = len(set1 & set2)
    union = len(set1 | set2)
    
    # Jaccard similarity coefficient
    return intersection / union if union > 0 else 0.0


def calculate_trace_type_similarity(traces1: List[PersonaTrace], traces2: List[PersonaTrace]) -> float:
    """
    Calculate similarity based on trace types.
    
    Args:
        traces1: First set of traces
        traces2: Second set of traces
        
    Returns:
        Type similarity score between 0.0 and 1.0
    """
    if not traces1 or not traces2:
        return 0.0
        
    types1 = set(trace.trace_type.value for trace in traces1)
    types2 = set(trace.trace_type.value for trace in traces2)
    
    intersection = len(types1 & types2)
    union = len(types1 | types2)
    
    return intersection / union if union > 0 else 0.0


def get_pattern_statistics(
    group_traces: List[PersonaTrace],
    all_correlations: List[str]
) -> Dict[str, any]:
    """
    Get comprehensive statistics about a pattern group.
    
    Args:
        group_traces: Traces in the pattern group
        all_correlations: All correlation trace IDs
        
    Returns:
        Dictionary containing pattern statistics
    """
    if not group_traces:
        return {"error": "No traces provided"}
    
    # Extract concepts and types
    all_concepts = []
    trace_types = set()
    confidences = []
    
    for trace in group_traces:
        concepts = extract_key_concepts(trace.extracted_insight)
        all_concepts.extend(concepts)
        trace_types.add(trace.trace_type.value)
        confidences.append(trace.confidence)
    
    concept_frequency = Counter(all_concepts)
    
    return {
        "trace_count": len(group_traces),
        "unique_concepts": len(set(all_concepts)),
        "total_concepts": len(all_concepts),
        "most_frequent_concepts": concept_frequency.most_common(5),
        "trace_types": list(trace_types),
        "avg_confidence": sum(confidences) / len(confidences) if confidences else 0.0,
        "correlation_count": len(all_correlations)
    }
