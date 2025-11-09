"""
Feedback request models for chat message feedback.

Follows Pattern 3: Pydantic ↔ Convex for type-safe request validation.
"""

from typing import Optional, Dict, Any
from pydantic import BaseModel, Field, ConfigDict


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


class FeedbackSignals(BaseModel):
    """Feedback signals extracted from user interactions.
    
    Used by unified feedback service to extract and store feedback signals
    from user messages, LLM responses, and user actions.
    
    Follows Pattern 3: Pydantic ↔ Convex for type-safe storage.
    """
    model_config = ConfigDict(populate_by_name=True, use_enum_values=True)
    
    sentiment: str = Field(..., alias="sentiment", description="Sentiment extracted from user input (positive/negative/neutral)")
    explicit_rating: Optional[int] = Field(None, alias="explicitRating", description="Explicit star rating (1-5) if provided")
    implicit_reward: float = Field(..., alias="implicitReward", ge=0.0, le=1.0, description="Implicit reward derived from sentiment and actions (0.0-1.0)")
    learning_signals: Dict[str, Any] = Field(default_factory=dict, alias="learningSignals", description="Additional learning signals for prompt improvement")

