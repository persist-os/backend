from fastapi import APIRouter, Request, HTTPException, status
from pydantic import BaseModel
from typing import Optional, Dict, Any
from app.agents.chat_engine import chat_agent
from app.agents.onboarding.runner import handle_onboarding_message
from app.convex_toolkit import ConvexToolkit
from app.utility import validate_required_fields
from app.auth.auth_service import auth_service
import json
import time

# Apply authentication to all routes in this router
router = APIRouter()
convex_toolkit = ConvexToolkit()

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
            # Check if this is a Gmail-specific context
            is_gmail_context = (request.content_context and 
                              request.content_context.get('platform') == 'gmail')
            
            if is_gmail_context:
                print(f"[chat_with_agent] Detected Gmail context, routing to Gmail discussion agent")
                
                # Import Gmail agents here to avoid circular imports
                from app.agents.email_discussion_agent import load_email_discussion_prompts
                from agno.agent import Agent
                from agno.models.google import Gemini
                from app.config import GOOGLE_PROJECT_ID, GOOGLE_LOCATION
                from app.agents.gemini_flash_utils import get_gemini_flash_client
                from app.gmail_toolkit.core import GmailToolkit
                
                try:
                    # Extract Gmail context data - this is just basic metadata
                    gmail_basic_data = request.content_context.get('content', {})
                    thread_id = request.content_context.get('contentId') or gmail_basic_data.get('data', {}).get('threadId')
                    
                    # Fetch the complete thread data with all replies using GmailToolkit
                    gmail_toolkit = GmailToolkit()
                    enriched_thread_data = None
                    
                    if thread_id:
                        print(f"[chat_with_agent] Fetching complete Gmail thread: {thread_id}")
                        try:
                            # Get the full thread with all messages/replies
                            thread_result = await gmail_toolkit.get_thread(request.user_id, thread_id)
                            
                            if 'error' not in thread_result:
                                enriched_thread_data = thread_result
                                print(f"[chat_with_agent] Successfully fetched thread with {len(thread_result.get('messages', []))} messages")
                            else:
                                print(f"[chat_with_agent] Error fetching thread: {thread_result['error']}")
                        except Exception as e:
                            print(f"[chat_with_agent] Exception fetching thread: {str(e)}")
                    
                    # Use enriched data if available, otherwise fall back to basic data
                    if enriched_thread_data:
                        gmail_data = enriched_thread_data
                        # Extract subject from thread messages if not in basic data
                        messages = enriched_thread_data.get('messages', [])
                        if messages and not request.content_context.get('title'):
                            first_message = messages[0]
                            headers = first_message.get('payload', {}).get('headers', [])
                            for header in headers:
                                if header.get('name', '').lower() == 'subject':
                                    request.content_context['title'] = header.get('value', 'No Subject')
                                    break
                    else:
                        gmail_data = gmail_basic_data
                        print(f"[chat_with_agent] Using basic Gmail data as fallback")
                    
                    # Format Gmail data for the agent
                    gmail_context = {
                        'subject': request.content_context.get('title', 'No Subject'),
                        'platform': 'gmail',
                        'content_id': request.content_context.get('contentId', ''),
                        'analysis': request.content_context.get('analysis', ''),
                        'thread_id': thread_id,
                        'data': gmail_data,
                        'has_full_thread': enriched_thread_data is not None
                    }
                    
                    # Create a conversational Gmail agent (without structured response model for chat)
                    prompts = load_email_discussion_prompts()
                    client = get_gemini_flash_client()
                    
                    gmail_agent = Agent(
                        name="Email Discussion Agent",
                        model=Gemini(
                            id="gemini-2.0-flash-exp",
                            vertexai=True,
                            project_id=GOOGLE_PROJECT_ID,
                            location=GOOGLE_LOCATION,
                            client=client
                        ),
                        instructions=prompts['instructions'],
                        description=prompts['description'],
                        debug_mode=True,
                        markdown=True  # Enable markdown for better formatting
                    )
                    
                    # Format the message with Gmail context - include thread structure if available
                    if enriched_thread_data and enriched_thread_data.get('messages'):
                        # Format full thread conversation
                        thread_messages = []
                        for msg in enriched_thread_data.get('messages', []):
                            headers = {h.get('name', '').lower(): h.get('value', '') 
                                     for h in msg.get('payload', {}).get('headers', [])}
                            
                            thread_messages.append({
                                'from': headers.get('from', 'Unknown'),
                                'to': headers.get('to', 'Unknown'),
                                'subject': headers.get('subject', 'No Subject'),
                                'date': headers.get('date', 'Unknown Date'),
                                'snippet': msg.get('snippet', 'No content'),
                                'message_id': msg.get('id', 'Unknown ID')
                            })
                        
                        email_content = f"""
COMPLETE EMAIL THREAD (with {len(thread_messages)} messages):

{json.dumps(thread_messages, indent=2)}

FULL THREAD DATA:
{json.dumps(enriched_thread_data, indent=2)}
"""
                    else:
                        email_content = json.dumps(gmail_data, indent=2) if gmail_data else "No email content available"
                    
                    context_message = f"""
I'm discussing this Gmail email thread with the user:

**Subject:** {gmail_context['subject']}
**Thread ID:** {thread_id}
**Has Full Thread Data:** {gmail_context['has_full_thread']}

**Email Thread Data:** 
{email_content}

**User's Question:** {request.query}

Please help them understand and work with this email thread content. If this is a thread with multiple messages, make sure to analyze the entire conversation flow and reply patterns.
"""
                    
                    # Run the Gmail agent
                    gmail_result = gmail_agent.run(
                        message=context_message,
                        stream=False
                    )
                    
                    # Extract response from Gmail agent
                    if hasattr(gmail_result, 'content'):
                        gmail_response = gmail_result.content
                    elif hasattr(gmail_result, 'get_content_as_string'):
                        gmail_response = gmail_result.get_content_as_string()
                    else:
                        gmail_response = str(gmail_result)
                    
                    # Create session ID for Gmail conversations if it's first message
                    if request.is_first_message:
                        session_id = f"gmail_{request.user_id}_{int(time.time())}"
                    else:
                        session_id = request.session_id
                    
                    result = {
                        "response": gmail_response,
                        "chat_response": gmail_response,
                        "status": "success",
                        "session_id": session_id,
                        "metadata": {
                            "platform_context": "gmail",
                            "content_id": gmail_context['content_id'],
                            "subject": gmail_context['subject'],
                            "thread_id": thread_id,
                            "has_full_thread": gmail_context['has_full_thread'],
                            "message_count": len(enriched_thread_data.get('messages', [])) if enriched_thread_data else 1
                        }
                    }
                    
                except Exception as e:
                    print(f"[chat_with_agent] Error in Gmail agent processing: {str(e)}")
                    import traceback
                    traceback.print_exc()
                    result = {
                        "response": "I encountered an error processing this Gmail content. Please try again.",
                        "status": "error",
                        "session_id": request.session_id,
                        "metadata": {"error": str(e)}
                    }
            else:
                # Process the message using the chat agent
                # Note: Passing user_info parameter, letting the chat_agent fetch it for first messages
                result = await chat_agent.process_message(
                    input_text=request.query,
                    user_id=request.user_id,
                    is_first_message=request.is_first_message,
                    session_id=request.session_id,
                    user_info=request.vector_search_metadata.get("context") if request.vector_search_metadata else None,
                    use_vector_search=request.use_vector_search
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
        
        # Log the session ID we're returning (especially important for first messages)
        if result.get("session_id") != request.session_id:
            print(f"[chat_with_agent] Session ID changed from {request.session_id} to {result.get('session_id')}")
        else:
            print(f"[chat_with_agent] Returning session_id: {result.get('session_id')}")
            
        return result

    except Exception as e:
        print(f"[chat_with_agent] Error processing request: {e}")
        return {"response": "Something went wrong. Please try again later.", "error": str(e)}