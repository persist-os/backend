from fastapi import APIRouter, Request, HTTPException, status
from pydantic import BaseModel
from typing import Optional, Dict, Any
from app.agents.chat_engine import chat_agent
from app.agents.onboarding.runner import handle_onboarding_message
from app.convex_toolkit import ConvexToolkit
from app.utility import validate_required_fields
from app.auth.auth_service import auth_service
import json

# Apply authentication to all routes in this router
router = APIRouter()
convex_toolkit = ConvexToolkit()

class ChatRequest(BaseModel):
    user_id: str
    query: str
    is_first_message: bool = False
    session_id: Optional[str] = None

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

        # Check for special command to trigger onboarding
        if request.query.strip().lower() == "hey content persona":
            print(f"[chat_with_agent] Detected onboarding trigger, routing to onboarding agent")
            # Use onboarding agent for persona setup
            result = await handle_onboarding_message(
                user_id=request.user_id,
                message=request.query,
                session_id=request.session_id
            )
            # Ensure the response matches the expected format
            if isinstance(result, dict):
                result = {
                    "response": result.get("agent_response", ""),
                    "status": result.get("status", "success"),
                    "session_id": result.get("session_id", request.session_id or ""),
                    "metadata": result.get("metadata", {})
                }
            else:
                result = {
                    "response": str(result) if result else "Starting persona setup...",
                    "status": "success",
                    "session_id": request.session_id or "",
                    "metadata": {}
                }
        else:
            # Process the message using the chat agent
            # Note: Not passing user_info parameter, letting the chat_agent fetch it for first messages
            result = await chat_agent.process_message(
                input_text=request.query,
                user_id=request.user_id,
                is_first_message=request.is_first_message,
                session_id=request.session_id
            )
        
        # Log the session ID we're returning (especially important for first messages)
        if result.get("session_id") != request.session_id:
            print(f"[chat_with_agent] Session ID changed from {request.session_id} to {result.get('session_id')}")
        else:
            print(f"[chat_with_agent] Returning session_id: {result.get('session_id')}")
            
        return result

    except Exception as e:
        print(f"[chat_with_agent] Error processing request: {e}")
        return {"response": "Something went wrong. Please try again later.", "error": str(e)}