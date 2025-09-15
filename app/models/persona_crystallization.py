"""
Pydantic models for Persona Crystallization System (APCS).

This module defines data models for psychological trace extraction and insight crystallization
that transforms static persona generation into a living psychological fingerprint system.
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
    """Metadata for psychological traces"""
    conversation_id: str = Field(..., description="ID of the source conversation")
    message_timestamp: float = Field(..., description="Unix timestamp of source message")
    extraction_timestamp: float = Field(default_factory=lambda: datetime.now().timestamp())
    linguistic_markers: List[str] = Field(default_factory=list, description="Linguistic indicators found")
    context_length: int = Field(..., description="Length of surrounding context")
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
    """Individual psychological observation from conversation"""
    trace_id: str = Field(..., description="Unique identifier for this trace")
    convex_id: Optional[str] = Field(None, description="Convex document ID (_id field)")
    trace_type: TraceType = Field(..., description="Category of psychological insight")
    verbatim_quote: str = Field(..., description="Exact user words, preserved precisely")
    extracted_insight: str = Field(..., description="Psychological interpretation")
    confidence: float = Field(..., ge=0.0, le=1.0, description="Confidence based on linguistic markers")
    context: str = Field(..., description="Surrounding conversation context")
    temporal_weight: float = Field(..., ge=0.0, le=1.0, description="Time-sensitivity of insight")
    preference_strength: float = Field(..., ge=0.0, le=1.0, description="Intensity of user feeling")
    metadata: TraceMetadata = Field(..., description="Trace metadata")
    
    @validator('confidence', 'temporal_weight', 'preference_strength')
    def validate_scores(cls, v):
        """Ensure scores are within valid range"""
        if not 0.0 <= v <= 1.0:
            raise ValueError('Score must be between 0.0 and 1.0')
        return v
    
    @validator('verbatim_quote')
    def validate_quote(cls, v):
        """Ensure verbatim quote is not empty"""
        if not v or not v.strip():
            raise ValueError('Verbatim quote cannot be empty')
        return v.strip()
    
    class Config:
        populate_by_name = True
        schema_extra = {
            "example": {
                "trace_id": "trace_123456",
                "trace_type": "preference",
                "verbatim_quote": "I always prefer to work in the morning when my mind is fresh",
                "extracted_insight": "User has strong temporal preference for morning productivity",
                "confidence": 0.9,
                "context": "Discussion about daily routines and productivity optimization",
                "temporal_weight": 0.7,
                "preference_strength": 0.9,
                "metadata": {
                    "conversation_id": "conv_789",
                    "message_timestamp": 1642678800.0,
                    "extraction_timestamp": 1642678900.0,
                    "linguistic_markers": ["always", "prefer"],
                    "context_length": 150,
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
        schema_extra = {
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
        schema_extra = {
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
        schema_extra = {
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
        schema_extra = {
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
        schema_extra = {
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
        schema_extra = {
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
        schema_extra = {
            "example": {
                "error_type": "validation_error",
                "error_message": "Invalid conversation data format",
                "error_details": {"field": "conversation_data", "issue": "missing messages array"},
                "request_id": "req_123456"
            }
        }
