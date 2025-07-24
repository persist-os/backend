from pydantic import BaseModel, Field
from typing import Optional, Dict, Any

class EmailDraftRequest(BaseModel):
    """Request model for creating email drafts with smart notes."""
    to: str = Field(..., description="Recipient email address")
    subject: str = Field(..., description="Email subject line")
    body: str = Field(..., description="HTML email body content from rich text editor")
    thread_id: Optional[str] = Field(None, description="Gmail thread ID for replies")
    partnership_context: Optional[Dict[str, Any]] = Field(None, description="Optional partnership data")

class EmailDraftResponse(BaseModel):
    """Response model for email draft creation."""
    success: bool = Field(..., description="Whether the draft creation was successful")
    data: Optional[Dict[str, Any]] = Field(None, description="Contains smart_note_id, gmail_draft_id, draft_url")
    error: Optional[str] = Field(None, description="Error message if draft creation failed") 