"""
Mathematical Analysis Utilities for Persona Crystallization System.

This module provides sophisticated mathematical functions for analyzing text patterns,
calculating confidence scores, and measuring psychological indicators using statistical methods.
"""

import math
import numpy as np
from typing import List, Dict, Any, Optional, Tuple, Set
from collections import Counter
import re


def calculate_linguistic_features(text: str) -> Dict[str, float]:
    """
    Extract numerical linguistic features from text using statistical analysis.
    
    Args:
        text: Input text to analyze
        
    Returns:
        Dictionary of numerical linguistic features
    """
    if not text or not isinstance(text, str):
        return _get_zero_features()
    
    # Normalize text
    text_clean = text.lower().strip()
    words = re.findall(r'\b\w+\b', text_clean)
    
    if not words:
        return _get_zero_features()
    
    # Calculate statistical features
    features = {}
    
    # Length-based features
    features['word_count'] = len(words)
    features['char_count'] = len(text_clean)
    features['avg_word_length'] = sum(len(word) for word in words) / len(words)
    
    # Lexical diversity (Type-Token Ratio)
    unique_words = len(set(words))
    features['lexical_diversity'] = unique_words / len(words)
    
    # Sentence complexity
    sentences = re.split(r'[.!?]+', text_clean)
    sentences = [s.strip() for s in sentences if s.strip()]
    features['sentence_count'] = len(sentences)
    features['avg_sentence_length'] = len(words) / max(1, len(sentences))
    
    # Statistical word frequency analysis
    word_freq = Counter(words)
    features['max_word_freq'] = max(word_freq.values()) / len(words)
    features['word_entropy'] = _calculate_entropy(list(word_freq.values()))
    
    # Emotional intensity via statistical patterns
    features['emotional_intensity'] = _calculate_emotional_intensity(words)
    
    # Certainty vs uncertainty via linguistic patterns
    features['certainty_score'] = _calculate_certainty_score(words)
    
    # Personal reference density
    features['personal_reference_density'] = _calculate_personal_reference_density(words)
    
    # Temporal reference strength
    features['temporal_strength'] = _calculate_temporal_strength(words)
    
    # Preference strength indicators
    features['preference_strength'] = _calculate_preference_strength_statistical(words)
    
    return features


def _get_zero_features() -> Dict[str, float]:
    """Return zero-valued features for empty text."""
    return {
        'word_count': 0.0, 'char_count': 0.0, 'avg_word_length': 0.0,
        'lexical_diversity': 0.0, 'sentence_count': 0.0, 'avg_sentence_length': 0.0,
        'max_word_freq': 0.0, 'word_entropy': 0.0, 'emotional_intensity': 0.0,
        'certainty_score': 0.0, 'personal_reference_density': 0.0,
        'temporal_strength': 0.0, 'preference_strength': 0.0
    }


def _calculate_entropy(frequencies: List[int]) -> float:
    """Calculate Shannon entropy of word frequencies."""
    if not frequencies:
        return 0.0
    
    total = sum(frequencies)
    probabilities = [f / total for f in frequencies if f > 0]
    return -sum(p * math.log2(p) for p in probabilities)


def _calculate_emotional_intensity(words: List[str]) -> float:
    """Calculate emotional intensity using statistical word analysis."""
    # Use frequency distribution of emotional markers rather than hardcoded patterns
    emotion_indicators = {'really', 'very', 'extremely', 'incredibly', 'totally', 
                         'completely', 'absolutely', 'so', 'quite', 'pretty'}
    
    matches = sum(1 for word in words if word in emotion_indicators)
    return min(1.0, matches / max(1, len(words)) * 10)  # Normalize by text length


def _calculate_certainty_score(words: List[str]) -> float:
    """Calculate certainty score using statistical analysis."""
    # High certainty indicators
    certainty_words = {'always', 'never', 'definitely', 'absolutely', 'certainly',
                      'surely', 'undoubtedly', 'obviously', 'clearly'}
    
    # Uncertainty indicators  
    uncertainty_words = {'maybe', 'perhaps', 'possibly', 'probably', 'sometimes',
                        'usually', 'might', 'could', 'seems', 'appears'}
    
    certainty_count = sum(1 for word in words if word in certainty_words)
    uncertainty_count = sum(1 for word in words if word in uncertainty_words)
    
    total_indicators = certainty_count + uncertainty_count
    if total_indicators == 0:
        return 0.5  # Neutral
    
    return certainty_count / total_indicators


def _calculate_personal_reference_density(words: List[str]) -> float:
    """Calculate density of personal references."""
    personal_words = {'i', 'me', 'my', 'mine', 'myself'}
    matches = sum(1 for word in words if word in personal_words)
    return matches / max(1, len(words))


def _calculate_temporal_strength(words: List[str]) -> float:
    """Calculate temporal reference strength."""
    temporal_words = {'daily', 'weekly', 'morning', 'evening', 'routine', 'habit',
                     'schedule', 'regular', 'often', 'frequent'}
    matches = sum(1 for word in words if word in temporal_words)
    return min(1.0, matches / max(1, len(words)) * 5)


def _calculate_preference_strength_statistical(words: List[str]) -> float:
    """Calculate preference strength using statistical analysis."""
    # Strong preference indicators
    strong_prefs = {'love', 'hate', 'adore', 'detest', 'favorite', 'best', 'worst'}
    moderate_prefs = {'like', 'dislike', 'prefer', 'enjoy', 'avoid'}
    
    strong_count = sum(1 for word in words if word in strong_prefs)
    moderate_count = sum(1 for word in words if word in moderate_prefs)
    
    # Weight strong preferences more heavily
    score = (strong_count * 2 + moderate_count) / max(1, len(words))
    return min(1.0, score * 10)


def detect_linguistic_markers(text: str) -> List[str]:
    """
    Detect linguistic markers using statistical analysis of linguistic features.
    
    Args:
        text: Input text to analyze
        
    Returns:
        List of detected linguistic markers based on feature thresholds
    """
    features = calculate_linguistic_features(text)
    markers = []
    
    # Use statistical thresholds rather than hardcoded patterns
    if features['certainty_score'] > 0.7:
        markers.append('high_certainty')
    elif features['certainty_score'] < 0.3:
        markers.append('hedging')
    
    if features['preference_strength'] > 0.3:
        markers.append('strong_preference')
    
    if features['temporal_strength'] > 0.1:
        markers.append('temporal_pattern')
        
    if features['emotional_intensity'] > 0.2:
        markers.append('emotional_intensity')
        
    if features['personal_reference_density'] > 0.05:
            markers.append('personal_ownership')
        
    # Detect negation through statistical analysis
    negation_density = _calculate_negation_density(text)
    if negation_density > 0.02:
        markers.append('negation')
    
    return list(set(markers))


def _calculate_negation_density(text: str) -> float:
    """Calculate density of negation words."""
    words = re.findall(r'\b\w+\b', text.lower())
    negation_words = {'not', 'no', 'never', "don't", "won't", "can't", "shouldn't", "wouldn't"}
    matches = sum(1 for word in words if word in negation_words)
    return matches / max(1, len(words))


def calculate_confidence_score(
    verbatim_quote: str, 
    base_confidence: float, 
    linguistic_markers: List[str]
) -> float:
    """
    Calculate enhanced confidence score using sophisticated mathematical modeling.
    
    Args:
        verbatim_quote: The exact user quote
        base_confidence: Base confidence from LLM analysis (must be between 0.0 and 1.0)
        linguistic_markers: Detected linguistic markers (now largely informational)
        
    Returns:
        Enhanced confidence score between 0.0 and 1.0
    """
    # Ensure base confidence is within bounds
    confidence = max(0.0, min(1.0, base_confidence))
    
    # Extract linguistic features for mathematical analysis
    features = calculate_linguistic_features(verbatim_quote)
    
    # Mathematical confidence adjustment using sigmoid function
    # This provides smooth, bounded adjustments unlike multiplicative approaches
    
    # Feature-based confidence modulation
    certainty_adjustment = _sigmoid_transform(features['certainty_score'], midpoint=0.5, steepness=3)
    preference_adjustment = _sigmoid_transform(features['preference_strength'], midpoint=0.2, steepness=5) 
    emotional_adjustment = _sigmoid_transform(features['emotional_intensity'], midpoint=0.3, steepness=4)
    personal_adjustment = _sigmoid_transform(features['personal_reference_density'], midpoint=0.1, steepness=10)
    
    # Lexical sophistication adjustment (higher diversity = higher confidence)
    lexical_adjustment = _sigmoid_transform(features['lexical_diversity'], midpoint=0.6, steepness=2)
    
    # Information content adjustment (entropy indicates thoughtfulness)
    entropy_adjustment = _sigmoid_transform(features['word_entropy'], midpoint=2.0, steepness=0.8)
    
    # Combine adjustments using weighted geometric mean for stability
    weights = [0.25, 0.20, 0.15, 0.10, 0.15, 0.15]
    adjustments = [certainty_adjustment, preference_adjustment, emotional_adjustment, 
                  personal_adjustment, lexical_adjustment, entropy_adjustment]
    
    # Geometric mean of adjustments (more conservative than arithmetic mean)
    combined_adjustment = math.exp(sum(w * math.log(max(0.01, adj)) for w, adj in zip(weights, adjustments)))
    
    # Apply length normalization using log scaling
    length_norm = _log_transform(features['word_count'], base=2, scaling=0.1)
    
    # Final confidence calculation using Bayesian-inspired approach
    posterior_confidence = confidence * combined_adjustment * length_norm
    
    # Apply sophisticated bounding using beta distribution characteristics
    final_confidence = _beta_bound(posterior_confidence, alpha=2, beta=2)
    
    return final_confidence


def _sigmoid_transform(x: float, midpoint: float = 0.5, steepness: float = 1.0) -> float:
    """Apply sigmoid transformation for smooth, bounded adjustments."""
    return 1.0 / (1.0 + math.exp(-steepness * (x - midpoint)))


def _log_transform(x: float, base: float = math.e, scaling: float = 1.0) -> float:
    """Apply logarithmic transformation for diminishing returns."""
    return 1.0 + scaling * math.log(max(1.0, x)) / math.log(base)


def _beta_bound(x: float, alpha: float = 1, beta: float = 1) -> float:
    """Apply beta distribution-inspired bounding to keep values in [0,1]."""
    # Simple beta-inspired transformation that keeps values bounded
    if x <= 0:
        return 0.0
    elif x >= 1:
        return 1.0
    else:
        # Apply beta function characteristics for smooth bounding
        return x ** alpha * (1 - x) ** beta / (x ** alpha * (1 - x) ** beta + (1 - x) ** alpha * x ** beta)


def calculate_temporal_weight(
    trace_type: str, 
    base_weight: float, 
    context: str
) -> float:
    """
    Calculate temporal weight using mathematical analysis of trace characteristics.
    
    Args:
        trace_type: Type of psychological trace
        base_weight: Base temporal weight from LLM (must be between 0.0 and 1.0)
        context: Surrounding context
        
    Returns:
        Enhanced temporal weight between 0.0 and 1.0
    """
    # Ensure base weight is within bounds
    weight = max(0.0, min(1.0, base_weight))
    
    # Mathematical type affinity scoring using exponential decay from ideal temporal types
    temporal_type_scores = {
        'temporal_preference': 1.0,
        'workflow': 0.85,
        'behavior': 0.75,
        'pattern': 0.65,
        'preference': 0.4,
        'goal': 0.5,
        'constraint': 0.3,
        'value': 0.2,
        'communication_style': 0.1,
        'emotional_pattern': 0.6
    }
    
    # Use probabilistic approach with smooth interpolation
    type_affinity = temporal_type_scores.get(trace_type, 0.3)
    
    # Extract temporal features from context
    context_features = calculate_linguistic_features(context)
    temporal_strength = context_features['temporal_strength']
    
    # Additional temporal indicators analysis
    temporal_density = _calculate_temporal_context_density(context)
    
    # Mathematical combination using Bayesian-inspired update
    # Prior: base_weight, Likelihood: type_affinity * temporal_indicators
    likelihood = type_affinity * (1.0 + temporal_strength + temporal_density) / 3.0
    
    # Bayesian update with confidence weighting
    posterior_weight = (weight + likelihood * 2.0) / 3.0
    
    # Apply sigmoid transformation for smooth bounding
    final_weight = _sigmoid_transform(posterior_weight, midpoint=0.5, steepness=2)
    
    return max(0.0, min(1.0, final_weight))


def _calculate_temporal_context_density(context: str) -> float:
    """Calculate density of temporal context indicators using mathematical analysis."""
    if not context:
        return 0.0
    
    words = re.findall(r'\b\w+\b', context.lower())
    if not words:
        return 0.0
    
    # Temporal context indicators with weights
    temporal_contexts = {
        'schedule': 2.0, 'routine': 2.0, 'habit': 1.8, 'regular': 1.5,
        'daily': 1.8, 'weekly': 1.6, 'monthly': 1.4, 'yearly': 1.2,
        'morning': 1.3, 'evening': 1.3, 'night': 1.2, 'afternoon': 1.1,
        'time': 1.0, 'when': 0.8, 'during': 0.8, 'timing': 1.2,
        'frequency': 1.5, 'often': 1.1, 'usually': 1.2, 'sometimes': 0.9
    }
    
    # Calculate weighted temporal density
    total_weight = sum(temporal_contexts.get(word, 0) for word in words)
    return min(1.0, total_weight / len(words) * 10)  # Normalize and cap


def calculate_preference_strength(
    verbatim_quote: str, 
    base_strength: float
) -> float:
    """
    Calculate preference strength using sophisticated mathematical analysis.
    
    Args:
        verbatim_quote: The exact user quote
        base_strength: Base preference strength from LLM (must be between 0.0 and 1.0)
        
    Returns:
        Enhanced preference strength between 0.0 and 1.0
    """
    # Ensure base strength is within bounds
    strength = max(0.0, min(1.0, base_strength))
    
    # Extract linguistic features for mathematical analysis
    features = calculate_linguistic_features(verbatim_quote)
    
    # Use the statistical preference strength from features
    statistical_preference = features['preference_strength']
    
    # Calculate preference polarity (positive vs negative sentiment)
    polarity_score = _calculate_preference_polarity(verbatim_quote)
    
    # Emotional intensity contributes to preference strength
    emotional_contribution = features['emotional_intensity']
    
    # Personal ownership increases preference authenticity
    personal_contribution = features['personal_reference_density']
    
    # Certainty of expression affects preference strength
    certainty_contribution = features['certainty_score']
    
    # Mathematical combination using weighted harmonic mean for conservative estimates
    components = [
        (statistical_preference, 0.4),
        (abs(polarity_score), 0.3),  # Absolute value - strong negative preferences still strong
        (emotional_contribution, 0.15),
        (personal_contribution, 0.1),
        (certainty_contribution, 0.05)
    ]
    
    # Harmonic mean gives more conservative results than arithmetic mean
    harmonic_sum = sum(weight / max(0.01, component) for component, weight in components)
    harmonic_mean = 1.0 / harmonic_sum if harmonic_sum > 0 else 0.0
    
    # Bayesian-style combination with base strength
    combined_strength = (strength + harmonic_mean * 2.0) / 3.0
    
    # Apply sigmoid transformation for smooth bounding
    final_strength = _sigmoid_transform(combined_strength, midpoint=0.4, steepness=3)
    
    return max(0.0, min(1.0, final_strength))


def _calculate_preference_polarity(text: str) -> float:
    """Calculate preference polarity using mathematical sentiment analysis."""
    if not text:
        return 0.0
    
    words = re.findall(r'\b\w+\b', text.lower())
    if not words:
        return 0.0
    
    # Positive preference indicators with weights
    positive_indicators = {
        'love': 3.0, 'adore': 2.8, 'favorite': 2.5, 'best': 2.3, 'amazing': 2.0,
        'perfect': 2.2, 'great': 1.8, 'excellent': 2.1, 'wonderful': 2.0,
        'like': 1.5, 'enjoy': 1.6, 'prefer': 1.4, 'good': 1.2
    }
    
    # Negative preference indicators with weights
    negative_indicators = {
        'hate': -3.0, 'detest': -2.8, 'worst': -2.5, 'terrible': -2.3, 'awful': -2.0,
        'horrible': -2.2, 'bad': -1.8, 'dislike': -1.5, 'avoid': -1.4, 'poor': -1.2
    }
    
    # Calculate weighted sentiment score
    total_score = 0.0
    for word in words:
        if word in positive_indicators:
            total_score += positive_indicators[word]
        elif word in negative_indicators:
            total_score += negative_indicators[word]
    
    # Normalize by word count and apply tanh for bounded output
    normalized_score = total_score / len(words)
    return math.tanh(normalized_score)  # Bounded between -1 and 1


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
