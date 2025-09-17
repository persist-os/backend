"""
Chat API routes with modular handlers.
"""
from fastapi import APIRouter, Request, HTTPException, status
from typing import Dict, Any
import time
import uuid

from .models import (
    IntentAnalysisRequest, IntentAnalysisResponse,
    GradeContextRequest, GradeContextResponse, 
    RelevantContextItem, GradingSummary,
    ChatRequest
)
from ..context_grader import context_grader
from ..intent_analyzer import intent_analyzer
from .. import chat_agent
from ..services.mention_resolver import parse_and_resolve_mentions, merge_content_context
from ..services.context_processor import (
    detect_context_type, process_mentions_context, process_ai_insights_context
)
from ..services.response_builder import build_chat_response, build_persona_response, build_error_response
from ...onboarding.runner import handle_onboarding_message
from app.convex_toolkit.api.chat_convex import test_get_conversation_by_id
from app.utility import validate_required_fields
from app.auth.auth_service import auth_service

# Apply authentication to all routes in this router
router = APIRouter()

@router.post("/chat/analyze-intent", response_model=IntentAnalysisResponse)
async def analyze_query_intent(request: IntentAnalysisRequest, http_request: Request):
    """Analyze whether a user query needs context from their content history."""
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

@router.post("/chat/grade-context", response_model=GradeContextResponse)
async def grade_context(request: GradeContextRequest, http_request: Request):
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
async def test_conversation_loading(conversation_id: str, http_request: Request):
    """Test endpoint to debug conversation loading issues."""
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

@router.post("/chat")
async def chat_with_agent(request: ChatRequest, http_request: Request):
    """Main chat endpoint with modular processing."""
    try:
        print(f"[chat_with_agent] Received request from user_id={request.user_id}, session_id={request.session_id}")
        
        # Reduce verbose notepad logging
        if request.notepad_context:
            print(f"[chat_with_agent] 📝 Notepad context: {request.notepad_context.get('title', 'Untitled')} ({len(request.notepad_context.get('content', ''))} chars)")
        else:
            print(f"[chat_with_agent] No notepad context provided")

        if not validate_required_fields(request.dict(), ['user_id', 'query']):
            return build_error_response("Invalid request parameters")
            
        # Get the authenticated user ID from request state
        if hasattr(http_request.state, "user_id") and http_request.state.user_id:
            authenticated_user_id = http_request.state.user_id
            print(f"[chat_with_agent] Using already authenticated user_id: {authenticated_user_id}")
        else:
            print(f"[chat_with_agent] No authenticated user in request state, performing authentication")
            authenticated_user_id = await auth_service.authenticate_request(http_request)
            
        # Security check: Ensure authenticated user can only access their own data
        if authenticated_user_id != request.user_id:
            print(f"[chat_with_agent] Authentication mismatch: {authenticated_user_id} tried to access {request.user_id}'s data")
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You can only access your own chat data"
            )

        # Validate session_id rules
        try:
            request.validate()
        except ValueError as e:
            return build_error_response(str(e))

        # Parse and resolve @ mentions from the user message
        resolved_mentions = []
        cleaned_query = request.query
        try:
            resolved_mentions, cleaned_query = await parse_and_resolve_mentions(request.query, request.user_id)
            if resolved_mentions:
                print(f"[chat_with_agent] Resolved {len(resolved_mentions)} @ mentions")
                # Merge @ mentions with existing content context
                request.content_context = merge_content_context(request.content_context, resolved_mentions)
                print(f"[chat_with_agent] Updated content_context with @ mentions")
        except Exception as e:
            print(f"[chat_with_agent] Error parsing @ mentions: {str(e)}")
            # Continue without @ mention resolution if there's an error

        # Extract user context once for reuse throughout the request
        user_context, context_was_graded, grading_metadata = context_grader.extract_user_context(
            request.vector_search_metadata or {}
        )

        # Check if this is a persona flow session or a new persona trigger
        query_lower = request.query.strip().lower()
        is_persona_trigger = query_lower == "hey content persona" or query_lower == "hey content write my persona"
        is_persona_update_trigger = query_lower == "hey content update persona" or "update my persona" in query_lower
        is_persona_session = request.session_id and (request.session_id.startswith("persona_") or request.session_id.startswith("onboarding_"))
        
        print(f"[chat_with_agent] Query: '{request.query}', is_persona_trigger: {is_persona_trigger}, is_persona_update_trigger: {is_persona_update_trigger}")
        
        if is_persona_trigger or is_persona_update_trigger or is_persona_session:
            return await _handle_persona_flow(request, is_persona_trigger, is_persona_update_trigger)
        else:
            return await _handle_regular_chat(request, cleaned_query, user_context, context_was_graded, grading_metadata)

    except Exception as e:
        print(f"[chat_with_agent] Error processing request: {e}")
        return build_error_response("Something went wrong. Please try again later.")

async def _handle_persona_flow(request: ChatRequest, is_persona_trigger: bool, is_persona_update_trigger: bool) -> Dict[str, Any]:
    """Handle persona creation/update flow."""
    if is_persona_trigger:
        print(f"[chat_with_agent] Detected persona creation trigger, routing to persona agent")
    elif is_persona_update_trigger:
        print(f"[chat_with_agent] Detected persona update trigger, routing to persona agent with context")
    else:
        print(f"[chat_with_agent] Continuing persona flow session: {request.session_id}")
    
    # Store the original session ID before processing
    original_session_id = request.session_id
    
    try:
        # Log the current state before processing
        print(f"[chat_with_agent] Processing message for user {request.user_id}, session: {original_session_id}")
        
        # Use onboarding agent for persona setup
        print(f"[chat_with_agent] Calling handle_onboarding_message with is_update={is_persona_update_trigger}")
        result = await handle_onboarding_message(
            user_id=request.user_id,
            message=request.query,
            session_id=original_session_id,
            is_update=is_persona_update_trigger
        )
        
        # Ensure we have a valid session ID
        session_id = original_session_id or result.get('session_id')
        if not session_id:
            session_id = f"onboarding_{request.user_id}_{int(time.time())}"
        
        # Debug logging
        print(f"[chat_with_agent] Persona flow complete: session={session_id}, update={is_persona_update_trigger}")
        
        return build_persona_response(result, session_id, is_persona_update_trigger)
        
    except Exception as e:
        import traceback
        traceback.print_exc()
        print(f"[chat_with_agent] Error in persona flow: {str(e)}")
        
        session_id = original_session_id or f"error_{int(time.time())}"
        return {
            "response": "Sorry, I encountered an error. Please try again.",
            "status": "error",
            "session_id": session_id,
            "metadata": {
                "is_persona_flow": True, 
                "error": str(e)
            }
        }

async def _handle_regular_chat(
    request: ChatRequest, 
    cleaned_query: str, 
    user_context: Dict[str, Any], 
    context_was_graded: bool, 
    grading_metadata: Dict[str, Any]
) -> Dict[str, Any]:
    """Handle regular chat interactions with different context types."""
    
    context_type = detect_context_type(request.content_context)
    
    if context_type == 'mentions':
        mentions = request.content_context.get('mentions', [])
        result = await process_mentions_context(
            mentions, cleaned_query, request.user_id, 
            request.is_first_message, request.session_id, 
            user_context, request.use_vector_search, request.notepad_context
        )
    elif context_type == 'ai_insights':
        result = await process_ai_insights_context(
            request.content_context, request.query, request.user_id,
            request.is_first_message, request.session_id,
            user_context, request.use_vector_search, request.notepad_context
        )
    else:
        # Process the message using the chat agent
        result = await chat_agent.process_message(
            input_text=request.query,
            user_id=request.user_id,
            is_first_message=request.is_first_message,
            session_id=request.session_id,
            user_info=user_context,
            use_vector_search=request.use_vector_search if request.use_vector_search is not None else True,
            notepad_context=request.notepad_context
        )
    
    # Build final response with metadata
    result = await build_chat_response(
        result, request.user_id, request.query, 
        grading_metadata, context_was_graded
    )
    
    # Log session ID changes only
    if result.get("session_id") != request.session_id:
        print(f"[chat_with_agent] Session ID changed: {request.session_id} → {result.get('session_id')}")
        
    return result
