from fastapi import APIRouter
from pydantic import BaseModel
from typing import Optional
from app.agents.chat_agent import chat_agent
from app.convex_toolkit import ConvexToolkit
from app.utility import validate_required_fields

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
async def chat_with_agent(request: ChatRequest):
    try:
        print(f"[chat_with_agent] Received request from user_id={request.user_id}, session_id={request.session_id}")

        if not validate_required_fields(request.dict(), ['user_id', 'query']):
            return {"response": "Invalid request parameters", "status": "error"}

        # Validate session_id rules
        try:
            request.validate()
        except ValueError as e:
            return {"response": str(e), "status": "error"}

        # Get user info for first message
        user_info = None
        if request.is_first_message:
            try:
                user_info = convex_toolkit.get_creator_by_id(request.user_id)
                print(f"[chat_with_agent] Retrieved user info: {user_info}")
            except Exception as e:
                print(f"[chat_with_agent] Error fetching user info: {e}")

        # Process the message using the chat agent
        result = chat_agent.process_message(
            input_text=request.query,
            user_id=request.user_id,
            user_info=user_info,
            is_first_message=request.is_first_message,
            session_id=request.session_id
        )

        return result

    except Exception as e:
        print(f"[chat_with_agent] Error processing request: {e}")
        return {"response": "Something went wrong. Please try again later.", "error": str(e)}