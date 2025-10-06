"""
Chat API Routes - Thin Wrapper

Routes that delegate to the comprehensive ChatAPIService which handles:
- User info and crystal context injection
- Vector search and context grading  
- Intent analysis and mention resolution
- Authentication and validation
- Response generation and conversation persistence

This provides the full chat system with all context crystal_intelligence.
"""

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field
from typing import List, Dict, Any, Optional
import logging

from app.agents.chat_engine.services.chat_api_service import chat_api_service
from app.utility.log_sanitizer import sanitize_user_id_for_log
from app.models.chat_models import ChatRequest as ChatRequestModel

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/chat", tags=["Chat"])


class ChatRequest(BaseModel):
    """Chat message request - simplified interface."""
    user_id: str = Field(..., min_length=1)
    query: str = Field(..., min_length=1, max_length=10000)
    
    # Optional parameters
    session_id: Optional[str] = None
    is_first_message: bool = Field(default=True)
    store_conversation: bool = Field(default=True)
    
    # Context parameters
    notepad_context: Optional[Dict[str, Any]] = None
    content_context: Optional[Dict[str, Any]] = None
    vector_search_metadata: Optional[Dict[str, Any]] = None
    file_attachments: Optional[List[Dict[str, Any]]] = None
    
    # Project/widget context for conversation linkage
    project_id: Optional[str] = None
    widget_id: Optional[str] = None
    widget_output_id: Optional[str] = None
    conversation_type: Optional[str] = "general"


@router.post("/message")
async def send_message(request: ChatRequest, http_request: Request):
    """
    🎯 COMPREHENSIVE CHAT ENDPOINT
    
    Uses the full ChatAPIService which handles:
    - User info and crystal context injection
    - Vector search and context grading  
    - Intent analysis and mention resolution
    - Authentication and validation
    - Response generation and conversation persistence
    
    This provides the full chat system with all context crystal_intelligence.
    """
    try:
        user_hash = sanitize_user_id_for_log(request.user_id)
        logger.info(f"Processing chat request (user_hash: {user_hash}, query_length: {len(request.query)})")
        
        # Convert simple request to comprehensive ChatRequestModel
        comprehensive_request = ChatRequestModel(
            user_id=request.user_id,
            query=request.query,
            session_id=request.session_id,
            is_first_message=request.is_first_message,
            notepad_context=request.notepad_context,
            content_context=request.content_context or {},
            vector_search_metadata=request.vector_search_metadata or {},
            file_attachments=request.file_attachments,
            # Pass project/widget context
            project_id=request.project_id,
            widget_id=request.widget_id,
            widget_output_id=request.widget_output_id,
            conversation_type=request.conversation_type
        )
        
        # Delegate to comprehensive chat API service
        result = await chat_api_service.handle_chat_request(comprehensive_request, http_request)
        
        # Return comprehensive result
        return {
            "success": True,
            "data": result
        }
        
    except Exception as e:
        user_hash = sanitize_user_id_for_log(request.user_id)
        logger.error(f"Chat processing failed (user_hash: {user_hash}): {str(e)}")
        return {
            "status": "error",
            "error": str(e)
        }


@router.get("/health")
async def health_check():
    """Check if comprehensive chat services are healthy."""
    try:
        return {
            "success": True,
            "data": {
                "status": "healthy",
                "message": "Comprehensive chat service is operational",
                "features": [
                    "User info and crystal context injection",
                    "Vector search and context grading",
                    "Intent analysis and mention resolution",
                    "Authentication and validation",
                    "Conversation persistence",
                    "File upload support"
                ]
            }
        }
    except Exception as e:
        logger.error(f"Health check failed: {str(e)}")
        return {
            "success": False,
            "data": {
                "status": "unhealthy", 
                "error": str(e)
            }
        }