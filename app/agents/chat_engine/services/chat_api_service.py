"""
Chat API Service

Handles HTTP-specific concerns for chat endpoints including authentication, 
validation, and request/response transformation.
Extracted from routes/chat.py to improve separation of concerns.
"""
import asyncio
import logging
from typing import Dict, Any, Union
from fastapi import Request, HTTPException, status

logger = logging.getLogger(__name__)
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
from app.utility.log_sanitizer import log_request_metadata, sanitize_user_id_for_log


class ChatAPIService:
    """Service for handling chat API operations with HTTP concerns."""
    
    def __init__(self):
        self.intent_service = intent_analysis_service
        self.grading_service = context_grading_service
        self.request_builder = ChatRequestBuilder()
        self.chat_orchestrator = ChatOrchestrator()
    
    # Identity normalization helper - single source of truth
    def get_user_id_str(self, input_obj: Any) -> str:
        """
        Extract a string user_id from various input types.
        Accepts a raw string, pydantic model (with attribute), or dict-like.
        Raises HTTP 400 if a valid string cannot be derived.
        """
        # Direct string
        if isinstance(input_obj, str) and input_obj.strip():
            return input_obj.strip()
        
        # Pydantic/BaseModel or any object with attribute access
        try:
            attr_user_id = getattr(input_obj, "user_id", None)
            if isinstance(attr_user_id, str) and attr_user_id.strip():
                return attr_user_id.strip()
        except Exception:
            pass
        
        # Dict-like payloads
        try:
            candidate = None
            if isinstance(input_obj, dict):
                for key in ("user_id", "userId", "id"):
                    if key in input_obj:
                        candidate = input_obj[key]
                        break
            if isinstance(candidate, str) and candidate.strip():
                return candidate.strip()
        except Exception:
            pass
        
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid user identity: expected non-empty string user_id"
        )
    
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
        # Normalize identity once and authenticate
        request.user_id = self.get_user_id_str(request)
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
        # Normalize identity once and authenticate
        request.user_id = self.get_user_id_str(request)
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
            # Normalize identity once and authenticate
            request.user_id = self.get_user_id_str(request)
            await self.authenticate_and_authorize(http_request, request.user_id)
            
            # Log sanitized request metadata
            log_entry = log_request_metadata(
                component="ChatAPIService",
                event="chat_request",
                user_id=request.user_id,
                has_session=bool(getattr(request, 'session_id', None)),
                query_length=len(request.query) if request.query else 0
            )
            print(log_entry)
            
            # Build and validate the request using the modular approach
            built_request = await self.request_builder.build_chat_request(request, http_request)
            
            # Check if validation failed
            if isinstance(built_request, dict) and built_request.get("status") == "error":
                return built_request
            
            # Use the validated request
            request = built_request
            
            # Process the chat request using the orchestrator
            result = await self.chat_orchestrator.process_chat_request(request)
            
            # Generate embedding for the conversation (fire-and-forget)
            try:
                from app.agents.shared_services.embedding_service import generate_content_embedding
                
                conversation_id = result.get('session_id') or request.session_id
                user_hash = sanitize_user_id_for_log(request.user_id)
                
                # Format the conversation for embedding generation
                conversation_text = f"""User: {request.query}

Assistant: {result.get('response')}"""
                
                logger.info(f"🚀 [CHAT SERVICE] Triggering embedding generation (user_hash: {user_hash})")
                logger.info(f"   💬 Conversation length: {len(conversation_text)} chars")
                
                asyncio.create_task(generate_content_embedding(
                    user_id=request.user_id,
                    content_id=conversation_id,  # Use raw Convex ID without prefix
                    content_type="conversation",
                    title=f"Conversation {conversation_id[:8]}" if conversation_id else "New Conversation",
                    content=conversation_text,
                    store_in_db=True
                ))
                logger.info(f"✅ [CHAT SERVICE] Successfully triggered embedding task (user_hash: {user_hash})")
            except Exception as embed_error:
                logger.warning(f"⚠️  [CHAT SERVICE] Failed to trigger embedding: {embed_error}")
                # Don't fail the request if embedding fails
            
            # Update project fingerprint if this is a project conversation (non-blocking)
            if request.project_id:
                try:
                    from app.services.fingerprint_updater import update_fingerprint_from_message
                    
                    logger.info(f"🔄 [CHAT SERVICE] Triggering fingerprint update for project {request.project_id}")
                    asyncio.create_task(update_fingerprint_from_message(
                        project_id=request.project_id,
                        message_text=request.query,
                        user_id=request.user_id
                    ))
                    logger.info(f"✅ [CHAT SERVICE] Successfully triggered fingerprint update")
                except Exception as fingerprint_error:
                    logger.warning(f"⚠️  [CHAT SERVICE] Failed to trigger fingerprint update: {fingerprint_error}")
                    # Don't fail the request if fingerprint update fails
            
            # Reduced logging noise; one success marker
            log_entry = log_request_metadata(
                component="ChatAPIService",
                event="chat_processed",
                user_id=request.user_id
            )
            print(log_entry)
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
    
    async def handle_chat_request_stream(self, request: ChatRequest, http_request: Request):
        """
        Handle streaming chat request with authentication, validation, and real-time response streaming.
        
        Args:
            request: The chat request
            http_request: The FastAPI request object
            
        Yields:
            SSE-formatted chunks: data: {json}\n\n
        """
        import json
        
        try:
            # Normalize identity once and authenticate
            request.user_id = self.get_user_id_str(request)
            await self.authenticate_and_authorize(http_request, request.user_id)
            
            # Log sanitized request metadata
            log_entry = log_request_metadata(
                component="ChatAPIService",
                event="chat_request_stream",
                user_id=request.user_id,
                has_session=bool(getattr(request, 'session_id', None)),
                query_length=len(request.query) if request.query else 0
            )
            print(log_entry)
            
            # Build and validate the request using the modular approach
            built_request = await self.request_builder.build_chat_request(request, http_request)
            
            # Check if validation failed
            if isinstance(built_request, dict) and built_request.get("status") == "error":
                error_data = json.dumps({"type": "error", "data": built_request.get("error", "Validation failed")})
                yield f"data: {error_data}\n\n"
                return
            
            # Use the validated request
            request = built_request
            
            # Stream the chat response using the orchestrator
            async for chunk in self.chat_orchestrator.process_chat_request_stream(request):
                yield chunk
            
            # Reduced logging noise; one success marker
            log_entry = log_request_metadata(
                component="ChatAPIService",
                event="chat_stream_processed",
                user_id=request.user_id
            )
            print(log_entry)

        except Exception as e:
            print(f"[ChatAPIService] Error processing streaming request: {e}")
            import traceback
            traceback.print_exc()
            error_data = json.dumps({"type": "error", "data": str(e)})
            yield f"data: {error_data}\n\n"
    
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
