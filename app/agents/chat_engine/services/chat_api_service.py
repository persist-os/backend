"""
Chat API Service

Handles HTTP-specific concerns for chat endpoints including authentication, 
validation, and request/response transformation.
Extracted from routes/chat.py to improve separation of concerns.
"""
import asyncio
from typing import Dict, Any, Union
from fastapi import Request, HTTPException, status
from app.models.chat_models import (
    ChatRequest, IntentAnalysisRequest, IntentAnalysisResponse, 
    GradeContextRequest, GradeContextResponse
)
from app.auth.auth_service import auth_service
from app.convex_toolkit.api.chat_convex import test_get_conversation_by_id
from app.agents.chat_engine.services.intent_analysis_service import intent_analysis_service
from app.agents.chat_engine.services.context_grading_service import context_grading_service
from app.agents.chat_engine.chat_utilities.chat_request_builder import ChatRequestBuilder
from app.agents.chat_engine.chat_orchestrator import ChatOrchestrator
from app.agents.persona_crystallization.crystal_dam.crystal_dam import add_chat_content


class ChatAPIService:
    """Service for handling chat API operations with HTTP concerns."""
    
    def __init__(self):
        self.intent_service = intent_analysis_service
        self.grading_service = context_grading_service
        self.request_builder = ChatRequestBuilder()
        self.chat_orchestrator = ChatOrchestrator()
    
    async def authenticate_and_authorize(self, http_request: Request, user_id: str) -> str:
        """
        Authenticate the request and verify user authorization.
        
        Args:
            http_request: The FastAPI request object
            user_id: The user ID from the request payload
            
        Returns:
            The authenticated user ID
            
        Raises:
            HTTPException: If authentication fails or user is not authorized
        """
        # Get the authenticated user ID from request state
        if hasattr(http_request.state, "user_id") and http_request.state.user_id:
            authenticated_user_id = http_request.state.user_id
        else:
            authenticated_user_id = await auth_service.authenticate_request(http_request)
        
        # Security check: Ensure authenticated user can only access their own data
        if authenticated_user_id != user_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You can only access your own data"
            )
        
        return authenticated_user_id
    
    async def handle_intent_analysis(self, request: IntentAnalysisRequest, http_request: Request) -> IntentAnalysisResponse:
        """
        Handle intent analysis request with authentication and validation.
        
        Args:
            request: The intent analysis request
            http_request: The FastAPI request object
            
        Returns:
            IntentAnalysisResponse
        """
        # Authenticate and authorize
        await self.authenticate_and_authorize(http_request, request.user_id)
        
        # Delegate to business logic service
        return await self.intent_service.analyze_query_intent(request)
    
    async def handle_context_grading(self, request: GradeContextRequest, http_request: Request) -> GradeContextResponse:
        """
        Handle context grading request with authentication and validation.
        
        Args:
            request: The context grading request
            http_request: The FastAPI request object
            
        Returns:
            GradeContextResponse
        """
        # Authenticate and authorize
        await self.authenticate_and_authorize(http_request, request.user_id)
        
        # Delegate to business logic service
        return await self.grading_service.grade_context_relevance(request)
    
    async def handle_chat_request(self, request: ChatRequest, http_request: Request) -> Dict[str, Any]:
        """
        Handle main chat request with authentication, validation, and processing.
        
        Args:
            request: The chat request
            http_request: The FastAPI request object
            
        Returns:
            Chat response dictionary
        """
        try:
            print(f"[ChatAPIService] Processing chat request from user_id={request.user_id}")
            
            # Build and validate the request using the modular approach
            built_request = await self.request_builder.build_chat_request(request, http_request)
            
            # Check if validation failed
            if isinstance(built_request, dict) and built_request.get("status") == "error":
                return built_request
            
            # Use the validated request
            request = built_request
            
            # Process the chat request using the orchestrator
            result = await self.chat_orchestrator.process_chat_request(request)
            
            # Format the conversation with both user message and assistant response
            conversation_text = f"""User: {request.query}

Assistant: {result.get('response')}"""
            
            # Add the complete conversation to the crystal dam (fire-and-forget to avoid blocking response)
            asyncio.create_task(add_chat_content(request.user_id, conversation_text, request.session_id))
            
            print(f"[ChatAPIService] Chat content queued for crystal dam (non-blocking)")
            
            print(f"[ChatAPIService] Chat processing completed successfully")
            return result

        except Exception as e:
            print(f"[ChatAPIService] Error processing request: {e}")
            import traceback
            traceback.print_exc()
            return {
                "response": "Something went wrong. Please try again later.", 
                "status": "error",
                "session_id": getattr(request, 'session_id', None),
                "error": str(e)
            }
    
    async def handle_test_conversation_loading(self, conversation_id: str, http_request: Request) -> Dict[str, Any]:
        """
        Handle test conversation loading request.
        
        Args:
            conversation_id: The conversation ID to test
            http_request: The FastAPI request object
            
        Returns:
            Test result dictionary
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


# Create singleton instance
chat_api_service = ChatAPIService()
