"""
Pydantic models for Persona generation and management.
"""
from typing import List, Literal
"""
⚠️ DEPRECATED: PERSONA MODELS - SCHEDULED FOR REMOVAL

This entire persona model system has been deprecated and replaced by the crystal system.
These models are kept for backwards compatibility only and will be removed in a future version.

TODO: Remove this entire file after confirming no active usage
TODO: Migrate any remaining persona data to crystal models
TODO: Update all imports to use crystal models instead

@deprecated Use crystal system models instead
"""

from pydantic import BaseModel, Field


class PersonaModel(BaseModel):
    """Flat model for persona data."""
    # Current Persona
    current_name: str = Field(..., description="Current persona title (e.g., 'The Curious Beginner')")
    current_description: str = Field(..., description="4-7 sentence description of current creative identity")
    experience_level: Literal["Beginner", "Intermediate", "Experienced", "Professional"] = Field(...)
    
    # Content Style
    content_formats: List[str] = Field(default_factory=list, description="List of content formats used")
    content_tone: str = Field(..., description="Primary tone of content")
    content_voice: str = Field(..., description="Primary voice of content")
    content_pillars: List[str] = Field(default_factory=list, description="Main topics/themes")
    unique_value: str = Field(..., description="What makes this creator unique")
    
    # Future Persona
    future_name: str = Field(..., description="Future-facing persona title")
    future_description: str = Field(..., description="4-7 sentence aspirational description")
    goals: List[str] = Field(default_factory=list, description="List of key goals")
    desired_impact: str = Field(..., description="Intended impact or value creation")
    
    # Persona Fingerprint
    primary_topics: List[str] = Field(default_factory=list, description="Main content topics")
    secondary_topics: List[str] = Field(default_factory=list, description="Secondary content topics")
    tone_descriptors: List[str] = Field(default_factory=list, description="List of tone descriptors")
    style_descriptors: List[str] = Field(default_factory=list, description="List of style descriptors")
    audience_type: str = Field(..., description="Target audience description")
    engagement_style: List[str] = Field(default_factory=list, description="Engagement approaches")
