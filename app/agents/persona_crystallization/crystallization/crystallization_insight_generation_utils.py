"""
Insight generation utilities for crystallization system.

This module contains utilities for generating human-readable insight text
and creating crystallized insights from traces.
"""

import uuid
import logging
import json
from typing import List, Dict, Any
from collections import Counter
from app.models.persona_crystallization import PersonaTrace, CrystallizedInsight
from app.agents.persona_crystallization.traces.psychological_analysis import extract_key_concepts
from app.agents.persona_crystallization.crystallization.crystallization_confidence_utils import calculate_aggregated_confidence
from app.agents.persona_crystallization.crystallization.crystallization_temporal_utils import calculate_temporal_stability
from app.agents.chat_engine.agent_factory import create_agent


logger = logging.getLogger(__name__)


def _clean_markdown_json(text: str) -> str:
    """
    Clean markdown code blocks from LLM response to extract JSON content.
    
    Args:
        text: Raw LLM response that might contain markdown
        
    Returns:
        Cleaned text with markdown removed
    """
    import re
    
    # Remove markdown code blocks (```json...``` or ```...```)
    # First try to find JSON specifically wrapped in ```json...```
    json_match = re.search(r'```json\s*\n?(.*?)\n?```', text, re.DOTALL | re.IGNORECASE)
    if json_match:
        return json_match.group(1).strip()
    
    # Fall back to any code block ```...```
    code_match = re.search(r'```.*?\n?(.*?)\n?```', text, re.DOTALL)
    if code_match:
        return code_match.group(1).strip()
    
    # If no code blocks found, return original text
    return text.strip()


# Templates removed - now using dynamic LLM generation via Agno agent


async def generate_insight_text(traces: List[PersonaTrace], user_id: str) -> Dict[str, Any]:
    """
    Generate comprehensive crystallized insight from traces using LLM analysis.
    
    Args:
        traces: List of PersonaTrace objects to generate insight from
        user_id: User ID for agent context
        
    Returns:
        Dictionary containing insight text and rich metadata
    """
    if not traces:
        return {
            "crystallized_insight": "No insight available - insufficient trace data",
            "insight_type": "unknown",
            "confidence_assessment": 0.0,
            "psychological_depth": "Insufficient data for analysis",
            "temporal_stability": 0.0,
            "supporting_evidence": "No traces provided",
            "metadata": {
                "pattern_strength": "low",
                "cross_domain_relevance": "low",
                "emotional_intensity": "low",
                "behavioral_consistency": "low",
                "evolution_potential": "unknown"
            }
        }
    
    try:
        # Create agent for insight crystallization
        agent = create_agent(
            user_id=user_id,
            session_id=f"insight_crystallization_{uuid.uuid4().hex[:8]}",
            notepad_context=None,
            agent_type="insight_crystallization"
        )
        
        # Prepare traces data for analysis
        traces_data = []
        for trace in traces:
            traces_data.append({
                "trace_type": trace.trace_type.value,
                "verbatim_quote": trace.verbatim_quote,
                "extracted_insight": trace.extracted_insight,
                "confidence": trace.confidence,
                "temporal_weight": trace.temporal_weight,
                "preference_strength": trace.preference_strength,
                "context": trace.context,
                "timestamp": trace.metadata.extraction_timestamp
            })
        
        # Build analysis context
        analysis_context = {
            "traces": traces_data,
            "trace_count": len(traces),
            "avg_confidence": sum(trace.confidence for trace in traces) / len(traces),
            "time_span_days": calculate_time_span_days(traces),
            "dominant_trace_type": determine_insight_type(traces)
        }
        
        # Create prompt for insight crystallization
        prompt = f"""Analyze and crystallize the following psychological traces into a comprehensive insight:

## Traces to Analyze:
{json.dumps(traces_data, indent=2)}

## Context:
- Total traces: {len(traces)}
- Average confidence: {analysis_context['avg_confidence']:.2f}
- Time span: {analysis_context['time_span_days']:.1f} days
- Dominant pattern: {analysis_context['dominant_trace_type']}

Synthesize these traces into a rich, psychologically insightful understanding of this person's pattern. Focus on authentic voice, deeper motivations, and actionable psychological understanding."""
        
        # Generate insight via LLM
        response = agent.run(prompt, stream=False)
        
        # Parse and validate response
        if hasattr(response, 'content'):
            response_text = response.content
        else:
            response_text = str(response)
        
        # Clean markdown code blocks if present
        cleaned_response = _clean_markdown_json(response_text)
        
        # Try to parse JSON response
        try:
            insight_data = json.loads(cleaned_response)
            
            # Validate required fields
            required_fields = [
                "crystallized_insight", "insight_type", "confidence_assessment",
                "psychological_depth", "temporal_stability", "supporting_evidence", "metadata"
            ]
            
            for field in required_fields:
                if field not in insight_data:
                    logger.warning(f"Missing field {field} in insight response")
                    insight_data[field] = _get_default_field_value(field)
            
            # Validate metadata structure
            if "metadata" in insight_data and isinstance(insight_data["metadata"], dict):
                metadata_fields = [
                    "pattern_strength", "cross_domain_relevance", "emotional_intensity",
                    "behavioral_consistency", "evolution_potential"
                ]
                for field in metadata_fields:
                    if field not in insight_data["metadata"]:
                        insight_data["metadata"][field] = "medium"
            
            return insight_data
            
        except json.JSONDecodeError:
            logger.warning(f"Failed to parse JSON from insight response: {response_text[:200]}...")
            # Fallback to simple text insight
            return {
                "crystallized_insight": response_text,
                "insight_type": determine_insight_type(traces),
                "confidence_assessment": sum(trace.confidence for trace in traces) / len(traces),
                "psychological_depth": "Generated from template due to parsing error",
                "temporal_stability": calculate_temporal_stability(traces),
                "supporting_evidence": f"Based on {len(traces)} traces with average confidence {sum(trace.confidence for trace in traces) / len(traces):.2f}",
                "metadata": {
                    "pattern_strength": "medium",
                    "cross_domain_relevance": "medium",
                    "emotional_intensity": "medium",
                    "behavioral_consistency": "medium",
                    "evolution_potential": "evolving"
                }
            }
            
    except Exception as e:
        logger.error(f"Error generating insight text: {str(e)}")
        # Return fallback insight
        return {
            "crystallized_insight": f"Pattern identified from {len(traces)} observations requiring further analysis",
            "insight_type": determine_insight_type(traces),
            "confidence_assessment": 0.5,
            "psychological_depth": "Analysis error - requires manual review",
            "temporal_stability": 0.5,
            "supporting_evidence": f"Error during processing of {len(traces)} traces",
            "metadata": {
                "pattern_strength": "low",
                "cross_domain_relevance": "unknown",
                "emotional_intensity": "unknown",
                "behavioral_consistency": "unknown",
                "evolution_potential": "unknown"
            }
        }


def determine_insight_type(traces: List[PersonaTrace]) -> str:
    """
    Determine the most appropriate insight type based on trace types.
    
    Args:
        traces: List of PersonaTrace objects
        
    Returns:
        The most common trace type as the insight type
    """
    if not traces:
        return "unknown"
    
    trace_types = [trace.trace_type.value for trace in traces]
    most_common_type = Counter(trace_types).most_common(1)[0][0]
    return most_common_type


async def create_insight_structure(
    user_id: str,
    group_traces: List[PersonaTrace],
    contradiction_flags: List[str] = None,
    cross_pattern_correlations: List[str] = None,
    max_confidence_threshold: float = 0.95
) -> CrystallizedInsight:
    """
    Create a CrystallizedInsight object from processed trace data.
    
    Args:
        user_id: ID of the user who owns the insight
        group_traces: List of traces supporting this insight
        contradiction_flags: List of contradiction flags (optional)
        cross_pattern_correlations: List of cross-pattern correlations (optional)
        max_confidence_threshold: Maximum confidence threshold
        
    Returns:
        Constructed CrystallizedInsight object
    """
    # Generate insight using LLM
    insight_data = await generate_insight_text(group_traces, user_id)
    
    # Generate insight ID
    insight_id = f"insight_{uuid.uuid4().hex[:12]}"
    
    # Get insight text from LLM response
    insight_text = insight_data.get("crystallized_insight", "Generated insight text not available")
    
    # Use LLM-determined insight type, fallback to trace analysis
    insight_type = insight_data.get("insight_type", determine_insight_type(group_traces))
    
    # Use LLM confidence assessment, fallback to calculated confidence
    llm_confidence = insight_data.get("confidence_assessment", 0.0)
    calculated_confidence = calculate_aggregated_confidence(group_traces, max_confidence_threshold)
    # Take the more conservative confidence score
    confidence = min(llm_confidence, calculated_confidence)
    
    # Get supporting trace IDs (use Convex IDs for validation)
    supporting_traces = [trace.convex_id for trace in group_traces if trace.convex_id]
    
    # Use LLM temporal stability, fallback to calculated
    llm_temporal_stability = insight_data.get("temporal_stability", 0.0)
    calculated_temporal_stability = calculate_temporal_stability(group_traces)
    temporal_stability = max(llm_temporal_stability, calculated_temporal_stability)
    
    # Create the insight with enhanced metadata
    insight = CrystallizedInsight(
        insight_id=insight_id,
        insight_type=insight_type,
        crystallized_insight=insight_text,
        confidence=confidence,
        supporting_traces=supporting_traces,
        contradiction_flags=contradiction_flags or [],
        evolution_history=[],
        temporal_stability=temporal_stability,
        cross_pattern_correlations=cross_pattern_correlations or [],
        user_id=user_id
    )
    
    # Add rich metadata from LLM analysis
    insight.metadata = {
        "psychological_depth": insight_data.get("psychological_depth", ""),
        "supporting_evidence": insight_data.get("supporting_evidence", ""),
        "llm_metadata": insight_data.get("metadata", {}),
        "generation_method": "llm_crystallization",
        "trace_count": len(group_traces),
        "avg_trace_confidence": sum(trace.confidence for trace in group_traces) / len(group_traces),
        "time_span_days": calculate_time_span_days(group_traces),
        "llm_confidence_assessment": insight_data.get("confidence_assessment", 0.0),
        "llm_temporal_stability": insight_data.get("temporal_stability", 0.0),
        "creation_context": "crystallization_service",
        "traces_processed": len(group_traces)
    }
    
    return insight


def extract_top_concepts(traces: List[PersonaTrace], max_concepts: int = 5) -> List[str]:
    """
    Extract the top concepts from a list of traces.
    
    Args:
        traces: List of PersonaTrace objects
        max_concepts: Maximum number of concepts to return
        
    Returns:
        List of top concepts by frequency
    """
    all_concepts = []
    for trace in traces:
        concepts = extract_key_concepts(trace.extracted_insight)
        all_concepts.extend(concepts)
    
    concept_counts = Counter(all_concepts)
    return [concept for concept, count in concept_counts.most_common(max_concepts)]


def enhance_insight_with_context(
    base_insight: str, 
    traces: List[PersonaTrace],
    additional_context: Dict[str, Any] = None
) -> str:
    """
    Enhance insight text with additional context and details.
    
    Args:
        base_insight: Base insight text to enhance
        traces: Supporting traces for additional context
        additional_context: Optional additional context dictionary
        
    Returns:
        Enhanced insight text
    """
    enhanced_insight = base_insight
    
    # Add temporal context if relevant
    if len(traces) > 1:
        time_span_days = calculate_time_span_days(traces)
        if time_span_days > 30:
            enhanced_insight += f" (observed over {time_span_days:.0f} days)"
        elif time_span_days > 7:
            enhanced_insight += f" (consistent over {time_span_days:.0f} days)"
    
    # Add strength indicators
    unique_contexts = len(set(trace.context_data.get("source", "unknown") for trace in traces))
    if unique_contexts > 2:
        enhanced_insight += f" across {unique_contexts} different contexts"
    
    # Add additional context if provided
    if additional_context:
        if additional_context.get("high_confidence"):
            enhanced_insight += " (high confidence pattern)"
        if additional_context.get("stable_over_time"):
            enhanced_insight += " (temporally stable)"
    
    return enhanced_insight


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


def validate_insight_content_legacy(insight_text: str, min_length: int = 10) -> bool:
    """
    Legacy validation for simple insight text (backward compatibility).
    
    Args:
        insight_text: The insight text to validate
        min_length: Minimum length requirement
        
    Returns:
        True if insight content is valid, False otherwise
    """
    if not insight_text or not isinstance(insight_text, str):
        return False
    
    if len(insight_text.strip()) < min_length:
        return False
    
    # Check for placeholder text
    placeholder_indicators = ["no insight", "insufficient", "unknown", "error"]
    text_lower = insight_text.lower()
    
    return not any(indicator in text_lower for indicator in placeholder_indicators)


def validate_insight_content(insight_data: Dict[str, Any], min_length: int = 10) -> bool:
    """
    Validate that insight content meets enhanced quality requirements.
    
    Args:
        insight_data: Complete insight data dictionary from LLM
        min_length: Minimum length requirement for insight text
        
    Returns:
        True if insight content is valid, False otherwise
    """
    # Check if we have the main insight text
    insight_text = insight_data.get("crystallized_insight", "")
    if not insight_text or not isinstance(insight_text, str):
        return False
    
    if len(insight_text.strip()) < min_length:
        return False
    
    # Check for placeholder text
    placeholder_indicators = ["no insight", "insufficient", "unknown", "error", "not available"]
    text_lower = insight_text.lower()
    
    if any(indicator in text_lower for indicator in placeholder_indicators):
        return False
    
    # Validate confidence score
    confidence = insight_data.get("confidence_assessment", 0.0)
    if not isinstance(confidence, (int, float)) or confidence < 0.3:
        return False
    
    # Check for psychological depth
    psych_depth = insight_data.get("psychological_depth", "")
    if not psych_depth or len(psych_depth.strip()) < 20:
        return False
    
    # Validate insight type
    valid_types = [
        "preference", "behavior", "goal", "constraint", "pattern", "value", 
        "workflow", "communication_style", "temporal_preference", "emotional_pattern"
    ]
    insight_type = insight_data.get("insight_type", "")
    if insight_type not in valid_types:
        return False
    
    return True


def _get_default_field_value(field_name: str) -> Any:
    """
    Get default value for missing insight fields.
    
    Args:
        field_name: Name of the missing field
        
    Returns:
        Appropriate default value for the field
    """
    defaults = {
        "crystallized_insight": "Pattern identified requiring further analysis",
        "insight_type": "pattern",
        "confidence_assessment": 0.5,
        "psychological_depth": "Depth analysis not available",
        "temporal_stability": 0.5,
        "supporting_evidence": "Evidence summary not available",
        "metadata": {
            "pattern_strength": "medium",
            "cross_domain_relevance": "medium",
            "emotional_intensity": "medium",
            "behavioral_consistency": "medium",
            "evolution_potential": "evolving"
        }
    }
    return defaults.get(field_name, "")
