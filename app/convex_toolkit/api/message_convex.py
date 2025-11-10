"""
Message Convex API Toolkit

Python wrapper for Convex message operations, including semantic search.

✅ FOLLOWS CONVEX_SAVE_ABSOLUTE_LAW.md:
- ALL functions return ConvexResponse
- Use .success, .data, .error attributes (NEVER .get())
- Use call_convex_api() + unwrap_convex_response() pattern
"""

from typing import List, Dict, Any, Optional
from app.convex_toolkit.api.base import call_convex_api
from app.convex_toolkit.convex_response_handler import unwrap_convex_response
from app.convex_toolkit.models.base import ConvexResponse
from app.agents.shared_services.embedding_service import generate_text_embedding
import logging

logger = logging.getLogger(__name__)


async def semantic_search_messages(
    conversation_id: str,
    user_id: str,
    query_text: str,
    limit: Optional[int] = 10
) -> ConvexResponse[List[Dict[str, Any]]]:
    """
    Semantic search messages by natural language query.
    
    This function:
    1. Generates embedding using backend embedding service
    2. Calls Convex HTTP endpoint with pre-computed embedding
    3. Returns semantically similar messages
    
    ✅ SECURITY: Requires userId for conversation ownership validation
    ✅ EFFICIENT: Backend generates embedding (better rate limiting, retries)
    
    Args:
        conversation_id: Conversation ID to search within
        user_id: User ID (required for ownership validation)
        query_text: Natural language search query
        limit: Maximum number of results (default 10, max 50)
    
    Returns:
        ConvexResponse containing list of messages with similarity scores:
        [
            {
                "_id": "message_id",
                "role": "user" | "assistant",
                "content": "message content",
                "timestamp": 123456789,
                "sequence": 0,
                "similarity": 0.95
            },
            ...
        ]
    
    Example:
        >>> response = await semantic_search_messages(
        ...     conversation_id="conv_123",
        ...     user_id="user_456",
        ...     query_text="timeline discussions",
        ...     limit=5
        ... )
        >>> if response.success:
        ...     for msg in response.data:
        ...         print(f"{msg['similarity']:.2f}: {msg['content'][:50]}")
    """
    try:
        # Validate inputs
        if not query_text or not query_text.strip():
            logger.warning("[semantic_search_messages] Empty query text provided")
            return ConvexResponse(success=True, data=[])
        
        if not conversation_id or not user_id:
            logger.error("[semantic_search_messages] Missing required fields")
            return ConvexResponse(success=False, error="conversation_id and user_id are required")
        
        # Generate embedding using backend service
        logger.info(f"[semantic_search_messages] Generating embedding for query: {query_text[:50]}...")
        embedding_result = await generate_text_embedding(
            text=query_text.strip(),
            content_type="query"
        )
        
        if not embedding_result.success or not embedding_result.embedding:
            logger.error(f"[semantic_search_messages] Embedding generation failed: {embedding_result.error}")
            return ConvexResponse(
                success=False,
                error=f"Failed to generate embedding: {embedding_result.error}"
            )
        
        # Call Convex HTTP endpoint with pre-computed embedding
        logger.info(f"[semantic_search_messages] Searching {conversation_id} with {len(embedding_result.embedding)}d embedding")
        response = await call_convex_api(
            path="api/messages/semantic-search",
            method="POST",
            args={
                "conversationId": conversation_id,
                "userId": user_id,
                "queryEmbedding": embedding_result.embedding,
                "limit": limit
            }
        )
        
        # Unwrap and return response
        result = unwrap_convex_response(response, context="semantic_search_messages")
        
        if result.success:
            logger.info(f"[semantic_search_messages] Found {len(result.data)} relevant messages")
        else:
            logger.error(f"[semantic_search_messages] Search failed: {result.error}")
        
        return result
        
    except Exception as e:
        logger.error(f"[semantic_search_messages] Unexpected error: {e}", exc_info=True)
        return ConvexResponse(
            success=False,
            error=f"Semantic search failed: {str(e)}"
        )

