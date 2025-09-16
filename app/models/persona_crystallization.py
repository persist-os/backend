"""
Pydantic models for Persona Crystallization System (APCS).

This module defines data models for psychological trace extraction and insight crystallization
that transforms static persona generation into a living psychological fingerprint system.

TODO: Make sure these models align with all the validators, cross referencing every field name and variable. Make sure each LLM gets the appropriate model and instructions to adhere to it.
TODO: Verify each model aligns with the frontend crystallization-schema.ts
"""

from typing import List, Optional, Dict, Any, Literal
from pydantic import BaseModel, Field, validator
from datetime import datetime
from enum import Enum


class TraceType(str, Enum):
    """Enumeration of psychological trace types"""
    PREFERENCE = "preference"
    BEHAVIOR = "behavior"
    GOAL = "goal"
    CONSTRAINT = "constraint"
    PATTERN = "pattern"
    VALUE = "value"
    WORKFLOW = "workflow"
    COMMUNICATION_STYLE = "communication_style"
    TEMPORAL_PREFERENCE = "temporal_preference"
    EMOTIONAL_PATTERN = "emotional_pattern"


class TraceMetadata(BaseModel):
    """Metadata for psychological traces - matches Convex schema exactly"""
    conversation_id: str = Field(..., description="ID of the source conversation")
    message_timestamp: float = Field(..., description="Unix timestamp of source message")
    extraction_timestamp: float = Field(default_factory=lambda: datetime.now().timestamp())
    linguistic_markers: List[str] = Field(default_factory=list, description="Linguistic indicators found")
    context_length: float = Field(..., description="Length of surrounding context (float for Convex)")
    user_id: str = Field(..., description="User who owns this trace")
    
    class Config:
        populate_by_name = True


class EvolutionEvent(BaseModel):
    """Represents a change in crystallized insight over time"""
    timestamp: float = Field(..., description="When the evolution occurred")
    event_type: Literal["strengthened", "weakened", "contradicted", "refined"] = Field(...)
    old_value: Optional[str] = Field(None, description="Previous insight value")
    new_value: str = Field(..., description="Updated insight value")
    trigger_trace_id: str = Field(..., description="Trace that triggered this evolution (Convex ID format)")
    confidence_change: float = Field(..., description="Change in confidence score")
    reason: str = Field(..., description="Explanation for the evolution")
    
    class Config:
        populate_by_name = True


class PersonaTrace(BaseModel):
    """Individual psychological observation from conversation - matches Convex schema exactly"""
    # Required fields for Convex schema
    trace_id: str = Field(..., description="Unique identifier for this trace")
    user_id: str = Field(..., description="User who owns this trace")
    conversation_id: str = Field(..., description="Conversation ID (will be converted to Convex ID format)")
    trace_type: TraceType = Field(..., description="Category of psychological insight")
    verbatim_quote: str = Field(..., description="Exact user words, preserved precisely")
    extracted_insight: str = Field(..., description="Psychological interpretation")
    confidence: float = Field(..., ge=0.0, le=1.0, description="Confidence based on linguistic markers")
    context: str = Field(..., description="Surrounding conversation context")
    temporal_weight: float = Field(..., ge=0.0, le=1.0, description="Time-sensitivity of insight")
    preference_strength: float = Field(..., ge=0.0, le=1.0, description="Intensity of user feeling")
    metadata: TraceMetadata = Field(..., description="Trace metadata")
    
    # Optional fields for enhanced analysis
    behavioral_consistency: Optional[float] = Field(None, ge=0.0, le=1.0, description="Consistency with other behavioral traces")
    contextual_relevance: Optional[float] = Field(None, ge=0.0, le=1.0, description="Relevance within conversation context")
    contradiction_flags: Optional[List[str]] = Field(None, description="IDs of contradicting traces")
    crystallization_priority: Optional[float] = Field(None, ge=0.0, le=1.0, description="Priority for crystallization processing")
    emotional_valence: Optional[float] = Field(None, ge=-1.0, le=1.0, description="Emotional tone (-1 to 1)")
    last_accessed: Optional[float] = Field(None, description="Timestamp of last access for optimization")
    processing_version: Optional[str] = Field(None, description="Version of processing that extracted this")
    quality_score: Optional[float] = Field(None, ge=0.0, le=1.0, description="Overall quality assessment of the trace")
    semantic_tags: Optional[List[str]] = Field(None, description="Semantic categorization tags")
    source_message_index: Optional[float] = Field(None, ge=0.0, description="Index of the message that generated this trace")
    
    # Legacy field for backward compatibility
    convex_id: Optional[str] = Field(None, description="Convex document ID (_id field)")
    
    @validator('confidence', 'temporal_weight', 'preference_strength', 'behavioral_consistency', 
               'contextual_relevance', 'crystallization_priority', 'quality_score')
    def validate_scores(cls, v):
        """Ensure scores are within valid range"""
        if v is not None and not 0.0 <= v <= 1.0:
            raise ValueError('Score must be between 0.0 and 1.0')
        return v
    
    @validator('emotional_valence')
    def validate_emotional_valence(cls, v):
        """Ensure emotional valence is within valid range"""
        if v is not None and not -1.0 <= v <= 1.0:
            raise ValueError('Emotional valence must be between -1.0 and 1.0')
        return v
    
    @validator('verbatim_quote')
    def validate_quote(cls, v):
        """Ensure verbatim quote is not empty"""
        if not v or not v.strip():
            raise ValueError('Verbatim quote cannot be empty')
        return v.strip()
    
    class Config:
        populate_by_name = True
        json_schema_extra = {
            "example": {
                "trace_id": "trace_123456",
                "user_id": "user_456",
                "conversation_id": "conv_789",
                "trace_type": "preference",
                "verbatim_quote": "I always prefer to work in the morning when my mind is fresh",
                "extracted_insight": "User has strong temporal preference for morning productivity",
                "confidence": 0.9,
                "context": "Discussion about daily routines and productivity optimization",
                "temporal_weight": 0.7,
                "preference_strength": 0.9,
                "behavioral_consistency": 0.85,
                "contextual_relevance": 0.9,
                "crystallization_priority": 0.8,
                "emotional_valence": 0.3,
                "quality_score": 0.88,
                "semantic_tags": ["temporal_preference", "productivity", "routine"],
                "source_message_index": 2.0,
                "processing_version": "v1.2.0",
                "metadata": {
                    "conversation_id": "conv_789",
                    "message_timestamp": 1642678800.0,
                    "extraction_timestamp": 1642678900.0,
                    "linguistic_markers": ["always", "prefer"],
                    "context_length": 150.0,
                    "user_id": "user_456"
                }
            }
        }


class CrystallizedInsight(BaseModel):
    """Stable psychological pattern from multiple traces"""
    insight_id: str = Field(..., description="Unique identifier for this insight")
    insight_type: str = Field(..., description="Category of crystallized pattern")
    crystallized_insight: str = Field(..., description="Stable psychological pattern")
    confidence: float = Field(..., ge=0.0, le=1.0, description="Aggregated confidence score")
    supporting_traces: List[str] = Field(..., description="Evidence trace IDs (Convex ID format)")
    contradiction_flags: List[str] = Field(default_factory=list, description="Conflicting trace IDs (Convex ID format)")
    evolution_history: List[EvolutionEvent] = Field(default_factory=list, description="Change timeline")
    temporal_stability: float = Field(..., ge=0.0, le=1.0, description="Resistance to change")
    cross_pattern_correlations: List[str] = Field(default_factory=list, description="Related insight IDs (Convex ID format)")
    creation_timestamp: float = Field(default_factory=lambda: datetime.now().timestamp())
    last_updated: float = Field(default_factory=lambda: datetime.now().timestamp())
    user_id: str = Field(..., description="User who owns this insight")
    metadata: Dict[str, Any] = Field(default_factory=dict, description="Rich metadata from LLM analysis and processing")
    
    @validator('confidence', 'temporal_stability')
    def validate_scores(cls, v):
        """Ensure scores are within valid range"""
        if not 0.0 <= v <= 1.0:
            raise ValueError('Score must be between 0.0 and 1.0')
        return v
    
    @validator('supporting_traces')
    def validate_supporting_traces(cls, v):
        """Ensure at least one supporting trace and validate Convex ID format"""
        if not v:
            raise ValueError('At least one supporting trace is required')
        
        # Validate Convex ID format (basic pattern: alphanumeric, no spaces)
        convex_id_pattern = r'^[a-z0-9]+$'
        import re
        for trace_id in v:
            if not isinstance(trace_id, str) or not re.match(convex_id_pattern, trace_id):
                raise ValueError(f'Invalid Convex ID format: {trace_id}')
        
        return v
    
    @validator('contradiction_flags', 'cross_pattern_correlations')
    def validate_id_lists(cls, v):
        """Validate Convex ID format for ID lists"""
        if not v:  # Empty lists are allowed
            return v
            
        convex_id_pattern = r'^[a-z0-9]+$'
        import re
        for item_id in v:
            if not isinstance(item_id, str) or not re.match(convex_id_pattern, item_id):
                raise ValueError(f'Invalid Convex ID format: {item_id}')
        
        return v
    
    class Config:
        populate_by_name = True
        json_schema_extra = {
            "example": {
                "insight_id": "insight_789",
                "insight_type": "productivity_pattern",
                "crystallized_insight": "User consistently demonstrates peak productivity during morning hours (7-10 AM) with strong preference for focused, uninterrupted work sessions",
                "confidence": 0.85,
                "supporting_traces": ["trace_123", "trace_124", "trace_125"],
                "contradiction_flags": [],
                "evolution_history": [],
                "temporal_stability": 0.8,
                "cross_pattern_correlations": ["insight_790", "insight_791"],
                "metadata": {
                    "psychological_depth": "Deep analysis of underlying motivations and patterns",
                    "supporting_evidence": "Strong evidence from multiple consistent observations",
                    "llm_metadata": {
                        "pattern_strength": "high",
                        "cross_domain_relevance": "medium",
                        "emotional_intensity": "medium",
                        "behavioral_consistency": "high",
                        "evolution_potential": "stable"
                    },
                    "generation_method": "llm_crystallization",
                    "trace_count": 3,
                    "avg_trace_confidence": 0.87,
                    "time_span_days": 14.5
                },
                "creation_timestamp": 1642678800.0,
                "last_updated": 1642678800.0,
                "user_id": "user_456"
            }
        }


# === API Request/Response Models ===

class ExtractTracesRequest(BaseModel):
    """Request model for trace extraction endpoint"""
    user_id: str = Field(..., description="User identifier")
    conversation_data: Dict[str, Any] = Field(..., description="Conversation data to analyze")
    session_id: Optional[str] = Field(None, description="Optional session identifier")
    
    class Config:
        json_schema_extra = {
            "example": {
                "user_id": "user_456",
                "conversation_data": {
                    "messages": [
                        {"role": "user", "content": "I always work best in the morning", "timestamp": 1642678800}
                    ],
                    "conversation_id": "conv_789"
                },
                "session_id": "session_123"
            }
        }


class ExtractTracesResponse(BaseModel):
    """Response model for trace extraction endpoint"""
    traces: List[PersonaTrace] = Field(..., description="Extracted psychological traces")
    extraction_metadata: Dict[str, Any] = Field(..., description="Processing metadata")
    processing_time_ms: float = Field(..., description="Time taken for extraction")
    
    class Config:
        json_schema_extra = {
            "example": {
                "traces": [],
                "extraction_metadata": {
                    "total_messages_analyzed": 5,
                    "traces_found": 3,
                    "average_confidence": 0.75
                },
                "processing_time_ms": 1500.0
            }
        }


class CrystallizeInsightsRequest(BaseModel):
    """Request model for insight crystallization endpoint"""
    user_id: str = Field(..., description="User identifier")
    trace_ids: Optional[List[str]] = Field(None, description="Specific traces to crystallize")
    min_confidence: float = Field(0.6, ge=0.0, le=1.0, description="Minimum confidence threshold")
    
    class Config:
        json_schema_extra = {
            "example": {
                "user_id": "user_456",
                "trace_ids": ["trace_123", "trace_124"],
                "min_confidence": 0.7
            }
        }


class CrystallizeInsightsResponse(BaseModel):
    """Response model for insight crystallization endpoint"""
    insights: List[CrystallizedInsight] = Field(..., description="Crystallized insights")
    crystallization_metadata: Dict[str, Any] = Field(..., description="Processing metadata")
    processing_time_ms: float = Field(..., description="Time taken for crystallization")
    
    class Config:
        json_schema_extra = {
            "example": {
                "insights": [],
                "crystallization_metadata": {
                    "traces_processed": 10,
                    "insights_created": 3,
                    "insights_updated": 2
                },
                "processing_time_ms": 2000.0
            }
        }


class GetInsightsResponse(BaseModel):
    """Response model for retrieving user insights"""
    insights: List[CrystallizedInsight] = Field(..., description="User's crystallized insights")
    user_metadata: Dict[str, Any] = Field(..., description="User insight statistics")
    
    class Config:
        json_schema_extra = {
            "example": {
                "insights": [],
                "user_metadata": {
                    "total_insights": 15,
                    "most_recent_update": 1642678800.0,
                    "average_confidence": 0.78,
                    "stability_score": 0.82
                }
            }
        }


# === Processing Result Models ===

class LLMExtractionResult(BaseModel):
    """Result from LLM trace extraction"""
    raw_response: str = Field(..., description="Raw LLM response")
    parsed_traces: List[Dict[str, Any]] = Field(..., description="Parsed trace data")
    extraction_errors: List[str] = Field(default_factory=list, description="Parsing errors")
    processing_metadata: Dict[str, Any] = Field(default_factory=dict, description="LLM metadata")
    
    class Config:
        populate_by_name = True


class CrystallizationResult(BaseModel):
    """Result from insight crystallization process"""
    new_insights: List[CrystallizedInsight] = Field(default_factory=list)
    updated_insights: List[CrystallizedInsight] = Field(default_factory=list)
    pattern_correlations: Dict[str, List[str]] = Field(default_factory=dict)
    contradiction_analysis: Dict[str, Any] = Field(default_factory=dict)
    processing_metadata: Dict[str, Any] = Field(default_factory=dict)
    
    class Config:
        populate_by_name = True


# === Error Models ===

class PersonaCrystallizationError(BaseModel):
    """Error response model for persona crystallization endpoints"""
    error_type: str = Field(..., description="Type of error")
    error_message: str = Field(..., description="Human-readable error message")
    error_details: Optional[Dict[str, Any]] = Field(None, description="Additional error context")
    request_id: Optional[str] = Field(None, description="Request identifier for debugging")
    
    class Config:
        json_schema_extra = {
            "example": {
                "error_type": "validation_error",
                "error_message": "Invalid conversation data format",
                "error_details": {"field": "conversation_data", "issue": "missing messages array"},
                "request_id": "req_123456"
            }
        }
