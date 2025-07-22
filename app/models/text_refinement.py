"""
Text refinement models for processing and tracking text improvements.

This module defines the data structures used for text refinement operations,
including request context, response tracking, and diff visualization support.
"""

from typing import Optional
from pydantic import BaseModel, Field, validator
from enum import Enum


class RefinementIntensity(str, Enum):
    """Enum for refinement intensity levels."""
    LIGHT = "light"
    MEDIUM = "medium"
    HEAVY = "heavy"


class SelectionPosition(BaseModel):
    """Exact position information for text selection within a note."""
    start_paragraph: int = Field(default=0, description="Zero-based index of paragraph where selection starts")
    end_paragraph: int = Field(default=0, description="Zero-based index of paragraph where selection ends")
    paragraph_total: int = Field(default=1, description="Total number of paragraphs in the entire note")
    is_full_paragraph: bool = Field(default=False, description="Whether entire paragraph(s) are selected")


class SurroundingContext(BaseModel):
    """Structured context around the selected text for context-aware refinement."""
    before_text: str = Field(default="", description="Text content from paragraph(s) before the selection")
    after_text: str = Field(default="", description="Text content from paragraph(s) after the selection")
    selection_position: SelectionPosition = Field(default_factory=SelectionPosition, description="Exact position metadata for the selection")
    note_title: Optional[str] = Field(None, description="Title of the note for additional context")


class RefinementRequest(BaseModel):
    """Request model for text refinement operations."""
    refinement_type: str = Field(..., description="Specific refinement command identifier (e.g., 'clarity', 'concise', 'formal')")
    selected_text: str = Field(..., description="The text content to be refined")
    note_type: str = Field(..., description="Type of note for context-aware refinement (e.g., 'meeting_notes', 'blog_post', 'research')")
    surrounding_context: SurroundingContext = Field(..., description="Structured context around the selection")
    refinement_intensity: Optional[RefinementIntensity] = Field(
        RefinementIntensity.MEDIUM, 
        description="Scope of edits: light (minimal), medium (balanced), heavy (extensive)"
    )


class ChangeCount(BaseModel):
    """Statistics for diff visualization and change tracking."""
    words_added: int = Field(default=0, description="Number of words added during refinement")
    words_removed: int = Field(default=0, description="Number of words removed during refinement")
    words_modified: int = Field(default=0, description="Number of words that were changed/replaced")
    total_changes: int = Field(default=0, description="Total number of changes made")


class RefinementResponse(BaseModel):
    """Response model for completed text refinement operations."""
    refined_text: str = Field(..., description="The surgically edited text output")
    confidence_score: float = Field(default=0.8, description="AI confidence level in the refinement (0.0-1.0)")
    changes_summary: str = Field(default="Text has been refined", description="Brief human-readable description of what was changed")
    change_count: ChangeCount = Field(default_factory=ChangeCount, description="Detailed statistics for diff visualization")
    preservation_notes: Optional[str] = Field(None, description="Notes about content intentionally preserved during refinement")


class RefinementError(Exception):
    """Exception class for failed refinement operations."""
    def __init__(self, error_type: str, error_message: str, recoverable: bool = True, suggested_action: Optional[str] = None):
        self.error_type = error_type
        self.error_message = error_message
        self.recoverable = recoverable
        self.suggested_action = suggested_action
        super().__init__(error_message)


class RefinementErrorModel(BaseModel):
    """Pydantic model for serializing refinement errors in API responses."""
    error_type: str = Field(..., description="Type of error encountered")
    error_message: str = Field(..., description="Human-readable error description")
    recoverable: bool = Field(..., description="Whether the operation can be retried")
    suggested_action: Optional[str] = Field(None, description="Suggested action for user to resolve the error") 