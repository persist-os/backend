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

# Apply authentication to all routes in this router
router = APIRouter()
convex_toolkit = ConvexToolkit()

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
    file_attachments: Optional[List[Dict[str, Any]]] = None

    def validate(self):
        if self.is_first_message and self.session_id is not None:
            raise ValueError("session_id must be None for first messages")
        if not self.is_first_message and self.session_id is None:
            raise ValueError("session_id is required for non-first messages")
        return True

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
    try:
        print(f"[chat_with_agent] Received request from user_id={request.user_id}, session_id={request.session_id}")
        
        # ✅ Add notepad context logging
        if request.notepad_context:
            print(f"[chat_with_agent] 📝 NOTEPAD CONTEXT RECEIVED:")
            print(f"  - Has content: {bool(request.notepad_context.get('content'))}")
            print(f"  - Content length: {len(request.notepad_context.get('content', ''))}")
            print(f"  - Title: {request.notepad_context.get('title', 'No title')}")
            print(f"  - Content preview: {request.notepad_context.get('content', '')[:100]}...")
        else:
            print(f"[chat_with_agent] 📝 No notepad context provided")

        if not validate_required_fields(request.dict(), ['user_id', 'query']):
            return {"response": "Invalid request parameters", "status": "error"}
            
        # Get the authenticated user ID from request state (set by middleware)
        # This avoids redundant authentication as rate_limiter middleware already authenticated
        if hasattr(http_request.state, "user_id") and http_request.state.user_id:
            authenticated_user_id = http_request.state.user_id
            print(f"[chat_with_agent] Using already authenticated user_id: {authenticated_user_id}")
        else:
            # Fallback authentication if middleware didn't run for some reason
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
            return {"response": str(e), "status": "error"}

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
                
                # Ensure result is a dictionary
                if hasattr(result, 'dict'):
                    result = result.dict()
                
                # Log the result from handle_onboarding_message
                print(f"[chat_with_agent] Result from handle_onboarding_message: {result}")
                
                # Ensure we have a valid session ID
                session_id = original_session_id or result.get('session_id')
                if not session_id:
                    session_id = f"onboarding_{request.user_id}_{int(time.time())}"
                
                # Get metadata and clean it
                metadata = result.get("metadata", {})
                if not isinstance(metadata, dict):
                    metadata = {}
                
                # Ensure suggestions are only at root level
                suggestions = result.get('suggestions', [])
                if not isinstance(suggestions, list):
                    suggestions = []
                
                # Build clean response - let frontend fetch persona from Convex
                response = {
                    "response": result.get("agent_response", ""),
                    "chat_response": result.get("agent_response", ""),  # Frontend expects this field
                    "status": result.get("status", "success"),
                    "session_id": session_id,
                    "suggestions": suggestions,
                    "metadata": {
                        "is_persona_flow": True,
                        "is_persona_update": is_persona_update_trigger,  # Flag to indicate this is an update flow
                        # Only send completion flag - frontend will fetch persona from Convex
                        "is_persona_complete": metadata.get("is_persona_complete", False),
                        "persona_created": metadata.get("is_persona_complete", False)  # Additional flag for clarity
                    }
                }
                
                # Debug logging
                print(f"[chat_with_agent] Returning persona flow response with session_id: {session_id}")
                print(f"[chat_with_agent] Is update flow: {is_persona_update_trigger}")
                print(f"[chat_with_agent] Response structure: {json.dumps(response, indent=2)}")
                print(f"[chat_with_agent] Suggestions in response: {suggestions}")
                print(f"[chat_with_agent] Metadata in response: {metadata}")
                
                result = response
                
            except Exception as e:
                import traceback
                traceback.print_exc()
                print(f"[chat_with_agent] Error in persona flow: {str(e)}")
                
                session_id = original_session_id or f"error_{int(time.time())}"
                result = {
                    "response": "Sorry, I encountered an error. Please try again.",
                    "status": "error",
                    "session_id": session_id,
                    "metadata": {
                        "is_persona_flow": True, 
                        "error": str(e)
                    }
                }
        else:
            # Add ai-insights context detection
            is_ai_insights_context = (
                request.content_context and 
                request.content_context.get('platform') == 'ai-insights' and 
                request.content_context.get('fullInsight')
            )
            
            # Check if this is a @ mentions context
            is_mentions_context = (
                request.content_context and 
                request.content_context.get('mentions') and 
                len(request.content_context.get('mentions', [])) > 0
            )

            if is_mentions_context:
                print(f"[chat_with_agent] Detected @ mentions context, processing multiple content references")
                
                mentions = request.content_context.get('mentions', [])
                print(f"[chat_with_agent] Processing {len(mentions)} @ mentions:")
                for i, mention in enumerate(mentions):
                    print(f"  {i+1}. {mention.get('platform')} - {mention.get('title', 'Untitled')}")
                
                try:
                    # Create context message with all mentioned content
                    context_parts = []
                    
                    for mention in mentions:
                        platform = mention.get('platform', 'unknown')
                        title = mention.get('title', 'Untitled')
                        content_id = mention.get('contentId', '')
                        
                        context_part = f"\n**{platform.title()} Content: {title}**\n"
                        
                        if platform == 'smart-notes':
                            content = mention.get('content', '')
                            note_type = mention.get('type', 'general')
                            tags = mention.get('tags', [])
                            context_part += f"Type: {note_type}\n"
                            context_part += f"Tags: {', '.join(tags)}\n" if tags else ""
                            context_part += f"Content: {content}\n"
                            
                        
                        context_parts.append(context_part)
                    
                    # Create the context message
                    context_message = f"""I'm discussing multiple content items that the user has referenced:

{''.join(context_parts)}

**User's Question:** {cleaned_query}

Please help them understand and work with this content, considering the relationships between these items and providing insights based on all the referenced content.
"""
                    
                    print(f"[chat_with_agent] 🔍 [MENTIONS CONTEXT] Context message length: {len(context_message)}")
                    print(f"[chat_with_agent] 🔍 [MENTIONS CONTEXT] Context message preview: {context_message[:500]}...")
                    
                    # Use the general chat agent with mentions context
                    result = await chat_agent.process_message(
                        input_text=context_message,
                        user_id=request.user_id,
                        is_first_message=request.is_first_message,
                        session_id=request.session_id,
                        user_info=user_context,
                        use_vector_search=request.use_vector_search,
                        notepad_context=request.notepad_context,
                        file_attachments=request.file_attachments
                    )
                    
                    # Debug logging for file attachments
                    logger.info(f"[CHAT ROUTE] File attachments received: {request.file_attachments}")
                    logger.info(f"[CHAT ROUTE] File attachments count: {len(request.file_attachments) if request.file_attachments else 0}")
                    
                    # Add mentions-specific metadata
                    if 'metadata' not in result:
                        result['metadata'] = {}
                    result['metadata']['platform_context'] = 'mentions'
                    result['metadata']['mentions_count'] = len(mentions)
                    result['metadata']['mention_platforms'] = [m.get('platform') for m in mentions]
                    
                except Exception as e:
                    print(f"[chat_with_agent] Error processing @ mentions context: {str(e)}")
                    import traceback
                    traceback.print_exc()
                    result = {
                        "response": "I encountered an error processing the referenced content. Please try again.",
                        "status": "error",
                        "session_id": request.session_id,
                        "metadata": {"error": str(e)}
                    }
            elif is_ai_insights_context:
                print(f"[chat_with_agent] Detected AI Insights context, routing to AI Insights discussion agent")
                print(f"[chat_with_agent] 🔍 [AI INSIGHTS DEBUG] Full content_context structure:")
                print(f"  - Keys: {list(request.content_context.keys())}")
                print(f"  - Platform: {request.content_context.get('platform')}")
                print(f"  - Content ID: {request.content_context.get('content_id')}")
                print(f"  - Title: {request.content_context.get('title')}")
                print(f"  - Has fullInsight: {bool(request.content_context.get('fullInsight'))}")
                print(f"  - Has actionStep: {bool(request.content_context.get('actionStep'))}")
                print(f"  - Original Platform: {request.content_context.get('originalPlatform')}")
                print(f"  - Additional Context: {request.content_context.get('additionalContext')}")
                
                full_insight = request.content_context['fullInsight']
                action_step = request.content_context.get('actionStep')
                
                print(f"[chat_with_agent] 🔍 [AI INSIGHTS DEBUG] Full insight structure:")
                print(f"  - Keys: {list(full_insight.keys()) if full_insight else 'none'}")
                print(f"  - Title: {full_insight.get('title', 'N/A')}")
                print(f"  - Impact: {full_insight.get('impact', 'N/A')}")
                print(f"  - Why Now count: {len(full_insight.get('whyNow', []))}")
                print(f"  - Action Steps count: {len(full_insight.get('actionSteps', []))}")
                print(f"  - Expected Outcome: {full_insight.get('expectedOutcome', 'N/A')}")
                print(f"  - Source Details count: {len(full_insight.get('sourceDetails', []))}")
                print(f"  - Related Items count: {len(full_insight.get('relatedItems', []))}")
                print(f"  - Thread Details count: {len(full_insight.get('threadDetails', []))}")
                
                print(f"[chat_with_agent] 🔍 [AI INSIGHTS DEBUG] Action step:")
                print(f"  - Action step: {action_step}")
                
                # Build the context message
                context_message = f"""AI Insights Context:
Title: {full_insight.get('title', '')}
Impact: {full_insight.get('impact', '')}
Why Now: {', '.join(full_insight.get('whyNow', []))}
Action Steps: {', '.join(full_insight.get('actionSteps', []))}
Expected Outcome: {full_insight.get('expectedOutcome', '')}
Source Details: {', '.join(full_insight.get('sourceDetails', []))}
"""
                if action_step:
                    context_message += f"\nThe user is asking specifically about this action item: {action_step}\n"
                context_message += f"\nUser's Question: {request.query}\n"
                
                print(f"[chat_with_agent] 🔍 [AI INSIGHTS DEBUG] Final context message:")
                print(f"  - Length: {len(context_message)}")
                print(f"  - Preview: {context_message[:500]}...")
                print(f"  - Full context: {context_message}")
                
                result = await chat_agent.process_message(
                    input_text=context_message,
                    user_id=request.user_id,
                    is_first_message=request.is_first_message,
                    session_id=request.session_id,
                    user_info=user_context,
                    use_vector_search=request.use_vector_search if request.use_vector_search is not None else True,
                    notepad_context=request.notepad_context,
                    file_attachments=request.file_attachments
                )
                
                # Debug logging for file attachments
                logger.info(f"[CHAT ROUTE] File attachments received: {request.file_attachments}")
                logger.info(f"[CHAT ROUTE] File attachments count: {len(request.file_attachments) if request.file_attachments else 0}")
                
                print(f"[chat_with_agent] 🔍 [AI INSIGHTS DEBUG] Agent response:")
                print(f"  - Response length: {len(result.get('response', ''))}")
                print(f"  - Response preview: {result.get('response', '')[:200]}...")
                print(f"  - Full response: {result.get('response', '')}")
                
                if 'metadata' not in result:
                    result['metadata'] = {}
                result['metadata']['platform_context'] = 'ai-insights'
                result['metadata']['insight_title'] = full_insight.get('title', '')
                if action_step:
                    result['metadata']['action_step'] = action_step
            else:
                # Process the message using the chat agent
                result = await chat_agent.process_message(
                    input_text=request.query,
                    user_id=request.user_id,
                    is_first_message=request.is_first_message,
                    session_id=request.session_id,
                    user_info=user_context,
                    use_vector_search=request.use_vector_search if request.use_vector_search is not None else True,
                    notepad_context=request.notepad_context,
                    file_attachments=request.file_attachments
                )
            
            # Ensure metadata exists and is a dictionary
            if 'metadata' not in result or not isinstance(result['metadata'], dict):
                result['metadata'] = {}
                
            # Move suggestions to root level if they exist in metadata
            if 'suggestions' in result.get('metadata', {}):
                result['suggestions'] = result['metadata']['suggestions']
                
            # Ensure we don't have a leftover onboarding flag
            if result["metadata"].get("is_onboarding"):
                result["metadata"]["is_onboarding"] = False
        
        # Add grading metadata to final response
        if context_was_graded and grading_metadata:
            result['metadata']['context_graded'] = True
            result['metadata']['grading_summary'] = grading_metadata
            print(f"[chat_with_agent] Added grading metadata: {grading_metadata.get('relevant_items', 0)}/{grading_metadata.get('total_items', 0)} items relevant")
        else:
            result['metadata']['context_graded'] = False
        
        # Log the session ID we're returning (especially important for first messages)
        if result.get("session_id") != request.session_id:
            print(f"[chat_with_agent] Session ID changed from {request.session_id} to {result.get('session_id')}")
        else:
            print(f"[chat_with_agent] Returning session_id: {result.get('session_id')}")
            
        return result

    except Exception as e:
        print(f"[chat_with_agent] Error processing request: {e}")
        return {"response": "Something went wrong. Please try again later.", "error": str(e)}

# === HELPER FUNCTIONS ===

async def parse_and_resolve_mentions(message: str, user_id: str) -> Tuple[List[Dict[str, Any]], str]:
    """
    Parse @ mentions from message and resolve content using existing backend functions.
    
    Args:
        message: The user message containing @ mentions like @[note:123]@
        user_id: User ID for authorization
    
    Returns:
        Tuple of (resolved_content_list, cleaned_message)
    """
    # Find all @ mention patterns
    mention_pattern = r'@\[([^\]]+)\]@'
    mentions = re.findall(mention_pattern, message)
    
    if not mentions:
        return [], message
    
    print(f"[parse_and_resolve_mentions] Found {len(mentions)} @ mentions: {mentions}")
    
    resolved_content = []
    
    for mention in mentions:
        try:
            content_data = await resolve_content_by_id(mention.strip(), user_id)
            if content_data:
                resolved_content.append(content_data)
                print(f"[parse_and_resolve_mentions] Resolved content: {content_data.get('platform')} - {content_data.get('title', 'Untitled')}")
            else:
                print(f"[parse_and_resolve_mentions] Could not resolve content for: {mention}")
        except Exception as e:
            print(f"[parse_and_resolve_mentions] Error resolving content {mention}: {str(e)}")
            continue
    
    # Create a cleaned message with titles instead of IDs for better readability
    cleaned_message = message
    for i, mention in enumerate(mentions):
        if i < len(resolved_content):
            content = resolved_content[i]
            title = content.get('title', 'Untitled')
            # Replace @[contentId]@ with @[Title]
            cleaned_message = cleaned_message.replace(f'@[{mention}]@', f'@[{title}]', 1)
    
    return resolved_content, cleaned_message

async def resolve_content_by_id(content_id: str, user_id: str) -> Optional[Dict[str, Any]]:
    """
    Resolve a single content ID to actual content data using existing backend functions.
    
    Args:
        content_id: Content ID like 'note:123'
        user_id: User ID for authorization
    
    Returns:
        Dictionary with content data or None if not found
    """
    try:
        # Parse content ID format
        if ':' not in content_id:
            # Legacy format - assume it's a smart note
            content_type = 'note'
            actual_id = content_id
        else:
            parts = content_id.split(':', 1)  # Split on first colon only
            content_type = parts[0]
            actual_id = parts[1]
        
        print(f"[resolve_content_by_id] Resolving {content_type}:{actual_id} for user {user_id}")
        
        # Resolve based on content type using existing backend functions
        if content_type == 'note':
            result = await get_note_by_id(actual_id, user_id)
            if result.get('success') and result.get('data', {}).get('note'):
                note = result['data']['note']
                return {
                    'platform': 'smart-notes',
                    'contentId': actual_id,
                    'title': note.get('title', 'Untitled Note'),
                    'content': note.get('content', ''),
                    'type': note.get('type', 'general'),
                    'tags': note.get('tags', []),
                    'important': note.get('important', False),
                    'createdAt': note.get('_creationTime', 0),
                    'userId': note.get('userId', user_id)
                }
        
        elif content_type == 'insight':
            # Insights have format: insight:analysisId:index
            # This would need insight-specific resolution logic
            print(f"[resolve_content_by_id] Insight content resolution not yet implemented for: {actual_id}")
            return None
        
        else:
            print(f"[resolve_content_by_id] Unknown content type: {content_type}")
            return None
            
    except Exception as e:
        print(f"[resolve_content_by_id] Error resolving content {content_id}: {str(e)}")
        import traceback
        traceback.print_exc()
        return None
    
    return None

def merge_content_context(existing_context: Optional[Dict[str, Any]], resolved_mentions: List[Dict[str, Any]]) -> Dict[str, Any]:
    """
    Merge resolved @ mentions with existing content context.
    
    Args:
        existing_context: Existing content_context from request
        resolved_mentions: List of resolved content from @ mentions
    
    Returns:
        Merged content context dictionary
    """
    if not resolved_mentions:
        return existing_context or {}
    
    # If no existing context, create new context with @ mentions
    if not existing_context:
        if len(resolved_mentions) == 1:
            # Single mention - use it as main context
            mention = resolved_mentions[0]
            return {
                'platform': mention['platform'],
                'contentId': mention['contentId'],
                'convex_data': {'data': mention},
                'content': mention,
                'mentions': resolved_mentions  # Keep all mentions for reference
            }
        else:
            # Multiple mentions - create general context
            return {
                'platform': 'multi-content',
                'mentions': resolved_mentions
            }
    
    # If existing context exists, add mentions to it
    merged_context = existing_context.copy()
    merged_context['mentions'] = resolved_mentions
    
    return merged_context

# === CHAT MODELS ===