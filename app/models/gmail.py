"""
Gmail Models

Pydantic models for Gmail API operations.
"""

from pydantic import BaseModel, Field
from typing import List, Optional


class EmailMessage(BaseModel):
    """Email message model for sending via Gmail API."""
    to: str = Field(..., description="Recipient email address")
    subject: str = Field(..., description="Email subject")
    body: str = Field(..., description="Email body content")
    is_html: bool = Field(default=False, description="Whether body is HTML")


class EmailResponse(BaseModel):
    """Response model for sent emails."""
    id: str = Field(..., description="Gmail message ID")
    thread_id: str = Field(..., description="Gmail thread ID")
    label_ids: List[str] = Field(default_factory=list, description="Gmail label IDs")


class EmailDraftRequest(BaseModel):
    """Request model for creating email drafts."""
    to: str = Field(..., description="Recipient email address")
    subject: str = Field(..., description="Email subject")
    body: str = Field(..., description="Email body content")
    is_html: bool = Field(default=True, description="Whether body is HTML")
    partnership_context: Optional[dict] = Field(None, description="Partnership context for smart note")


class EmailDraftResponse(BaseModel):
    """Response model for created email drafts."""
    draft_id: str = Field(..., description="Gmail draft ID")
    note_id: Optional[str] = Field(None, description="Smart note ID if created")

