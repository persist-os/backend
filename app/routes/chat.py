from fastapi import APIRouter, Request, HTTPException, status
from pydantic import BaseModel
from typing import Optional, Dict, Any
from app.agents.chat_agent import chat_agent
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

def get_user_info(user_id: str) -> Optional[Dict[str, Any]]:
    """Helper function to fetch and format user info from Convex."""
    try:
        response = convex_toolkit.get_user_by_id(user_id)
        
        # Handle direct user object response (no wrapper)
        if isinstance(response, dict) and "email" in response:
            print(f"[get_user_info] Received direct user object")
            return response
            
        # Handle string response (JSON)
        if isinstance(response, str):
            try:
                parsed = json.loads(response)
                # Check for direct user object in parsed JSON
                if isinstance(parsed, dict) and "email" in parsed:
                    print(f"[get_user_info] Parsed user object from JSON")
                    return parsed
                # Check for wrapped response with success/data fields
                if parsed.get("success") and parsed.get("data"):
                    print(f"[get_user_info] Found user data in wrapped response")
                    return parsed["data"]
            except json.JSONDecodeError:
                print(f"[get_user_info] Failed to parse user info response: {response}")
                return None
        # Handle dict with success/data fields
        elif isinstance(response, dict):
            if response.get("success") and response.get("data"):
                print(f"[get_user_info] Found user data in dict response")
                return response["data"]
                
        print(f"[get_user_info] Unrecognized response format: {response}")
        return None
    except Exception as e:
        print(f"[get_user_info] Error fetching user info: {e}")
        return None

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

        # Get user info for first message
        user_info = None
        if request.is_first_message:
            user_info = get_user_info(request.user_id)
            if user_info:
                print(f"[chat_with_agent] Retrieved user info successfully")
            else:
                print(f"[chat_with_agent] Failed to retrieve user info")

        # Process the message using the chat agent
        result = chat_agent.process_message(
            input_text=request.query,
            user_id=request.user_id,
            user_info=json.dumps(user_info) if user_info else None,
            is_first_message=request.is_first_message,
            session_id=request.session_id
        )

        return result

    except Exception as e:
        print(f"[chat_with_agent] Error processing request: {e}")
        return {"response": "Something went wrong. Please try again later.", "error": str(e)}