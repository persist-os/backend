from fastapi import APIRouter, Request, HTTPException, status
from pydantic import BaseModel, Field
from typing import Optional, Dict, Any, List, Tuple
from app.agents.chat_engine import chat_agent
from app.agents.chat_engine.context_grader import context_grader
from app.agents.chat_engine.intent_analyzer import intent_analyzer
from app.agents.onboarding.runner import handle_onboarding_message
from app.convex_toolkit import ConvexToolkit
from app.utility import validate_required_fields
from app.auth.auth_service import auth_service
import time
import uuid
import re
import json
from app.convex_toolkit.api.smart_note_convex import get_note_by_id
from app.convex_toolkit.api.chat_convex import create_conversation, add_message_to_conversation, get_conversation_by_id, test_get_conversation_by_id
from app.models.chat_models import ChatRequest, ChatResponse, IntentAnalysisRequest, IntentAnalysisResponse, GradeContextRequest, GradeContextResponse, RelevantContextItem, GradingSummary

# Import the new modular components
from .chat_request_builder import ChatRequestBuilder
from .chat_orchestrator import ChatOrchestrator

# Apply authentication to all routes in this router
router = APIRouter()
convex_toolkit = ConvexToolkit()

# Initialize the new modular components
request_builder = ChatRequestBuilder()
chat_orchestrator = ChatOrchestrator()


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
    try:
        print(f"[analyze_query_intent] Received intent analysis request from user_id={request.user_id}")
        
        # Get the authenticated user ID from request state
        if hasattr(http_request.state, "user_id") and http_request.state.user_id:
            authenticated_user_id = http_request.state.user_id
        else:
            authenticated_user_id = await auth_service.authenticate_request(http_request)
            
        # Security check: Ensure authenticated user can only access their own data
        if authenticated_user_id != request.user_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You can only analyze your own queries"
            )
        
        # Handle empty query
        if not request.query or not request.query.strip():
            return IntentAnalysisResponse(
                needs_context=False,
                confidence_score=0.9,
                reasoning="Empty query does not need context",
                metadata={
                    "request_id": str(uuid.uuid4()),
                    "processing_time_ms": 0,
                    "method": "empty_query_check"
                }
            )
        
        # Record start time
        start_time = time.time()
        
        print(f"[analyze_query_intent] Analyzing query: '{request.query}'")
        
        # Try quick heuristic check first
        heuristic_result = intent_analyzer.quick_heuristic_check(request.query)
        
        if heuristic_result:
            # Heuristic gave us a confident result
            processing_time_ms = int((time.time() - start_time) * 1000)
            
            print(f"[analyze_query_intent] Heuristic analysis complete: needs_context={heuristic_result['needs_context']}, confidence={heuristic_result['confidence_score']}")
            
            return IntentAnalysisResponse(
                needs_context=heuristic_result["needs_context"],
                confidence_score=heuristic_result["confidence_score"],
                reasoning=heuristic_result["reasoning"],
                metadata={
                    "request_id": str(uuid.uuid4()),
                    "processing_time_ms": processing_time_ms,
                    "method": "heuristic_analysis"
                }
            )
        else:
            # Need LLM analysis
            print(f"[analyze_query_intent] Heuristic inconclusive, using LLM analysis")
            
            intent_result = intent_analyzer.analyze_query_intent(request.query, request.user_id)
            
            processing_time_ms = int((time.time() - start_time) * 1000)
            
            print(f"[analyze_query_intent] LLM analysis complete: needs_context={intent_result['needs_context']}, confidence={intent_result['confidence_score']}")
            
            return IntentAnalysisResponse(
                needs_context=intent_result["needs_context"],
                confidence_score=intent_result["confidence_score"],
                reasoning=intent_result["reasoning"],
                metadata={
                    "request_id": str(uuid.uuid4()),
                    "processing_time_ms": processing_time_ms,
                    "method": "llm_analysis"
                }
            )
        
    except Exception as e:
        print(f"[analyze_query_intent] Error processing intent analysis request: {str(e)}")
        import traceback
        traceback.print_exc()
        
        # Fallback to safe default
        return IntentAnalysisResponse(
            needs_context=True,
            confidence_score=0.5,
            reasoning=f"Intent analysis failed: {str(e)}. Defaulting to context search for safety.",
            metadata={
                "request_id": str(uuid.uuid4()),
                "processing_time_ms": 0,
                "method": "error_fallback",
                "error": str(e)
            }
        )

# === GRADING ENDPOINT ===

@router.post("/chat/grade-context", response_model=GradeContextResponse)
async def grade_context(
    request: GradeContextRequest,
    http_request: Request
):
    """Grade vector search results for relevance to user query"""
    try:
        print(f"[grade_context] Received grading request from user_id={request.user_id}")
        
        # Get the authenticated user ID from request state
        if hasattr(http_request.state, "user_id") and http_request.state.user_id:
            authenticated_user_id = http_request.state.user_id
        else:
            authenticated_user_id = await auth_service.authenticate_request(http_request)
            
        # Security check: Ensure authenticated user can only access their own data
        if authenticated_user_id != request.user_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You can only access your own data"
            )
        
        # Handle empty vector search results
        if not request.vector_search_results:
            return GradeContextResponse(
                relevant_context=[],
                grading_summary=GradingSummary(
                    total_items=0,
                    relevant_items=0,
                    confidence_score=0.0
                ),
                metadata={
                    "request_id": str(uuid.uuid4()),
                    "processing_time_ms": 0
                }
            )
        
        # Record start time
        start_time = time.time()
        
        print(f"[grade_context] Grading {len(request.vector_search_results)} items for query: '{request.query}'")
        
        # Grade the context using the context_grader
        vector_results = [item.dict() for item in request.vector_search_results]
        grading_result = await context_grader.grade_context_relevance(request.query, vector_results)
        
        # Calculate processing time
        processing_time_ms = int((time.time() - start_time) * 1000)
        
        print(f"[grade_context] Grading complete: {grading_result['grading_summary']['relevant_items']}/{grading_result['grading_summary']['total_items']} items relevant")
        
        # Format response
        relevant_items = [
            RelevantContextItem(**item) 
            for item in grading_result["relevant_context"]
        ]
        
        return GradeContextResponse(
            relevant_context=relevant_items,
            grading_summary=GradingSummary(**grading_result["grading_summary"]),
            metadata={
                "request_id": str(uuid.uuid4()),
                "processing_time_ms": processing_time_ms
            }
        )
        
    except Exception as e:
        print(f"[grade_context] Error processing grading request: {str(e)}")
        import traceback
        traceback.print_exc()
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
    try:
        # Get the authenticated user ID
        if hasattr(http_request.state, "user_id") and http_request.state.user_id:
            user_id = http_request.state.user_id
        else:
            user_id = await auth_service.authenticate_request(http_request)
        
        # Test conversation loading
        debug_info = await test_get_conversation_by_id(user_id, conversation_id)
        
        return {
            "status": "success",
            "debug_info": debug_info
        }
        
    except Exception as e:
        return {
            "status": "error",
            "error": str(e)
        }


# === CHAT ENDPOINT ===

@router.post("/chat")
async def chat_with_agent(
    request: ChatRequest,
    http_request: Request
):
    """
    Main chat endpoint - now refactored for clarity and maintainability.
    """
    try:
        print(f"[chat_with_agent] Processing chat request from user_id={request.user_id}")
        
        # Build and validate the request using the new modular approach
        built_request = await request_builder.build_chat_request(request, http_request)
        
        # Check if validation failed
        if isinstance(built_request, dict) and built_request.get("status") == "error":
            return built_request
        
        # Use the validated request
        request = built_request
        
        # Process the chat request using the orchestrator
        result = await chat_orchestrator.process_chat_request(request)
        
        print(f"[chat_with_agent] Chat processing completed successfully")
        return result

    except Exception as e:
        print(f"[chat_with_agent] Error processing request: {e}")
        import traceback
        traceback.print_exc()
        return {
            "response": "Something went wrong. Please try again later.", 
            "status": "error",
            "session_id": getattr(request, 'session_id', None),
            "error": str(e)
        }
