from fastapi import APIRouter, Request, HTTPException, status
from pydantic import BaseModel
from typing import Optional, Dict, Any, List
from app.agents.project_discovery_agent import create_project_discovery_agent
from app.agents.chat_engine.context.context_grader import context_grader
from app.auth.auth_service import auth_service
from app.utils.runoutput_utils import extract_content_from_runoutput, process_agent_result_with_fallback
from app.agents.project_discovery_orchestrator import process_project_discovery_message
import time

# Apply authentication to all routes in this router
router = APIRouter()

# === PROJECT DISCOVERY MODELS ===

class ProjectDiscoveryRequest(BaseModel):
    user_id: str
    query: Optional[str] = None  # Allow query to be optional for fingerprint generation
    user_message: Optional[str] = None  # Alternative field name for user message
    project_id: Optional[str] = None
    project_name: str = "Untitled Project"
    project_description: Optional[str] = None
    conversation_history: Optional[List[Dict[str, Any]]] = []
    user_context: Optional[Dict[str, Any]] = None
    content_context: Optional[Dict[str, Any]] = None
    is_first_message: bool = False
    session_id: Optional[str] = None
    force_fingerprint_generation: bool = False

    def validate(self):
        # Ensure we have either query or user_message
        if not self.query and not self.user_message:
            raise ValueError("Either 'query' or 'user_message' is required")
        
        # Use user_message as query if query is not provided
        if not self.query and self.user_message:
            self.query = self.user_message
            
        # Ensure user_id is not empty
        if not self.user_id or self.user_id.strip() == "":
            raise ValueError("user_id is required and cannot be empty")
            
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

        # Validate required fields using the model's validate method
        try:
            request.validate()
        except ValueError as validation_error:
            print(f"[project_discovery_conversation] Validation error: {validation_error}")
            return ProjectDiscoveryResponse(
                response=f"Invalid request parameters: {validation_error}",
                status="error",
                session_id=request.session_id or "",
                user_message=request.query or request.user_message or ""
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

        # Additional validation already done above, no need to duplicate

        # Generate session ID if this is the first message
        session_id = request.session_id
        if request.is_first_message and not session_id:
            session_id = f"project_discovery_{request.user_id}_{int(time.time())}"
            print(f"[project_discovery_conversation] Generated new session ID: {session_id}")

        # Delegate to Orchestrator (single stable endpoint)
        start_time = time.time()
        orchestrated = await process_project_discovery_message(
            user_message=request.query or "",
            user_id=authenticated_user_id,
            project_id=request.project_id or (request.content_context.get('contentId') if request.content_context else ""),
            conversation_history=request.conversation_history or [],
            project_name=request.project_name,
            project_description=request.project_description,
            user_context=request.content_context or request.user_context or {},
            force_fingerprint_generation=request.force_fingerprint_generation or False,
        )
        processing_time_ms = int((time.time() - start_time) * 1000)

        resp_text = orchestrated.get('response') or orchestrated.get('chat_response', '') or "I'm here to help you explore your project. Could you tell me more about what you're working on?"
        suggestions = orchestrated.get('suggestions', [])
        metadata = orchestrated.get('metadata', {})
        metadata.update({
            'is_project_discovery': True,
            'processing_time_ms': processing_time_ms,
            'agent_type': 'project_discovery_orchestrator'
        })

        return ProjectDiscoveryResponse(
            response=resp_text,
            status='success',
            session_id=session_id or orchestrated.get('session_id', session_id or ""),
            user_message=request.query or request.user_message or "",
            suggestions=suggestions,
            metadata=metadata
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
