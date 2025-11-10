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


class UnifiedFeedbackRequest(BaseModel):
    """Request model for unified feedback (any entity type).
    
    Used by unified feedback endpoint to receive star ratings for any entity.
    Follows Pattern 3: Pydantic ↔ Convex for type-safe request validation.
    """
    model_config = ConfigDict(populate_by_name=True, use_enum_values=True)
    
    entity_type: str = Field(..., alias="entityType", description="Entity type: 'chat_message', 'widget_output', 'artifact'")
    entity_id: str = Field(..., alias="entityId", description="Entity ID")
    rating: int = Field(..., ge=1, le=5, description="Star rating (1-5)")
    feedback_text: Optional[str] = Field(None, alias="feedbackText")
    project_id: Optional[str] = Field(None, alias="projectId")
    widget_id: Optional[str] = Field(None, alias="widgetId")
    conversation_id: Optional[str] = Field(None, alias="conversationId", description="Conversation ID for cognitive field updates")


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

