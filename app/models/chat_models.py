from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any, TypeVar, Generic
from dataclasses import dataclass

T = TypeVar('T')

class ResponseOptionData(BaseModel):
    """Response option data for UI rendering."""
    text: str = Field(..., description="Button text")
    type: str = Field(default="action", description="Button type: 'action', 'detail', 'suggestion', or 'explore'")
    action: Optional[str] = Field(default=None, description="Action identifier for button click handler")


class ChatResponse(BaseModel):
    """
    Structured output from chat agent - matches OrchestratorDecision pattern.
    
    Replaces plain text responses with structured data for reliable question detection
    and A2A note generation.
    """
    # Main response content
    content: str = Field(..., description="AI's main response content")
    
    # Question detection fields
    hasQuestions: bool = Field(
        default=False,
        description="Whether the response contains questions that need user answers"
    )
    questions: List[str] = Field(
        default_factory=list,
        description="List of questions asked to the user (if hasQuestions=true)"
    )
    awaitingUserResponse: bool = Field(
        default=False,
        description="Whether orchestrator should wait for user response before proceeding"
    )
    
    # UI rendering data
    responseOptions: Optional[ResponseOptionData] = Field(
        default=None,
        description="Response options for UI rendering (buttons, actions)"
    )
    
    # A2A Note Fields - Rich announcement for agent network (matches A2ANote structure)
    announcement: str = Field(
        default="",
        description="Detailed conversational announcement for other agents. Describes what chat promised and context."
    )
    promised_actions: List[str] = Field(
        default_factory=list,
        description="What chat agent committed to do (e.g., ['generate report', 'create timeline'])"
    )
    conversation_stage: Optional[str] = Field(
        default=None,
        description="Current conversation stage: 'brainstorming', 'initialization', 'expansion', 'refinement', 'maintenance', or 'active'"
    )
    user_intent: Optional[str] = Field(
        default=None,
        description="What the user is trying to accomplish (e.g., 'Explore ideas', 'Build trading system')"
    )
    chat_promised: List[str] = Field(
        default_factory=list,
        description="What chat promised to deliver (e.g., ['sketch', 'example', 'prompt', 'timeline', 'report', 'tracker'])"
    )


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
        # Frontend-first approach: session_id always required
        # Conversation must be created by frontend before sending messages
        if self.session_id is None:
            raise ValueError("session_id is required - conversation must be created by frontend")
        
        # is_first_message can be True or False regardless of session_id
        # True = first exchange in conversation (skip history, trigger title after 3 exchanges)
        # False = subsequent exchanges (load history, no title generation)
        return True
    