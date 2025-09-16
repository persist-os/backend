from fastapi import APIRouter, Request, HTTPException, status
from pydantic import BaseModel, Field
from typing import Optional, Dict, Any, List
from app.agents.project_discovery_agent import create_project_discovery_agent
from app.agents.chat_engine.context_grader import context_grader
from app.auth.auth_service import auth_service
from app.utils.runoutput_utils import extract_content_from_runoutput, process_agent_result_with_fallback
import time
import uuid
import json

# Apply authentication to all routes in this router
router = APIRouter()

# === PROJECT DISCOVERY MODELS ===

class ProjectDiscoveryRequest(BaseModel):
    user_id: str
    query: str
    is_first_message: bool = False
    session_id: Optional[str] = None
    content_context: Optional[Dict[str, Any]] = None
    project_name: str = ""
    project_description: Optional[str] = None

    def validate(self):
        if self.is_first_message and self.session_id is not None:
            raise ValueError("session_id must be None for first messages")
        if not self.is_first_message and self.session_id is None:
            raise ValueError("session_id is required for non-first messages")
        return True

class ProjectDiscoveryResponse(BaseModel):
    response: str
    status: str
    session_id: str
    user_message: str
    suggestions: List[str] = []
    metadata: Dict[str, Any] = {}

# === PROJECT DISCOVERY ENDPOINT ===

@router.post("/project-discovery", response_model=ProjectDiscoveryResponse)
async def project_discovery_conversation(
    request: ProjectDiscoveryRequest,
    http_request: Request
):
    """
    Handle project discovery conversations with project context awareness.
    This endpoint is specifically designed for project discovery sessions where
    the AI helps users explore and understand their projects.
    """
    try:
        print(f"[project_discovery_conversation] Received request from user_id={request.user_id}, project={request.project_name}")
        
        # Log project context details
        if request.content_context:
            print(f"[project_discovery_conversation] 📋 PROJECT CONTEXT RECEIVED:")
            print(f"  - Platform: {request.content_context.get('platform')}")
            print(f"  - Content ID: {request.content_context.get('contentId')}")
            print(f"  - Title: {request.content_context.get('title')}")
            print(f"  - Has analysis: {bool(request.content_context.get('analysis'))}")
            print(f"  - Has additional context: {bool(request.content_context.get('additionalContext'))}")
            if request.content_context.get('additionalContext'):
                context_preview = request.content_context.get('additionalContext', '')[:200]
                print(f"  - Context preview: {context_preview}...")
        else:
            print(f"[project_discovery_conversation] ⚠️ No project context provided")

        # Validate required fields
        if not request.user_id or not request.query:
            return ProjectDiscoveryResponse(
                response="Invalid request parameters",
                status="error",
                session_id=request.session_id or "",
                user_message=request.query
            )
            
        # Get the authenticated user ID from request state
        if hasattr(http_request.state, "user_id") and http_request.state.user_id:
            authenticated_user_id = http_request.state.user_id
            print(f"[project_discovery_conversation] Using authenticated user_id: {authenticated_user_id}")
        else:
            print(f"[project_discovery_conversation] No authenticated user in request state, performing authentication")
            authenticated_user_id = await auth_service.authenticate_request(http_request)
            
        # Security check: Ensure authenticated user can only access their own data
        if authenticated_user_id != request.user_id:
            print(f"[project_discovery_conversation] Authentication mismatch: {authenticated_user_id} tried to access {request.user_id}'s data")
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You can only access your own project data"
            )

        # Validate session_id rules
        try:
            request.validate()
        except ValueError as e:
            return ProjectDiscoveryResponse(
                response=str(e),
                status="error",
                session_id=request.session_id or "",
                user_message=request.query
            )

        # Generate session ID if this is the first message
        session_id = request.session_id
        if request.is_first_message and not session_id:
            session_id = f"project_discovery_{request.user_id}_{int(time.time())}"
            print(f"[project_discovery_conversation] Generated new session ID: {session_id}")

        # Prepare enhanced context message for project discovery
        if request.content_context:
            project_title = request.content_context.get('title', request.project_name or 'Unnamed Project')
            project_analysis = request.content_context.get('analysis', '')
            additional_context = request.content_context.get('additionalContext', '')
            
            # Build comprehensive project context message
            context_message = f"""I'm helping you explore and understand your project: "{project_title}".

PROJECT CONTEXT:
{additional_context if additional_context else project_analysis if project_analysis else 'No detailed project information available yet.'}

USER'S QUESTION: {request.query}

As your project discovery assistant, I'll help you:
- Understand your project's current state and potential
- Identify patterns in your work and approach
- Explore your goals, challenges, and opportunities
- Develop insights about your working style and preferences

Please provide a thoughtful, project-focused response that helps the user gain deeper insights into their project and working approach."""

            print(f"[project_discovery_conversation] 🔍 Enhanced context message length: {len(context_message)}")
            
            user_input = context_message
        else:
            # No project context - guide user to provide more information
            user_input = f"""I'm here to help you explore and understand your project through conversation.

USER'S MESSAGE: {request.query}

Since I don't have specific project context yet, I'll help you:
- Clarify your project goals and vision
- Understand your working style and preferences  
- Identify opportunities and challenges
- Develop insights about your approach

Please respond in a way that helps the user share more about their project and discover insights about their working style."""

        # Prepare agent context with project and user information
        agent_context = {
            "user_id": request.user_id,
            "session_id": session_id,
            "project_name": request.project_name or request.content_context.get('title', 'Unnamed Project') if request.content_context else 'Unnamed Project',
            "is_first_message": request.is_first_message
        }
        
        # Add project context if available
        if request.content_context:
            agent_context["project_context"] = request.content_context
            
        # Extract user context for additional insights
        user_context, context_was_graded, grading_metadata = context_grader.extract_user_context({})
        if user_context:
            agent_context["user_info"] = user_context

        # Create and run the dedicated project discovery agent
        start_time = time.time()
        
        project_agent = create_project_discovery_agent(context=agent_context)
        agent_result = project_agent.run(input=user_input)  # Agno returns RunOutput directly
        
        processing_time_ms = int((time.time() - start_time) * 1000)
        
        # Extract the response content using our utility function
        response_content = extract_content_from_runoutput(
            agent_result, 
            fallback_content="I'm here to help you explore your project. What would you like to discuss?"
        )
        
        # Process the full result for additional metadata
        processed_result = process_agent_result_with_fallback(agent_result)
        
        # Format the result to match expected response structure
        result = {
            "response": response_content,
            "status": "success",
            "session_id": session_id,
            "user_message": request.query
        }
        
        print(f"[project_discovery_conversation] Project discovery agent completed in {processing_time_ms}ms")
        print(f"[project_discovery_conversation] Agent result type: {processed_result.get('result_type')}")
        print(f"[project_discovery_conversation] Processing success: {processed_result.get('processing_success')}")
        print(f"[project_discovery_conversation] Response length: {len(response_content)} characters")

        # Create metadata for the response
        metadata = {
            'is_project_discovery': True,
            'processing_time_ms': processing_time_ms,
            'project_name': request.project_name or request.content_context.get('title', 'Unnamed Project') if request.content_context else 'Unnamed Project',
            'has_project_context': bool(request.content_context),
            'agent_type': 'project_discovery',
            'agent_processing': {
                'result_type': processed_result.get('result_type', 'unknown'),
                'original_type': processed_result.get('original_type', 'unknown'),
                'processing_success': processed_result.get('processing_success', False)
            }
        }
        
        # Add grading metadata if context was graded
        if context_was_graded and grading_metadata:
            metadata['context_graded'] = True
            metadata['grading_summary'] = grading_metadata
        else:
            metadata['context_graded'] = False
            
        # Generate project discovery specific suggestions
        suggestions = []
        if request.content_context:
            suggestions = [
                "What challenges are you currently facing with this project?",
                "How do you typically approach projects like this?",
                "What would success look like for this project?"
            ]
        else:
            suggestions = [
                "Tell me more about what you're working on",
                "What are your main goals for this project?",
                "What's your preferred way of working on projects?"
            ]
        
        # Update result with metadata and suggestions
        result['metadata'] = metadata
        result['suggestions'] = suggestions

        return ProjectDiscoveryResponse(
            response=result.get('response') or result.get('chat_response', ''),
            status=result.get('status', 'success'),
            session_id=result.get('session_id', session_id),
            user_message=result.get('user_message', request.query),
            suggestions=result.get('suggestions', []),
            metadata=result.get('metadata', {})
        )

    except Exception as e:
        print(f"[project_discovery_conversation] Error processing request: {str(e)}")
        import traceback
        traceback.print_exc()
        
        return ProjectDiscoveryResponse(
            response="I encountered an issue while exploring your project. Let's try a different approach - could you tell me more about what you're working on?",
            status="error",
            session_id=request.session_id or f"error_{int(time.time())}",
            user_message=request.query,
            suggestions=[
                "What is this project about?",
                "What are you trying to accomplish?",
                "What would success look like for you?"
            ],
            metadata={
                "is_project_discovery": True,
                "error": str(e)
            }
        )
