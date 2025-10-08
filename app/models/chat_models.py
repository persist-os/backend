from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any, TypeVar, Generic
from dataclasses import dataclass

T = TypeVar('T')

class ChatResponse(BaseModel):
    """
    Output data from processing a chat message.
    
    This ensures we always return the same structure.
    """
    response: str = Field(..., description="AI's response")
    status: str = Field(..., description="Status of the response")
    session_id: str = Field(..., description="Session identifier (conversation ID for continuing chats)")
    user_message: str = Field(..., description="Cleaned user message for UI display")
    suggestions: Optional[List[str]] = Field(None, description="Follow-up suggestions")


@dataclass
class ConvexResponse(Generic[T]):
    """
    Standard response wrapper for Convex operations following the pattern from core.py
    """
    success: bool
    data: Optional[T] = None
    error: Optional[str] = None
    message: Optional[str] = None
    
# === INTENT ANALYSIS MODELS ===

class IntentAnalysisRequest(BaseModel):
    user_id: str
    query: str
    action: str = "analyze_intent"

class IntentAnalysisResponse(BaseModel):
    needs_context: bool
    confidence_score: float
    reasoning: str
    metadata: dict

# === GRADING MODELS ===

class VectorSearchItem(BaseModel):
    title: str
    contentType: str
    content: str
    score: float
    _id: str

class GradeContextRequest(BaseModel):
    user_id: str
    query: str
    vector_search_results: List[VectorSearchItem]
    action: str = "grade_context"

class RelevantContextItem(BaseModel):
    title: str
    contentType: str
    score: float
    summary: Optional[str] = None
    relevance_score: float
    relevance_reason: str

class GradingSummary(BaseModel):
    total_items: int
    relevant_items: int
    confidence_score: float

class GradeContextResponse(BaseModel):
    relevant_context: List[RelevantContextItem]
    grading_summary: GradingSummary
    metadata: dict

# === CHAT MODELS ===

class ChatRequest(BaseModel):
    user_id: str
    query: str
    is_first_message: bool = False
    session_id: Optional[str] = None
    content_context: Optional[Dict[str, Any]] = None
    notepad_context: Optional[Dict[str, Any]] = None
    has_context_injection: Optional[bool] = False
    vector_search_metadata: Optional[Dict[str, Any]] = None
    file_attachments: Optional[List[Dict[str, Any]]] = None
    
    # Project/widget context for conversation linkage
    project_id: Optional[str] = None
    widget_id: Optional[str] = None
    widget_output_id: Optional[str] = None
    conversation_type: Optional[str] = "general"  # general, widget_prompt, discovery
    
    # Additional processing attributes
    user_context: Optional[Dict[str, Any]] = None
    context_was_graded: Optional[bool] = None
    grading_metadata: Optional[Dict[str, Any]] = None
    is_ai_insights_context: Optional[bool] = None
    is_mentions_context: Optional[bool] = None

    def validate(self):
        if self.is_first_message and self.session_id is not None:
            raise ValueError("session_id must be None for first messages")
        if not self.is_first_message and self.session_id is None:
            # Widget prompts are technically first messages even if flagged as non-first
            # Allow this case - the system will create a new conversation atomically
            if self.conversation_type == "widget_prompt":
                # Auto-correct: widget prompts without session_id are first messages
                self.is_first_message = True
            else:
                raise ValueError("session_id is required for non-first messages")
        return True
    