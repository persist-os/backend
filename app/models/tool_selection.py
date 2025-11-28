"""
Tool Selection Models - Structured output for intelligent tool selection.

Pattern: L:X (Structured Output Principle), PT:42 (Intelligent Tool Selection)
"""

from typing import List
from pydantic import BaseModel, Field


class ToolSelectionOutput(BaseModel):
    """
    Structured output from LLM-based tool selection.
    
    Pattern: PT:42 (Intelligent Tool Selection), L:X (Structured Output)
    
    Attributes:
        selected_tools: List of tool names selected for the request
        confidence: Confidence score (0.0 to 1.0) for the selection
        rationale: Explanation of why these tools were selected
    """
    selected_tools: List[str] = Field(
        default_factory=list,
        description="List of tool names selected for the request (e.g., ['GmailTools'])"
    )
    confidence: float = Field(
        ge=0.0,
        le=1.0,
        description="Confidence score for tool selection (0.0 to 1.0)"
    )
    rationale: str = Field(
        default="",
        description="Explanation of why these tools were selected"
    )












