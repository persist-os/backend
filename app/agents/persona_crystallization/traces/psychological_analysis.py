"""
Psychological Analysis Utility Functions for Persona Crystallization System.

This module provides utility functions for analyzing linguistic patterns,
calculating confidence scores, and detecting psychological markers in text.
"""

import re
from typing import List, Dict, Any, Optional, Tuple
from collections import Counter
import math


def detect_linguistic_markers(text: str) -> List[str]:
    """
    Detect linguistic markers that indicate certainty, preference strength, or psychological patterns.
    
    Args:
        text: Input text to analyze
        
    Returns:
        List of detected linguistic markers
    """
    text_lower = text.lower()
    markers = []
    
    # Certainty markers (high confidence)
    certainty_patterns = [
        r'\balways\b', r'\bnever\b', r'\bdefenitely\b', r'\babsolutely\b',
        r'\bcertainly\b', r'\bsurely\b', r'\bundoubtedly\b', r'\bobviously\b',
        r'\bclearly\b', r'\bwithout a doubt\b', r'\bfor sure\b'
    ]
    
    for pattern in certainty_patterns:
        if re.search(pattern, text_lower):
            markers.append('high_certainty')
            break
    
    # Strong preference markers
    preference_patterns = [
        r'\blove\b', r'\bhate\b', r'\badore\b', r'\bdetest\b', r'\bprefer\b',
        r'\bcan\'t stand\b', r'\bfavorite\b', r'\bbest\b', r'\bworst\b'
    ]
    
    for pattern in preference_patterns:
        if re.search(pattern, text_lower):
            markers.append('strong_preference')
            break
    
    # Hedging markers (lower confidence)
    hedging_patterns = [
        r'\bmaybe\b', r'\bperhaps\b', r'\bpossibly\b', r'\bprobably\b',
        r'\bsometimes\b', r'\busually\b', r'\bmight\b', r'\bcould\b',
        r'\bseems\b', r'\bappears\b', r'\bi think\b', r'\bi guess\b'
    ]
    
    for pattern in hedging_patterns:
        if re.search(pattern, text_lower):
            markers.append('hedging')
            break
    
    # Temporal markers
    temporal_patterns = [
        r'\bevery morning\b', r'\bdaily\b', r'\bweekly\b', r'\busually at\b',
        r'\bfirst thing\b', r'\blast thing\b', r'\bevery day\b', r'\broutinely\b'
    ]
    
    for pattern in temporal_patterns:
        if re.search(pattern, text_lower):
            markers.append('temporal_pattern')
            break
    
    # Emotional intensity markers
    emotion_patterns = [
        r'\breally\b', r'\bvery\b', r'\bextremely\b', r'\bincredibly\b',
        r'\btotally\b', r'\bcompletely\b', r'\babsolutely\b', r'\bso\b'
    ]
    
    for pattern in emotion_patterns:
        if re.search(pattern, text_lower):
            markers.append('emotional_intensity')
            break
    
    # Negation markers
    negation_patterns = [
        r'\bnot\b', r'\bno\b', r'\bnever\b', r'\bdon\'t\b', r'\bwon\'t\b',
        r'\bcan\'t\b', r'\bshouldn\'t\b', r'\bwouldn\'t\b'
    ]
    
    for pattern in negation_patterns:
        if re.search(pattern, text_lower):
            markers.append('negation')
            break
    
    # Personal ownership markers
    ownership_patterns = [
        r'\bmy\b', r'\bmine\b', r'\bi\b', r'\bme\b', r'\bmyself\b'
    ]
    
    for pattern in ownership_patterns:
        if re.search(pattern, text_lower):
            markers.append('personal_ownership')
            break
    
    return list(set(markers))  # Remove duplicates


def calculate_confidence_score(
    verbatim_quote: str, 
    base_confidence: float, 
    linguistic_markers: List[str]
) -> float:
    """
    Calculate enhanced confidence score based on linguistic analysis.
    
    Args:
        verbatim_quote: The exact user quote
        base_confidence: Base confidence from LLM analysis (must be between 0.0 and 1.0)
        linguistic_markers: Detected linguistic markers
        
    Returns:
        Enhanced confidence score between 0.0 and 1.0
    """
    # Ensure base confidence is within bounds
    confidence = max(0.0, min(1.0, base_confidence))
    
    # Calculate multiplicative adjustments to prevent score inflation
    confidence_multiplier = 1.0
    
    # Boost confidence for certainty markers
    if 'high_certainty' in linguistic_markers:
        confidence_multiplier *= 1.15  # 15% boost
    
    # Boost confidence for strong preferences
    if 'strong_preference' in linguistic_markers:
        confidence_multiplier *= 1.10  # 10% boost
    
    # Reduce confidence for hedging
    if 'hedging' in linguistic_markers:
        confidence_multiplier *= 0.85  # 15% reduction
    
    # Boost confidence for emotional intensity
    if 'emotional_intensity' in linguistic_markers:
        confidence_multiplier *= 1.05  # 5% boost
    
    # Boost confidence for personal ownership
    if 'personal_ownership' in linguistic_markers:
        confidence_multiplier *= 1.02  # 2% boost
    
    # Apply multiplicative adjustment
    confidence *= confidence_multiplier
    
    # Consider quote length (longer, more detailed = small additive boost)
    if len(verbatim_quote) > 50:  # Only boost for substantial quotes
        length_factor = min(0.05, len(verbatim_quote) / 2000.0)  # Max 0.05 boost
        confidence = min(1.0, confidence + length_factor)
    
    # Ensure final bounds
    return max(0.0, min(1.0, confidence))


def calculate_temporal_weight(
    trace_type: str, 
    base_weight: float, 
    context: str
) -> float:
    """
    Calculate temporal weight indicating how time-sensitive the insight is.
    
    Args:
        trace_type: Type of psychological trace
        base_weight: Base temporal weight from LLM (must be between 0.0 and 1.0)
        context: Surrounding context
        
    Returns:
        Enhanced temporal weight between 0.0 and 1.0
    """
    # Ensure base weight is within bounds
    weight = max(0.0, min(1.0, base_weight))
    
    # Some trace types are inherently more temporal
    temporal_trace_types = {
        'temporal_preference': 0.9,
        'workflow': 0.8,
        'behavior': 0.7,
        'pattern': 0.6
    }
    
    if trace_type in temporal_trace_types:
        # Use weighted average instead of taking max to prevent sudden jumps
        type_weight = temporal_trace_types[trace_type]
        weight = (weight + type_weight) / 2.0
    
    # Check for temporal indicators in context
    context_lower = context.lower()
    temporal_indicators = [
        'schedule', 'routine', 'daily', 'weekly', 'morning', 'evening',
        'time', 'when', 'during', 'habit', 'always do', 'every day'
    ]
    
    temporal_count = sum(1 for indicator in temporal_indicators if indicator in context_lower)
    if temporal_count > 0:
        # Apply multiplicative boost to prevent unbounded growth
        boost_factor = 1.0 + min(0.20, temporal_count * 0.03)  # Max 20% boost
        weight = min(1.0, weight * boost_factor)
    
    return max(0.0, min(1.0, weight))


def calculate_preference_strength(
    verbatim_quote: str, 
    base_strength: float
) -> float:
    """
    Calculate preference strength based on linguistic intensity markers.
    
    Args:
        verbatim_quote: The exact user quote
        base_strength: Base preference strength from LLM (must be between 0.0 and 1.0)
        
    Returns:
        Enhanced preference strength between 0.0 and 1.0
    """
    # Ensure base strength is within bounds
    strength = max(0.0, min(1.0, base_strength))
    quote_lower = verbatim_quote.lower()
    
    # Calculate multiplicative adjustments to prevent score inflation
    strength_multiplier = 1.0
    
    # Strong positive indicators
    strong_positive = ['love', 'adore', 'favorite', 'best', 'amazing', 'perfect']
    for indicator in strong_positive:
        if indicator in quote_lower:
            strength_multiplier = max(strength_multiplier, 1.25)  # 25% boost
            break
    
    # Strong negative indicators (negative preferences are still strong preferences)
    strong_negative = ['hate', 'detest', 'worst', 'terrible', 'awful', 'can\'t stand']
    for indicator in strong_negative:
        if indicator in quote_lower:
            strength_multiplier = max(strength_multiplier, 1.25)  # 25% boost
            break
    
    # Moderate preference indicators
    moderate_preference = ['prefer', 'like', 'enjoy', 'dislike', 'avoid']
    for indicator in moderate_preference:
        if indicator in quote_lower:
            strength_multiplier = max(strength_multiplier, 1.10)  # 10% boost
            break
    
    # Apply base multiplier
    strength *= strength_multiplier
    
    # Intensity modifiers (smaller additive boosts)
    intensity_modifiers = ['really', 'very', 'extremely', 'incredibly', 'totally', 'absolutely']
    intensity_count = sum(1 for modifier in intensity_modifiers if modifier in quote_lower)
    if intensity_count > 0:
        # Small additive boost, capped at 0.1 total
        intensity_boost = min(0.10, intensity_count * 0.03)
        strength = min(1.0, strength + intensity_boost)
    
    return max(0.0, min(1.0, strength))


def analyze_contradiction_patterns(
    traces: List[Dict[str, Any]]
) -> Dict[str, Any]:
    """
    Analyze traces for potential contradictions and conflicts.
    
    Args:
        traces: List of trace dictionaries to analyze
        
    Returns:
        Dictionary containing contradiction analysis
    """
    contradictions = {}
    
    # Group traces by type
    traces_by_type = {}
    for trace in traces:
        trace_type = trace.get('trace_type', 'unknown')
        if trace_type not in traces_by_type:
            traces_by_type[trace_type] = []
        traces_by_type[trace_type].append(trace)
    
    # Analyze each type for contradictions
    for trace_type, type_traces in traces_by_type.items():
        if len(type_traces) < 2:
            continue
            
        type_contradictions = []
        
        for i, trace1 in enumerate(type_traces):
            for j, trace2 in enumerate(type_traces[i+1:], i+1):
                contradiction_score = calculate_contradiction_score(trace1, trace2)
                if contradiction_score > 0.6:
                    type_contradictions.append({
                        'trace1_id': trace1.get('trace_id'),
                        'trace2_id': trace2.get('trace_id'),
                        'contradiction_score': contradiction_score,
                        'reason': determine_contradiction_reason(trace1, trace2)
                    })
        
        if type_contradictions:
            contradictions[trace_type] = type_contradictions
    
    return {
        'total_contradictions': sum(len(contrs) for contrs in contradictions.values()),
        'contradictions_by_type': contradictions,
        'analysis_metadata': {
            'traces_analyzed': len(traces),
            'trace_types_analyzed': len(traces_by_type)
        }
    }


def calculate_contradiction_score(trace1: Dict[str, Any], trace2: Dict[str, Any]) -> float:
    """
    Calculate how contradictory two traces are on a scale of 0.0 to 1.0.
    
    Args:
        trace1: First trace dictionary
        trace2: Second trace dictionary
        
    Returns:
        Contradiction score between 0.0 (no contradiction) and 1.0 (direct contradiction)
    """
    # Extract insights and quotes
    insight1 = trace1.get('extracted_insight', '').lower()
    insight2 = trace2.get('extracted_insight', '').lower()
    quote1 = trace1.get('verbatim_quote', '').lower()
    quote2 = trace2.get('verbatim_quote', '').lower()
    
    contradiction_score = 0.0
    
    # Direct negation patterns
    negation_pairs = [
        ('love', 'hate'), ('like', 'dislike'), ('prefer', 'avoid'),
        ('always', 'never'), ('best', 'worst'), ('enjoy', 'detest')
    ]
    
    for pos, neg in negation_pairs:
        if ((pos in insight1 and neg in insight2) or 
            (neg in insight1 and pos in insight2) or
            (pos in quote1 and neg in quote2) or
            (neg in quote1 and pos in quote2)):
            contradiction_score = max(contradiction_score, 0.8)
    
    # Time-based contradictions
    time_contradictions = [
        ('morning', 'evening'), ('early', 'late'), ('weekday', 'weekend')
    ]
    
    for time1, time2 in time_contradictions:
        if ((time1 in insight1 and time2 in insight2) or
            (time1 in quote1 and time2 in quote2)):
            contradiction_score = max(contradiction_score, 0.6)
    
    # Frequency contradictions
    if ('always' in insight1 or 'always' in quote1) and ('never' in insight2 or 'never' in quote2):
        contradiction_score = max(contradiction_score, 0.9)
    
    # Preference intensity contradictions
    if ('strong' in insight1 and 'weak' in insight2) or ('intense' in insight1 and 'mild' in insight2):
        contradiction_score = max(contradiction_score, 0.5)
    
    return contradiction_score


def determine_contradiction_reason(trace1: Dict[str, Any], trace2: Dict[str, Any]) -> str:
    """
    Determine the reason for contradiction between two traces.
    
    Args:
        trace1: First trace dictionary
        trace2: Second trace dictionary
        
    Returns:
        Human-readable explanation of the contradiction
    """
    insight1 = trace1.get('extracted_insight', '').lower()
    insight2 = trace2.get('extracted_insight', '').lower()
    
    # Check for direct preference contradictions
    if ('love' in insight1 and 'hate' in insight2) or ('hate' in insight1 and 'love' in insight2):
        return "Direct preference contradiction: loves vs hates same concept"
    
    if ('always' in insight1 and 'never' in insight2) or ('never' in insight1 and 'always' in insight2):
        return "Frequency contradiction: always vs never behavior"
    
    if ('morning' in insight1 and 'evening' in insight2) or ('evening' in insight1 and 'morning' in insight2):
        return "Temporal preference contradiction: morning vs evening preference"
    
    if ('prefer' in insight1 and 'avoid' in insight2) or ('avoid' in insight1 and 'prefer' in insight2):
        return "Preference contradiction: prefers vs avoids same thing"
    
    return "General contradiction detected in stated preferences or behaviors"


def calculate_pattern_similarity(trace1: Dict[str, Any], trace2: Dict[str, Any]) -> float:
    """
    Calculate similarity between two traces for pattern recognition.
    
    Args:
        trace1: First trace dictionary
        trace2: Second trace dictionary
        
    Returns:
        Similarity score between 0.0 and 1.0
    """
    # Different trace types have low similarity
    if trace1.get('trace_type') != trace2.get('trace_type'):
        return 0.0
    
    similarity = 0.0
    
    # Compare insights using simple word overlap
    insight1_words = set(trace1.get('extracted_insight', '').lower().split())
    insight2_words = set(trace2.get('extracted_insight', '').lower().split())
    
    if insight1_words and insight2_words:
        word_overlap = len(insight1_words & insight2_words) / len(insight1_words | insight2_words)
        similarity += word_overlap * 0.6
    
    # Compare confidence levels
    conf1 = trace1.get('confidence', 0.0)
    conf2 = trace2.get('confidence', 0.0)
    conf_similarity = 1.0 - abs(conf1 - conf2)
    similarity += conf_similarity * 0.2
    
    # Compare preference strength
    strength1 = trace1.get('preference_strength', 0.0)
    strength2 = trace2.get('preference_strength', 0.0)
    strength_similarity = 1.0 - abs(strength1 - strength2)
    similarity += strength_similarity * 0.2
    
    return min(1.0, similarity)


def extract_key_concepts(text: str) -> List[str]:
    """
    Extract key concepts and themes from text for pattern analysis.
    
    Args:
        text: Input text to analyze
        
    Returns:
        List of extracted key concepts
    """
    # Remove common stop words
    stop_words = {
        'i', 'me', 'my', 'myself', 'we', 'our', 'ours', 'ourselves', 'you', 'your', 'yours',
        'yourself', 'yourselves', 'he', 'him', 'his', 'himself', 'she', 'her', 'hers',
        'herself', 'it', 'its', 'itself', 'they', 'them', 'their', 'theirs', 'themselves',
        'what', 'which', 'who', 'whom', 'this', 'that', 'these', 'those', 'am', 'is', 'are',
        'was', 'were', 'be', 'been', 'being', 'have', 'has', 'had', 'having', 'do', 'does',
        'did', 'doing', 'a', 'an', 'the', 'and', 'but', 'if', 'or', 'because', 'as', 'until',
        'while', 'of', 'at', 'by', 'for', 'with', 'through', 'during', 'before', 'after',
        'above', 'below', 'up', 'down', 'in', 'out', 'on', 'off', 'over', 'under', 'again',
        'further', 'then', 'once'
    }
    
    # Extract words, clean and filter
    words = re.findall(r'\b[a-zA-Z]+\b', text.lower())
    concepts = []
    
    for word in words:
        if len(word) > 2 and word not in stop_words:
            concepts.append(word)
    
    # Return most common concepts
    concept_counts = Counter(concepts)
    return [concept for concept, count in concept_counts.most_common(10)]


def calculate_temporal_decay(trace_timestamp: float, current_timestamp: float) -> float:
    """
    Calculate temporal decay factor for trace relevance.
    
    Args:
        trace_timestamp: When the trace was created
        current_timestamp: Current time
        
    Returns:
        Decay factor between 0.0 and 1.0
    """
    # Calculate age in days
    age_seconds = current_timestamp - trace_timestamp
    age_days = age_seconds / (24 * 60 * 60)
    
    # Apply exponential decay with half-life of 30 days
    half_life_days = 30.0
    decay_factor = 0.5 ** (age_days / half_life_days)
    
    # Ensure minimum relevance of 0.1 for traces less than 1 year old
    if age_days < 365:
        decay_factor = max(0.1, decay_factor)
    
    return min(1.0, decay_factor)
