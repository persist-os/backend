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
    has_context_injection: Optional[bool] = False
    vector_search_metadata: Optional[Dict[str, Any]] = None
    use_vector_search: Optional[bool] = True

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
        
        # Check for special flows first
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
        # Check if this is a project discovery flow
        elif _is_project_discovery_flow(request.query, request.session_id):
            print(f"[chat_with_agent] DEBUG: About to check project discovery flow")
            print(f"[chat_with_agent] DEBUG: request.session_id='{request.session_id}'")
            print(f"[chat_with_agent] DEBUG: request.query='{request.query}'")
            print(f"[chat_with_agent] 🎯 Detected project discovery flow")
            print(f"[chat_with_agent] Query: {request.query}")
            print(f"[chat_with_agent] Session ID: {request.session_id}")
            result = await _handle_project_discovery_flow(request, authenticated_user_id)
        else:
            # Check if this is a Gmail-specific context
            is_gmail_context = (request.content_context and 
                              request.content_context.get('platform') == 'gmail')
            
            # Check if this is an Instagram-specific context
            is_instagram_context = (request.content_context and 
                                  request.content_context.get('platform') == 'instagram')
            
            # Check if this is a YouTube-specific context
            is_youtube_context = (request.content_context and 
                                request.content_context.get('platform') == 'youtube')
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
                            
                        elif platform == 'instagram':
                            caption = mention.get('caption', '')
                            media_type = mention.get('mediaType', '')
                            insights = mention.get('insights', {})
                            analysis = mention.get('analysis', '')
                            context_part += f"Media Type: {media_type}\n"
                            context_part += f"Caption: {caption}\n"
                            if insights:
                                context_part += f"Insights: {json.dumps(insights, indent=2)}\n"
                            if analysis:
                                context_part += f"Analysis: {analysis}\n"
                                
                        elif platform == 'youtube':
                            description = mention.get('description', '')
                            statistics = mention.get('statistics', {})
                            analysis = mention.get('analysis', '')
                            context_part += f"Description: {description}\n"
                            if statistics:
                                context_part += f"Statistics: {json.dumps(statistics, indent=2)}\n"
                            if analysis:
                                context_part += f"Analysis: {analysis}\n"
                        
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
                        use_vector_search=request.use_vector_search
                    )
                    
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
            elif is_gmail_context:
                print(f"[chat_with_agent] Detected Gmail context, routing to Gmail discussion agent")
                
                # Debug logging for Gmail context
                print(f"[chat_with_agent] 🔍 [GMAIL DEBUG] Full content context received:")
                print(f"  - Platform: {request.content_context.get('platform')}")
                print(f"  - Content ID: {request.content_context.get('contentId')}")
                print(f"  - Has convex_data: {bool(request.content_context.get('convex_data'))}")
                print(f"  - Has content: {bool(request.content_context.get('content'))}")
                print(f"  - Content context keys: {list(request.content_context.keys())}")
                
                try:
                    # Extract Gmail context data from Convex
                    convex_data = request.content_context.get('convex_data', {})
                    gmail_data = convex_data.get('data', {})  # Gmail content is in the 'data' field
                    
                    # Extract key information
                    thread_id = request.content_context.get('contentId', '')
                    subject = gmail_data.get('subject', '')
                    snippet = gmail_data.get('snippet', '')
                    messages = gmail_data.get('messages', [])
                    from_sender = messages[0].get('from', '') if messages else gmail_data.get('from', '')
                    message_count = len(messages)
                    
                    # Build messages summary from cleaned data
                    messages_summary = []
                    if messages:  # Use the messages variable we extracted above
                        for i, msg in enumerate(messages):
                            messages_summary.append(f"Message {i+1}:")
                            messages_summary.append(f"  From: {msg.get('from', 'Unknown')}")
                            messages_summary.append(f"  To: {msg.get('to', 'Unknown')}")
                            messages_summary.append(f"  Date: {msg.get('date', 'Unknown')}")
                            messages_summary.append(f"  Subject: {msg.get('subject', 'No subject')}")
                            if msg.get('body'):
                                # Truncate body if too long
                                body = msg['body'][:500] + "..." if len(msg['body']) > 500 else msg['body']
                                messages_summary.append(f"  Body: {body}")
                            elif msg.get('snippet'):
                                messages_summary.append(f"  Snippet: {msg['snippet']}")
                            messages_summary.append("")
                    
                    # Create context message for Gmail discussion
                    context_message = f"""Gmail Thread Context:
Thread ID: {thread_id}
Subject: {subject}
From: {from_sender}
Message Count: {message_count}
Snippet: {snippet}

Messages:
{chr(10).join(messages_summary) if messages_summary else 'No messages available'}

Please help me discuss this Gmail thread. You can analyze the content, suggest responses, or help me understand the conversation flow."""
                    
                    print(f"[chat_with_agent] 🔍 [GMAIL DEBUG] Extracted: subject='{subject}', from='{from_sender}', messages={message_count}")
                    
                    # Use the general chat agent with Gmail context
                    result = await chat_agent.process_message(
                        input_text=context_message,
                        user_id=request.user_id,
                        is_first_message=request.is_first_message,
                        session_id=request.session_id,
                        user_info=user_context,
                        use_vector_search=request.use_vector_search
                    )
                    
                    # Add Gmail-specific metadata
                    if 'metadata' not in result:
                        result['metadata'] = {}
                    result['metadata']['platform_context'] = 'gmail'
                    result['metadata']['content_id'] = thread_id
                    result['metadata']['subject'] = subject
                    result['metadata']['from'] = from_sender
                    result['metadata']['has_full_data'] = convex_data is not None
                    result['metadata']['message_count'] = message_count
                    
                except Exception as e:
                    print(f"[chat_with_agent] ❌ [GMAIL ERROR] Failed to process Gmail context: {str(e)}")
                    print(f"[chat_with_agent] ❌ [GMAIL ERROR] Error details: {type(e).__name__}")
                    import traceback
                    print(f"[chat_with_agent] ❌ [GMAIL ERROR] Traceback: {traceback.format_exc()}")
                    
                    # Fallback response
                    result = {
                        "response": "I encountered an error processing this Gmail content. Please try again.",
                        "status": "error",
                        "session_id": request.session_id,
                        "metadata": {"error": str(e)}
                    }
            elif is_instagram_context:
                print(f"[chat_with_agent] Detected Instagram context, routing to Instagram discussion agent")
                
                # Debug logging for Instagram context
                print(f"[chat_with_agent] 🔍 [INSTAGRAM DEBUG] Full content context received:")
                print(f"  - Platform: {request.content_context.get('platform')}")
                print(f"  - Content ID: {request.content_context.get('contentId')}")
                print(f"  - Has convex_data: {bool(request.content_context.get('convex_data'))}")
                print(f"  - Has content: {bool(request.content_context.get('content'))}")
                print(f"  - Content context keys: {list(request.content_context.keys())}")
                
                if request.content_context.get('convex_data'):
                    convex_data = request.content_context.get('convex_data')
                    print(f"[chat_with_agent] 🔍 [CONVEX DATA DEBUG] Instagram convex data:")
                    print(f"  - Has data: {bool(convex_data.get('data'))}")
                    print(f"  - Data keys: {list(convex_data.get('data', {}).keys()) if convex_data.get('data') else 'none'}")
                    print(f"  - Has comments: {bool(convex_data.get('data', {}).get('comments'))}")
                    print(f"  - Comments length: {len(convex_data.get('data', {}).get('comments', []))}")
                    print(f"  - Comments sample: {convex_data.get('data', {}).get('comments', [])[:2] if convex_data.get('data', {}).get('comments') else 'none'}")
                    print(f"  - Has insights: {bool(convex_data.get('data', {}).get('insights'))}")
                    print(f"  - Insights keys: {list(convex_data.get('data', {}).get('insights', {}).keys()) if convex_data.get('data', {}).get('insights') else 'none'}")
                    print(f"  - Full convex data structure: {json.dumps(convex_data, indent=2, default=str)}")
                
                try:
                    # Extract Instagram context data from the new Zustand store format
                    convex_data = request.content_context.get('convex_data')
                    instagram_data = convex_data or request.content_context.get('content', {})
                    
                    # Extract key information
                    post_id = request.content_context.get('contentId', '')
                    caption = instagram_data.get('data', {}).get('caption', '') if convex_data else instagram_data.get('caption', '')
                    media_type = instagram_data.get('data', {}).get('mediaType', '') if convex_data else instagram_data.get('mediaType', '')
                    permalink = instagram_data.get('data', {}).get('permalink', '') if convex_data else instagram_data.get('permalink', '')
                    insights = instagram_data.get('data', {}).get('insights', {}) if convex_data else instagram_data.get('insights', {})
                    children = instagram_data.get('data', {}).get('children', []) if convex_data else instagram_data.get('children', [])
                    comments = instagram_data.get('data', {}).get('comments', []) if convex_data else instagram_data.get('comments', [])
                    analysis = instagram_data.get('analysisMarkdown') or instagram_data.get('analysis', {})
                    
                    print(f"[chat_with_agent] 🔍 [EXTRACTED DATA DEBUG] Instagram extracted data:")
                    print(f"  - Post ID: {post_id}")
                    print(f"  - Caption: {caption[:100]}...")
                    print(f"  - Media Type: {media_type}")
                    print(f"  - Permalink: {permalink}")
                    print(f"  - Comments count: {len(comments) if comments else 0}")
                    print(f"  - Comments sample: {comments[:2] if comments else 'none'}")
                    print(f"  - Children count: {len(children) if children else 0}")
                    print(f"  - Insights keys: {list(insights.keys()) if insights else 'none'}")
                    print(f"  - Analysis: {analysis[:100] if analysis else 'none'}...")
                    
                    # Format Instagram data for the agent
                    instagram_context = {
                        'post_id': post_id,
                        'platform': 'instagram',
                        'caption': caption,
                        'media_type': media_type,
                        'permalink': permalink,
                        'insights': insights,
                        'children': children,
                        'comments': comments,
                        'analysis': analysis,
                        'has_full_data': convex_data is not None
                    }
                    
                    # Create context message for Instagram
                    context_message = f"""
I'm discussing this Instagram post with the user:

**Post ID:** {post_id}
**Media Type:** {media_type}
**Caption:** {caption}
**Permalink:** {permalink}

**Performance Metrics:**
{json.dumps(insights, indent=2)}

**Carousel Children:** {len(children) if children else 0} items
**Comments:** {len(comments) if comments else 0} comments

**Comments Details:**
{json.dumps(comments, indent=2) if comments else 'No comments available'}

**Analysis:** {analysis if analysis else 'No analysis available'}

**User's Question:** {request.query}

Please help them understand and work with this Instagram post content. Consider the performance metrics, engagement patterns, and any analysis available.
"""
                    
                    print(f"[chat_with_agent] 🔍 [CONTEXT MESSAGE DEBUG] Context message length: {len(context_message)}")
                    print(f"[chat_with_agent] 🔍 [CONTEXT MESSAGE DEBUG] Context message preview: {context_message[:500]}...")
                    
                    # For now, use the general chat agent with Instagram context
                    # In the future, we could create a dedicated Instagram agent
                    result = await chat_agent.process_message(
                        input_text=context_message,
                        user_id=request.user_id,
                        is_first_message=request.is_first_message,
                        session_id=request.session_id,
                        user_info=user_context,
                        use_vector_search=request.use_vector_search
                    )
                    
                    # Add Instagram-specific metadata
                    if 'metadata' not in result:
                        result['metadata'] = {}
                    result['metadata']['platform_context'] = 'instagram'
                    result['metadata']['content_id'] = post_id
                    result['metadata']['media_type'] = media_type
                    result['metadata']['has_full_data'] = convex_data is not None
                    result['metadata']['comments_count'] = len(comments) if comments else 0
                    
                except Exception as e:
                    print(f"[chat_with_agent] Error in Instagram agent processing: {str(e)}")
                    import traceback
                    traceback.print_exc()
                    result = {
                        "response": "I encountered an error processing this Instagram content. Please try again.",
                        "status": "error",
                        "session_id": request.session_id,
                        "metadata": {"error": str(e)}
                    }
            elif is_youtube_context:
                print(f"[chat_with_agent] Detected YouTube context, routing to YouTube discussion agent")
                
                # Debug logging for YouTube context
                print(f"[chat_with_agent] 🔍 [YOUTUBE DEBUG] Full content context received:")
                print(f"  - Platform: {request.content_context.get('platform')}")
                print(f"  - Content ID: {request.content_context.get('contentId')}")
                print(f"  - Has convex_data: {bool(request.content_context.get('convex_data'))}")
                print(f"  - Has content: {bool(request.content_context.get('content'))}")
                print(f"  - Content context keys: {list(request.content_context.keys())}")
                
                if request.content_context.get('convex_data'):
                    convex_data = request.content_context.get('convex_data')
                    print(f"[chat_with_agent] 🔍 [CONVEX DATA DEBUG] YouTube convex data:")
                    print(f"  - Has data: {bool(convex_data.get('data'))}")
                    print(f"  - Data keys: {list(convex_data.get('data', {}).keys()) if convex_data.get('data') else 'none'}")
                    print(f"  - Has comments: {bool(convex_data.get('data', {}).get('comments'))}")
                    print(f"  - Comments length: {len(convex_data.get('data', {}).get('comments', []))}")
                    print(f"  - Comments sample: {convex_data.get('data', {}).get('comments', [])[:2] if convex_data.get('data', {}).get('comments') else 'none'}")
                    print(f"  - Has insights: {bool(convex_data.get('data', {}).get('insights'))}")
                    print(f"  - Insights keys: {list(convex_data.get('data', {}).get('insights', {}).keys()) if convex_data.get('data', {}).get('insights') else 'none'}")
                    print(f"  - Full convex data structure: {json.dumps(convex_data, indent=2, default=str)}")
                
                try:
                    # Extract YouTube context data from the new Zustand store format
                    convex_data = request.content_context.get('convex_data')
                    youtube_data = convex_data or request.content_context.get('content', {})
                    
                    # Extract key information according to Convex schema
                    video_id = request.content_context.get('contentId', '')
                    title = youtube_data.get('snippet', {}).get('title', '') if convex_data else youtube_data.get('title', '')
                    description = youtube_data.get('snippet', {}).get('description', '') if convex_data else youtube_data.get('description', '')
                    published_at = youtube_data.get('snippet', {}).get('published_at', '') if convex_data else youtube_data.get('published_at', '')
                    channel = youtube_data.get('snippet', {}).get('channel', {}) if convex_data else youtube_data.get('channel', {})
                    statistics = youtube_data.get('statistics', {}) if convex_data else youtube_data.get('statistics', {})
                    comments = youtube_data.get('comments', {}).get('comments', []) if convex_data else youtube_data.get('comments', [])
                    analysis = youtube_data.get('analysisMarkdown') or youtube_data.get('analysis', {})
                    
                    print(f"[chat_with_agent] 🔍 [EXTRACTED DATA DEBUG] YouTube extracted data:")
                    print(f"  - Video ID: {video_id}")
                    print(f"  - Title: {title[:100]}...")
                    print(f"  - Description: {description[:100]}...")
                    print(f"  - Published: {published_at}")
                    print(f"  - Channel: {channel}")
                    print(f"  - Comments count: {len(comments) if comments else 0}")
                    print(f"  - Comments sample: {comments[:2] if comments else 'none'}")
                    print(f"  - Statistics: {statistics}")
                    print(f"  - Analysis: {analysis[:100] if analysis else 'none'}...")
                    
                    # Defensive extraction for channel
                    if isinstance(channel, dict):
                        channel_title = channel.get('title', 'Unknown')
                        channel_id = channel.get('id', 'Unknown ID')
                    elif isinstance(channel, str):
                        channel_title = channel
                        channel_id = 'Unknown ID'
                    else:
                        channel_title = 'Unknown'
                        channel_id = 'Unknown ID'

                    # Format YouTube data for the agent
                    youtube_context = {
                        'video_id': video_id,
                        'platform': 'youtube',
                        'title': title,
                        'description': description,
                        'published_at': published_at,
                        'channel': channel,
                        'statistics': statistics,
                        'comments': comments,
                        'analysis': analysis,
                        'has_full_data': convex_data is not None
                    }
                    
                    # Create context message for YouTube
                    context_message = f"""
I'm discussing this YouTube video with the user:

**Video ID:** {video_id}
**Title:** {youtube_context['title']}
**Description:** {youtube_context['description']}
**Published:** {published_at}
**Channel:** {channel_title} ({channel_id})

**Performance Statistics:**
{json.dumps(statistics, indent=2)}

**Comments:** {len(comments) if comments else 0} comments

**Comments Details:**
{json.dumps(comments, indent=2) if comments else 'No comments available'}

**Analysis:** {analysis if analysis else 'No analysis available'}

**User's Question:** {request.query}

Please help them understand and work with this YouTube video content. Consider the performance metrics, engagement patterns, and any analysis available.
"""
                    
                    print(f"[chat_with_agent] 🔍 [CONTEXT MESSAGE DEBUG] Context message length: {len(context_message)}")
                    print(f"[chat_with_agent] 🔍 [CONTEXT MESSAGE DEBUG] Context message preview: {context_message[:500]}...")
                    
                    # For now, use the general chat agent with YouTube context
                    # In the future, we could create a dedicated YouTube agent
                    result = await chat_agent.process_message(
                        input_text=context_message,
                        user_id=request.user_id,
                        is_first_message=request.is_first_message,
                        session_id=request.session_id,
                        user_info=user_context,
                        use_vector_search=request.use_vector_search
                    )
                    
                    # Add YouTube-specific metadata
                    if 'metadata' not in result:
                        result['metadata'] = {}
                    result['metadata']['platform_context'] = 'youtube'
                    result['metadata']['content_id'] = video_id
                    result['metadata']['title'] = youtube_context['title']
                    result['metadata']['channel'] = channel_title
                    result['metadata']['channel_id'] = channel_id
                    result['metadata']['has_full_data'] = convex_data is not None
                    result['metadata']['comments_count'] = len(comments) if comments else 0
                    
                except Exception as e:
                    print(f"[chat_with_agent] Error in YouTube agent processing: {str(e)}")
                    import traceback
                    traceback.print_exc()
                    result = {
                        "response": "I encountered an error processing this YouTube content. Please try again.",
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
                    use_vector_search=request.use_vector_search if request.use_vector_search is not None else True
                )
                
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
                    use_vector_search=request.use_vector_search if request.use_vector_search is not None else True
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
        message: The user message containing @ mentions like @[note:123]@, @[youtube:456]@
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
        content_id: Content ID like 'note:123', 'youtube:456', 'instagram:789'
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
        
        elif content_type == 'instagram':
            result = await get_instagram_post(user_id, actual_id)
            if result.get('success') and result.get('post'):
                post = result['post']
                post_data = post.get('data', {})
                return {
                    'platform': 'instagram',
                    'contentId': actual_id,
                    'title': f"Instagram Post - {post_data.get('caption', 'No caption')[:50]}...",
                    'caption': post_data.get('caption', ''),
                    'mediaType': post_data.get('media_type', ''),
                    'permalink': post_data.get('permalink', ''),
                    'insights': post_data.get('insights', {}),
                    'comments': post_data.get('comments', []),
                    'analysis': post.get('analysisMarkdown') or post.get('analysis', ''),
                    'createdAt': post_data.get('timestamp', 0),
                    'userId': user_id
                }
        
        elif content_type == 'youtube':
            result = await get_youtube_video_details(user_id, actual_id)
            if result.get('success') and result.get('data', {}).get('video'):
                video = result['data']['video']
                snippet = video.get('snippet', {})
                return {
                    'platform': 'youtube',
                    'contentId': actual_id,
                    'title': snippet.get('title', 'Untitled Video'),
                    'description': snippet.get('description', ''),
                    'published_at': snippet.get('published_at', ''),
                    'channel': snippet.get('channel', {}),
                    'statistics': video.get('statistics', {}),
                    'comments': video.get('comments', {}).get('comments', []),
                    'analysis': video.get('analysisMarkdown') or video.get('analysis', ''),
                    'createdAt': snippet.get('published_at', 0),
                    'userId': user_id
                }
        
        elif content_type == 'gmail':
            # Note: get_gmail_thread_by_id might need to be implemented
            # For now, we'll skip Gmail resolution or use get_gmail_threads with filtering
            print(f"[resolve_content_by_id] Gmail content resolution not yet implemented for: {actual_id}")
            return None
        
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

# === PROJECT DISCOVERY HELPER METHODS ===

def _is_project_discovery_flow(query: str, session_id: Optional[str]) -> bool:
    """
    Check if this is a project discovery flow.
    
    Args:
        query: The user's query
        session_id: The session ID
        
    Returns:
        bool: True if this is a project discovery flow
    """
    # Check if session is already a project discovery session
    is_project_session = session_id and session_id.startswith("project_discovery_")
    
    # Debug logging
    print(f"[_is_project_discovery_flow] DEBUG: session_id='{session_id}', is_project_session={is_project_session}")
    
    # For new sessions, we'll let the frontend determine this
    # The frontend will create project discovery sessions when "new project" is clicked
    return is_project_session

async def _handle_project_discovery_flow(request: ChatRequest, user_id: str) -> Dict[str, Any]:
    """
    Handle project discovery flow using the 2-agent system.
    
    Args:
        request: The chat request
        user_id: The authenticated user ID
        
    Returns:
        dict: Response with constellation updates and next question
    """
    try:
        from app.agents.project_discovery.project_conversation_analyzer import project_conversation_analyzer
        from app.agents.project_discovery.fingerprint_canvas_agent import fingerprint_canvas_agent
        from app.convex_toolkit.api.projects_convex import create_project_convex
        from app.convex_toolkit.api.fingerprint_convex import create_fingerprint_convex
        
        # Get or create fingerprint for this project
        fingerprint_id = None
        if hasattr(request, 'session_data') and request.session_data:
            fingerprint_id = request.session_data.get('fingerprint_id')
        
        if not fingerprint_id:
            # Create a project first
            project_response = await create_project_convex(
                user_id=user_id,
                name="Project Discovery",
                description="Auto-generated project for discovery"
            )
            
            if not project_response.get('success'):
                raise Exception(f"Failed to create project: {project_response.get('message', 'Unknown error')}")
            
            project_id = project_response.get('data')
            print(f"[_handle_project_discovery_flow] Created project_id: {project_id}")
            
            # Extract just the ID string from the response
            if isinstance(project_id, dict):
                project_id = project_id.get('data')
            
            # Create new fingerprint
            fingerprint_response = await create_fingerprint_convex(
                project_id=project_id,
                user_id=user_id,
                name="Project Discovery",
                description="Auto-generated project fingerprint"
            )
            fingerprint_id = fingerprint_response.get('data', {}).get('_id')
        
        # Agent 1: Analyze + Write (with feedback from Agent 2)
        analyzer = project_conversation_analyzer()
        
        # Agent 2: Read + Update (get ready fields for feedback)
        manager = fingerprint_canvas_agent()
        constellation = await manager.update_constellation(
            fingerprint_id=fingerprint_id,
            user_id=user_id
        )
        
        # Agent 1: Analyze with feedback from Agent 2
        result = await analyzer.analyze_message(
            message=request.query,
            fingerprint_id=fingerprint_id,
            user_id=user_id,
            ready_fields=constellation.get("ready_fields", [])  # Feedback loop!
        )
        
        # Generate session ID if needed
        session_id = request.session_id or f"project_discovery_{user_id}_{int(time.time())}"
        
        return {
            "response": result["response"],
            "chat_response": result["response"],
            "status": "success",
            "session_id": session_id,
            "metadata": {
                "is_project_discovery_flow": True,
                "constellation_updates": constellation["constellation_state"],
                "completion_percentage": constellation["completion_percentage"],
                "fingerprint_id": fingerprint_id,
                "discovered_fields": result["discovered_fields"],
                "remaining_fields": result["remaining_fields"]
            }
        }
        
    except Exception as e:
        import traceback
        traceback.print_exc()
        print(f"[_handle_project_discovery_flow] Error: {str(e)}")
        
        return {
            "response": "I'm having trouble with project discovery. Please try again.",
            "status": "error",
            "session_id": request.session_id or f"error_{int(time.time())}",
            "metadata": {
                "is_project_discovery_flow": True,
                "error": str(e)
            }
        }

# === CHAT MODELS ===