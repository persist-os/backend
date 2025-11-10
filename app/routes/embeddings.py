"""
Embedding Generation Routes

Handles embedding generation for notes, conversations, and other content.
All embedding generation goes through the backend EmbeddingService.
"""

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field
from typing import Optional, Dict, Any
import logging

from app.agents.shared_services.embedding_service import generate_content_embedding
from app.models.embedding_models import CONTENT_TYPES

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/embeddings", tags=["embeddings"])


class GenerateEmbeddingRequest(BaseModel):
    """Request to generate embedding for content."""
    user_id: str = Field(..., min_length=1, description="User ID")
    content_id: str = Field(..., min_length=1, description="Content ID (e.g., note ID, conversation ID)")
    content_type: str = Field(..., description="Type of content: 'note', 'conversation', 'crystal', 'shard', or 'message'")
    title: str = Field(..., description="Content title")
    content: str = Field(..., min_length=10, description="Content text to embed")
    metadata: Optional[Dict[str, Any]] = Field(None, description="Optional metadata")


@router.post("/generate")
async def generate_embedding(request: GenerateEmbeddingRequest):
    """
    Generate and store embedding for content.
    
    This endpoint is called by the frontend when notes or conversations are created
    to generate their vector embeddings for search.
    
    Flow: Frontend (Convex) → Next.js API → Backend (this endpoint) → EmbeddingService → Google API
    """
    logger.info(f"📨 [EMBEDDING ENDPOINT] Received request")
    logger.info(f"   🆔 Content ID: {request.content_id}")
    logger.info(f"   📦 Content Type: {request.content_type}")
    logger.info(f"   📄 Title Length: {len(request.title)} chars")
    logger.info(f"   📏 Content Length: {len(request.content)} chars")
    logger.info(f"   👤 User: {request.user_id[:8]}...")
    
    try:
        # Validate content type using SSOT constant
        if request.content_type not in CONTENT_TYPES:
            logger.error(f"❌ Invalid content type: {request.content_type}")
            valid_types = ", ".join(f"'{t}'" for t in CONTENT_TYPES)
            raise HTTPException(
                status_code=400, 
                detail=f"Invalid content_type: {request.content_type}. Must be one of: {valid_types}"
            )
        
        # Validate content length
        if len(request.content.strip()) < 10:
            logger.error(f"❌ Content too short: {len(request.content)} chars")
            raise HTTPException(
                status_code=400,
                detail="Content too short for embedding (minimum 10 characters)"
            )
        
        logger.info(f"✅ Validation passed, forwarding to embedding service...")
        
        # Generate and store embedding
        result = await generate_content_embedding(
            user_id=request.user_id,
            content_id=request.content_id,
            content_type=request.content_type,
            title=request.title,
            content=request.content,
            store_in_db=True,
            metadata=request.metadata
        )
        
        if result.success:
            logger.info(f"🎉 [EMBEDDING ENDPOINT] SUCCESS for {request.content_type}: {request.content_id}")
            logger.info(f"   📊 Dimension: {result.data.get('dimension') if result.data else 'N/A'}")
            return {
                "success": True,
                "content_id": request.content_id,
                "content_type": request.content_type,
                "embedding_dimension": result.data.get("dimension") if result.data else None
            }
        else:
            logger.error(f"❌ [EMBEDDING ENDPOINT] Failed to generate embedding: {result.error}")
            raise HTTPException(status_code=500, detail=result.error)
            
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"❌ [EMBEDDING ENDPOINT] Unexpected error: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Failed to generate embedding: {str(e)}")


@router.get("/health")
async def health_check():
    """Check if embedding service is healthy."""
    try:
        from app.agents.shared_services import embedding_service
        
        stats = embedding_service.get_stats()
        
        return {
            "success": True,
            "service": "embeddings",
            "status": "healthy",
            "stats": stats,
            "google_api_configured": bool(embedding_service.api_key)
        }
    except Exception as e:
        logger.error(f"Health check failed: {str(e)}")
        return {
            "success": False,
            "service": "embeddings",
            "status": "unhealthy",
            "error": str(e)
        }

