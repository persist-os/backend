"""
Enhanced Project Discovery Response Models

Pydantic models for the enhanced project discovery system with field-based confidence tracking.
These models extend the existing system to provide detailed field completion information.
"""

from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any
from datetime import datetime


class FieldCompletionStatus(BaseModel):
    """Status of a single field completion."""
    status: str = Field(..., description="Field completion status: empty, partial, or complete")
    confidence: float = Field(..., ge=0.0, le=1.0, description="Confidence in field completion (0.0-1.0)")
    information: Optional[Any] = Field(None, description="Extracted information for this field")
    last_updated: str = Field(..., description="ISO timestamp of last update")


class FieldCompletionSummary(BaseModel):
    """Summary of field completion across all fingerprint fields."""
    total_fields: int = Field(..., description="Total number of fingerprint fields")
    empty_fields: int = Field(..., description="Number of empty fields")
    partial_fields: int = Field(..., description="Number of partially completed fields")
    complete_fields: int = Field(..., description="Number of completely filled fields")
    completion_percentage: float = Field(..., ge=0.0, le=1.0, description="Overall completion percentage")
    missing_core_fields: int = Field(..., description="Number of missing core fields")
    next_priority_field: Optional[str] = Field(None, description="Next field to prioritize")


class EnhancedFingerprintState(BaseModel):
    """Enhanced fingerprint state with field-based information."""
    current_fingerprint: Optional[Dict[str, Any]] = Field(None, description="Current fingerprint evolution data")
    is_complete: bool = Field(..., description="Whether the fingerprint is considered complete")
    confidence_score: float = Field(..., ge=0.0, le=1.0, description="Overall confidence score")
    field_based_confidence: float = Field(..., ge=0.0, le=1.0, description="Field-based confidence score")
    missing_areas: List[str] = Field(default_factory=list, description="Areas identified as missing")
    missing_fields: List[str] = Field(default_factory=list, description="Specific fields that are missing")
    next_priority_field: Optional[str] = Field(None, description="Next field to focus on")


class FieldCompletionInfo(BaseModel):
    """Detailed field completion information."""
    summary: FieldCompletionSummary = Field(..., description="Summary of field completion")
    states: Dict[str, FieldCompletionStatus] = Field(..., description="Detailed states for each field")


class EnhancedProjectDiscoveryResponse(BaseModel):
    """Enhanced response from project discovery orchestrator."""
    success: bool = Field(..., description="Whether the operation was successful")
    response: Optional[str] = Field(None, description="AI response message")
    suggestions: List[str] = Field(default_factory=list, description="User response suggestions")
    fingerprint_state: EnhancedFingerprintState = Field(..., description="Enhanced fingerprint state")
    field_completion: Optional[FieldCompletionInfo] = Field(None, description="Detailed field completion information")
    conversation_state: Dict[str, Any] = Field(default_factory=dict, description="Current conversation state")
    metadata: Dict[str, Any] = Field(default_factory=dict, description="Additional metadata")
    error: Optional[str] = Field(None, description="Error message if operation failed")


class ProjectDiscoveryRequest(BaseModel):
    """Request model for project discovery endpoint."""
    message: str = Field(..., description="User message")
    project_id: str = Field(..., description="Project identifier")
    user_context: Optional[Dict[str, Any]] = Field(None, description="Additional user context")
    force_fingerprint_generation: bool = Field(False, description="Force complete fingerprint generation")


class PartialFingerprintRequest(BaseModel):
    """Request model for generating partial fingerprint."""
    project_id: str = Field(..., description="Project identifier")
    user_context: Optional[Dict[str, Any]] = Field(None, description="Additional user context")


class PartialFingerprintResponse(BaseModel):
    """Response model for partial fingerprint generation."""
    success: bool = Field(..., description="Whether fingerprint generation was successful")
    confidence: float = Field(..., ge=0.0, le=1.0, description="Overall confidence score")
    field_based_confidence: float = Field(..., ge=0.0, le=1.0, description="Field-based confidence score")
    completed_fields: int = Field(..., description="Number of completed fields")
    total_fields: int = Field(..., description="Total number of fields")
    field_completion: Optional[FieldCompletionInfo] = Field(None, description="Field completion details")
    fingerprint_data: Optional[Dict[str, Any]] = Field(None, description="Generated fingerprint data")
    fingerprint_id: Optional[str] = Field(None, description="ID of the generated fingerprint")
    message: str = Field(..., description="Status message")
    error: Optional[str] = Field(None, description="Error message if generation failed")


class ConversationStatusResponse(BaseModel):
    """Response model for conversation status endpoint."""
    exists: bool = Field(..., description="Whether conversation exists")
    status: str = Field(..., description="Status of the conversation")
    fingerprint_complete: bool = Field(False, description="Whether fingerprint is complete")
    confidence_score: float = Field(0.0, description="Current confidence score")
    field_based_confidence: float = Field(0.0, description="Field-based confidence score")
    field_completion: Optional[FieldCompletionInfo] = Field(None, description="Field completion information")
    missing_areas: List[str] = Field(default_factory=list, description="Missing areas")
    missing_fields: List[str] = Field(default_factory=list, description="Missing fields")
    next_priority_field: Optional[str] = Field(None, description="Next priority field")
    conversation_segments: int = Field(0, description="Number of conversation segments")
    confidence_history: List[Dict[str, Any]] = Field(default_factory=list, description="Confidence progression history")
    last_updated: Optional[str] = Field(None, description="Last update timestamp")
    project_name: str = Field("", description="Project name")
    error: Optional[str] = Field(None, description="Error message if status check failed")
