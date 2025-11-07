"""
Feedback request models for chat message feedback.

Follows Pattern 3: Pydantic ↔ Convex for type-safe request validation.
"""

from typing import Optional
from pydantic import BaseModel, Field


class ChatMessageFeedbackRequest(BaseModel):
    """Request model for chat message feedback.
    
    Used by feedback endpoint to receive star ratings and trigger MAB updates.
    """
    decision_id: str = Field(..., description="Model selection decision ID")
    context_decision_id: Optional[str] = Field(None, description="Context enrichment decision ID")
    rating: int = Field(..., ge=1, le=5, description="Star rating (1-5)")
    feedback_text: Optional[str] = Field(None, description="Optional feedback text")
    message_id: str = Field(..., description="Message ID for analytics")
    conversation_id: str = Field(..., description="Conversation ID for analytics")
    message_index: Optional[int] = Field(None, description="Message index (sequence) for decision tracking. If missing, backend will fetch from decision.")

