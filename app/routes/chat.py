from fastapi import APIRouter, Request, HTTPException, status
from app.models.chat_models import ChatRequest, IntentAnalysisRequest, IntentAnalysisResponse, GradeContextRequest, GradeContextResponse
from app.agents.chat_engine.services.chat_api_service import chat_api_service

# Apply authentication to all routes in this router
router = APIRouter()


# === INTENT ANALYSIS ENDPOINT ===

@router.post("/chat/analyze-intent", response_model=IntentAnalysisResponse)
async def analyze_query_intent(
    request: IntentAnalysisRequest,
    http_request: Request
):
    """
    Analyze whether a user query needs context from their content history.
    This is Stage 0 of the chat pipeline.
    """
    return await chat_api_service.handle_intent_analysis(request, http_request)

# === GRADING ENDPOINT ===

@router.post("/chat/grade-context", response_model=GradeContextResponse)
async def grade_context(
    request: GradeContextRequest,
    http_request: Request
):
    """Grade vector search results for relevance to user query"""
    try:
        return await chat_api_service.handle_context_grading(request, http_request)
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error grading context: {str(e)}"
        )

@router.get("/chat/test-conversation/{conversation_id}")
async def test_conversation_loading(
    conversation_id: str,
    http_request: Request
):
    """
    Test endpoint to debug conversation loading issues.
    """
    return await chat_api_service.handle_test_conversation_loading(conversation_id, http_request)


# === CHAT ENDPOINT ===

@router.post("/chat")
async def chat_with_agent(
    request: ChatRequest,
    http_request: Request
):
    """
    Main chat endpoint - now refactored for clarity and maintainability.
    """
    return await chat_api_service.handle_chat_request(request, http_request)
