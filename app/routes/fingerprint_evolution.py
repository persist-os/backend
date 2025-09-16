from fastapi import APIRouter, Request, HTTPException, status
from pydantic import BaseModel, Field
from typing import Optional, Dict, Any, List
from app.agents.fingerprint_evolution.runner import fingerprint_evolution_runner
from app.auth.auth_service import auth_service
import time
import uuid
import json

# Apply authentication to all routes in this router
router = APIRouter()

# === FINGERPRINT EVOLUTION MODELS ===

class FingerprintEvolutionRequest(BaseModel):
    user_id: str
    query: str
    is_first_message: bool = False
    session_id: Optional[str] = None
    content_context: Optional[Dict[str, Any]] = None
    project_name: str = ""
    project_description: Optional[str] = None
    current_fingerprint: Optional[Dict[str, Any]] = None

    def validate(self):
        if self.is_first_message and self.session_id is not None:
            raise ValueError("session_id must be None for first messages")
        if not self.is_first_message and self.session_id is None:
            raise ValueError("session_id is required for non-first messages")
        return True

class FingerprintEvolutionResponse(BaseModel):
    response: str
    status: str
    session_id: str
    user_message: str
    suggestions: List[str] = []
    metadata: Dict[str, Any] = {}

# === FINGERPRINT EVOLUTION ENDPOINT ===

@router.post("/fingerprint-evolution", response_model=FingerprintEvolutionResponse)
async def evolve_project_fingerprint(
    request: FingerprintEvolutionRequest,
    http_request: Request
):
    """
    Evolve project fingerprint based on conversation with project context.
    This is a specialized endpoint for project discovery sessions.
    """
    try:
        print(f"[evolve_project_fingerprint] Received request from user_id={request.user_id}, project={request.project_name}")
        
        # Log content context details
        if request.content_context:
            print(f"[evolve_project_fingerprint] 📋 PROJECT CONTEXT RECEIVED:")
            print(f"  - Platform: {request.content_context.get('platform')}")
            print(f"  - Content ID: {request.content_context.get('contentId')}")
            print(f"  - Title: {request.content_context.get('title')}")
            print(f"  - Has analysis: {bool(request.content_context.get('analysis'))}")
            print(f"  - Has additional context: {bool(request.content_context.get('additionalContext'))}")
            if request.content_context.get('additionalContext'):
                context_preview = request.content_context.get('additionalContext', '')[:200]
                print(f"  - Context preview: {context_preview}...")
        else:
            print(f"[evolve_project_fingerprint] ⚠️ No project context provided")

        # Validate required fields
        if not request.user_id or not request.query:
            return FingerprintEvolutionResponse(
                response="Invalid request parameters",
                status="error",
                session_id=request.session_id or "",
                user_message=request.query
            )
            
        # Get the authenticated user ID from request state
        if hasattr(http_request.state, "user_id") and http_request.state.user_id:
            authenticated_user_id = http_request.state.user_id
            print(f"[evolve_project_fingerprint] Using authenticated user_id: {authenticated_user_id}")
        else:
            print(f"[evolve_project_fingerprint] No authenticated user in request state, performing authentication")
            authenticated_user_id = await auth_service.authenticate_request(http_request)
            
        # Security check: Ensure authenticated user can only access their own data
        if authenticated_user_id != request.user_id:
            print(f"[evolve_project_fingerprint] Authentication mismatch: {authenticated_user_id} tried to access {request.user_id}'s data")
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You can only access your own project data"
            )

        # Validate session_id rules
        try:
            request.validate()
        except ValueError as e:
            return FingerprintEvolutionResponse(
                response=str(e),
                status="error",
                session_id=request.session_id or "",
                user_message=request.query
            )

        # Generate session ID if this is the first message
        session_id = request.session_id
        if request.is_first_message and not session_id:
            session_id = f"fingerprint_{request.user_id}_{int(time.time())}"
            print(f"[evolve_project_fingerprint] Generated new session ID: {session_id}")

        # Prepare conversation summary from the user query and context
        conversation_summary = {
            "segment_id": session_id,
            "message_count": 1,
            "summary": request.query,
            "user_query": request.query,
            "goal_clarity": "high" if request.content_context else "medium",
            "emotional_tone": "focused",
            "key_insights": [
                {
                    "insight_type": "user_query",
                    "content": request.query,
                    "confidence": 0.9
                }
            ],
            "working_style_hints": [],
            "collaboration_preferences": [],
            "time_preferences": [],
            "complexity_indicators": [],
            "next_questions": []
        }

        # Add context-based insights if we have project context
        if request.content_context:
            conversation_summary["context_provided"] = True
            conversation_summary["project_context"] = request.content_context
            
            # Extract insights from project context
            if request.content_context.get('additionalContext'):
                conversation_summary["key_insights"].append({
                    "insight_type": "project_context",
                    "content": f"Project context available: {request.content_context.get('title', 'Unknown project')}",
                    "confidence": 1.0
                })

        print(f"[evolve_project_fingerprint] Prepared conversation summary with {len(conversation_summary['key_insights'])} insights")

        # Call the fingerprint evolution runner
        start_time = time.time()
        
        evolution_result = await fingerprint_evolution_runner.evolve_fingerprint(
            conversation_summary=conversation_summary,
            current_fingerprint=request.current_fingerprint,
            project_name=request.project_name or request.content_context.get('title', 'Unnamed Project'),
            project_description=request.project_description
        )
        
        processing_time_ms = int((time.time() - start_time) * 1000)
        
        print(f"[evolve_project_fingerprint] Evolution completed in {processing_time_ms}ms")
        print(f"[evolve_project_fingerprint] Success: {evolution_result.get('success', False)}")

        if evolution_result.get('success'):
            evolution_data = evolution_result.get('evolution', {})
            decision = evolution_data.get('decision', {})
            
            # Generate response based on evolution
            response_parts = []
            
            # Add learning captured
            if evolution_data.get('learning_captured'):
                response_parts.append(f"**Project Insights:** {evolution_data['learning_captured']}")
            
            # Add reasoning
            if evolution_data.get('reasoning'):
                response_parts.append(f"**Understanding:** {evolution_data['reasoning']}")
            
            # Add decision reasoning
            if decision.get('reasoning'):
                response_parts.append(f"**Next Steps:** {decision['reasoning']}")
            
            response_text = "\n\n".join(response_parts) if response_parts else "I'm analyzing your project context to better understand your goals and working style."
            
            # Generate suggestions from next focus areas
            suggestions = decision.get('next_focus', [])[:3]  # Limit to 3 suggestions
            
            return FingerprintEvolutionResponse(
                response=response_text,
                status="success",
                session_id=session_id,
                user_message=request.query,
                suggestions=suggestions,
                metadata={
                    "is_fingerprint_evolution": True,
                    "processing_time_ms": processing_time_ms,
                    "confidence_score": evolution_data.get('confidence_score', 0.5),
                    "should_continue": decision.get('should_continue', True),
                    "missing_areas": decision.get('missing_areas', []),
                    "evolution_trigger": evolution_data.get('evolution_trigger', 'user_query'),
                    "project_name": request.project_name or request.content_context.get('title', 'Unnamed Project')
                }
            )
        else:
            # Handle evolution failure
            error_message = evolution_result.get('error', 'Unknown error occurred during fingerprint evolution')
            print(f"[evolve_project_fingerprint] Evolution failed: {error_message}")
            
            return FingerprintEvolutionResponse(
                response="I'm still learning about your project. Could you tell me more about what you're working on and what you'd like to achieve?",
                status="error", 
                session_id=session_id,
                user_message=request.query,
                suggestions=[
                    "What is the main goal of this project?",
                    "What challenges are you currently facing?",
                    "How do you prefer to work on projects like this?"
                ],
                metadata={
                    "is_fingerprint_evolution": True,
                    "processing_time_ms": processing_time_ms,
                    "error": error_message
                }
            )

    except Exception as e:
        print(f"[evolve_project_fingerprint] Error processing request: {str(e)}")
        import traceback
        traceback.print_exc()
        
        return FingerprintEvolutionResponse(
            response="I encountered an issue while analyzing your project. Let's try a different approach - could you tell me what you're working on?",
            status="error",
            session_id=request.session_id or f"error_{int(time.time())}",
            user_message=request.query,
            suggestions=[
                "What is this project about?",
                "What are you trying to accomplish?",
                "What would success look like for you?"
            ],
            metadata={
                "is_fingerprint_evolution": True,
                "error": str(e)
            }
        )
