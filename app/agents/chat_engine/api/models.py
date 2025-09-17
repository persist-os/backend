"""
Pydantic models for chat API endpoints.
"""
from pydantic import BaseModel, Field
from typing import Optional, Dict, Any, List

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
    use_vector_search: Optional[bool] = True

    def validate(self):
        if self.is_first_message and self.session_id is not None:
            raise ValueError("session_id must be None for first messages")
        if not self.is_first_message and self.session_id is None:
            raise ValueError("session_id is required for non-first messages")
        return True
