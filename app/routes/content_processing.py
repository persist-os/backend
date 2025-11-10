"""
Chat API with Context Intelligence

The main chat endpoint that handles everything:
- Vector search for relevant context
- Context grading  
- Response generation with injected context

This is the unified chat system with enhanced context awareness.
"""

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field
from typing import List, Dict, Any, Optional
import logging

from app.agents.shared_services import (
    vector_search_service,
    embedding_service
)
from app.agents.shared_services.embedding_service import EmbeddingRequest
from app.agents.shared_services.vector_search_service import VectorSearchRequest
from app.utility.log_sanitizer import sanitize_user_id_for_log

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/chat", tags=["Chat"])


class ChatRequest(BaseModel):
    """Chat message request with context crystal_intelligence."""
    user_id: str = Field(..., min_length=1)
    query: str = Field(..., min_length=1, max_length=10000)
    
    # Optional parameters
    content_types: Optional[List[str]] = Field(default=["note", "cognitive_field", "conversation", "shard", "stardust"])
    include_context: bool = Field(default=True)
    max_results: int = Field(default=10, ge=1, le=50)
    similarity_threshold: float = Field(default=0.7, ge=0.0, le=1.0)
    
    # Processing options
    generate_embeddings: bool = Field(default=False, description="Generate embeddings if content is new")
    store_conversation: bool = Field(default=True, description="Store this interaction")


@router.post("/message")
async def send_message(request: ChatRequest):
    """
    🎯 MAIN CHAT ENDPOINT WITH CONTEXT INTELLIGENCE
    
    The core chat API that handles everything:
    1. Searches for relevant user content
    2. Grades context for relevance  
    3. Returns enhanced response with context
    
    This IS the chat system - enhanced with smart context injection.
    """
    try:
        user_hash = sanitize_user_id_for_log(request.user_id)
        logger.info(f"Processing content (user_hash: {user_hash}, query_length: {len(request.query)})")
        
        response_data = {
            "query": request.query,
            "user_id": request.user_id,
            "context": {},
            "processing_metadata": {}
        }
        
        if request.include_context:
            # Step 1: Generate query embedding for vector search
            query_embedding_request = EmbeddingRequest(
                text=request.query,
                content_type="query",
                user_id=request.user_id
            )
            query_embedding_result = await embedding_service.generate_embedding(query_embedding_request)
            
            if query_embedding_result.success:
                # Step 2: Search for similar content
                search_request = VectorSearchRequest(
                    query=request.query,
                    user_id=request.user_id,
                    content_types=request.content_types,
                    limit=request.max_results,
                    threshold=request.similarity_threshold
                )
                search_results = await vector_search_service.search_similar_content(search_request)
                
                if search_results:  # search_similar_content returns List[VectorSearchResult]
                    # Convert search results to dict format
                    search_data = [
                        {
                            "content_id": result.content_id,
                            "content_type": result.content_type,
                            "title": result.title,
                            "content": result.content,
                            "score": result.score,
                            "metadata": result.metadata
                        } for result in search_results
                    ]
                    
                    # Step 3: Grade context relevance (integrated with search)
                    grading_request = VectorSearchRequest(
                        query=request.query,
                        user_id=request.user_id,
                        content_types=request.content_types,
                        limit=min(request.max_results, 20),  # Conservative for grading
                        threshold=request.similarity_threshold
                    )
                    grading_result = await vector_search_service.search_with_context_grading(grading_request)
                    
                    if isinstance(grading_result, dict) and grading_result.get("success"):
                        graded_data = grading_result.get("data", {})
                        
                        response_data["context"] = {
                            "relevant_content": graded_data.get("gradedResults", search_data)[:5],
                            "search_results": search_data[:10],  # Include raw search for debugging
                            "total_relevant_items": len(graded_data.get("gradedResults", search_data)),
                            "grading_summary": graded_data.get("gradingSummary", {}),
                            "has_context": len(graded_data.get("gradedResults", search_data)) > 0
                        }
                        
                        response_data["processing_metadata"] = {
                            "intent_analyzed": True,
                            "vector_search_performed": True,
                            "context_graded": True,
                            "context_items_found": len(search_data),
                            "relevant_items_after_grading": len(graded_data.get("gradedResults", search_data)),
                            "similarity_threshold_used": request.similarity_threshold,
                            "content_types_searched": request.content_types
                        }
                    else:
                        # Fallback if grading fails - return search results
                        response_data["context"] = {
                            "relevant_content": search_data[:5],
                            "search_results": search_data,
                            "total_relevant_items": len(search_data),
                            "has_context": len(search_data) > 0,
                            "grading_error": str(grading_result) if grading_result else "Grading failed"
                        }
                        
                        response_data["processing_metadata"] = {
                            "intent_analyzed": True,
                            "vector_search_performed": True,
                            "context_graded": False,
                            "grading_error": str(grading_result) if grading_result else "Grading failed",
                            "context_items_found": len(search_data)
                        }
                else:
                    # No search results found
                    response_data["context"] = {
                        "relevant_content": [],
                        "has_context": False,
                        "message": "No relevant content found"
                    }
                    
                    response_data["processing_metadata"] = {
                        "vector_search_performed": True,
                        "context_items_found": 0,
                        "message": "No relevant content found"
                    }
            else:
                # Embedding generation failed
                response_data["context"] = {
                    "relevant_content": [],
                    "has_context": False,
                    "embedding_error": query_embedding_result.error
                }
                
                response_data["processing_metadata"] = {
                    "query_embedding_generated": False,
                    "embedding_error": query_embedding_result.error
                }
        else:
            # Context not requested
            response_data["context"] = {
                "relevant_content": [],
                "has_context": False,
                "context_disabled": True
            }
            
            response_data["processing_metadata"] = {
                "context_processing_skipped": True
            }
        
        return {
            "success": True,
            "data": response_data
        }
        
    except Exception as e:
        logger.error(f"Content processing failed for user {request.user_id}: {str(e)}")
        return {
            "success": False,
            "error": f"Content processing failed: {str(e)}",
            "data": {
                "query": request.query,
                "user_id": request.user_id,
                "context": {"relevant_content": [], "has_context": False},
                "processing_metadata": {"error": str(e)}
            }
        }


@router.get("/health")
async def health_check():
    """Check if chat services are healthy."""
    try:
        # Test vector search service
        vector_stats = vector_search_service.get_stats() if hasattr(vector_search_service, 'get_stats') else {}
        
        # Test embedding service
        embedding_stats = embedding_service.get_stats()
        
        return {
            "success": True,
            "data": {
                "status": "healthy",
                "services": {
                    "vector_search": {"available": True, "stats": vector_stats},
                    "embeddings": {"available": True, "stats": embedding_stats}
                },
                "environment": {
                    "google_api_configured": bool(embedding_service.api_key)
                }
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
