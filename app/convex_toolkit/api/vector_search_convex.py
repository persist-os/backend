"""
Vector Search Convex API - Only Functions Backend Actually Uses

Based on actual usage patterns in the codebase.
Centralized functions eliminate need for parameter-specific ones.
"""

import logging
from typing import Dict, Any, List, Optional
from .base import call_convex_api
from app.convex_toolkit.models.base import ConvexResponse
from app.convex_toolkit.convex_response_handler import unwrap_convex_response

logger = logging.getLogger(__name__)

# === CORE FUNCTIONS (ACTUALLY USED BY BACKEND) ===

async def similarity_search(
    user_id: str,
    query: str,
    content_types: Optional[List[str]] = None,
    limit: int = 10,
    threshold: float = 0.35,
    filters: Optional[Dict[str, Any]] = None
) -> ConvexResponse[List[Dict[str, Any]]]:
    """
    Perform similarity search across user's content.
    
    Args:
        user_id: User ID for filtering
        query: Search query text
        content_types: Content types to search (e.g. ["note", "message"])
        limit: Max results
        threshold: Minimum similarity score
        filters: Additional filters (e.g. {"conversationId": "conv_123"} for message search)
        
    Returns:
        ConvexResponse with list of search results
    """
    try:
        args = {
            "userId": user_id,
            "operation": "similarity_search",
            "query": query,
            "contentTypes": content_types or ["note", "cognitive_field", "conversation", "shard", "stardust"],
            "limit": limit,
            "threshold": threshold
        }
        
        # Add filters if provided (for message search by conversation)
        if filters:
            args["filters"] = filters
        
        raw_response = await call_convex_api(
            path="api/vectorSearch/action",
            method="POST",
            args=args
        )
        return unwrap_convex_response(raw_response, context="similarity_search")
    except Exception as e:
        logger.error(f"❌ [VECTOR_SEARCH_CONVEX] similarity_search failed: {e}", exc_info=True)
        return ConvexResponse.error_response(f"similarity_search failed: {str(e)}")

async def get_embeddings_by_content_ids(
    user_id: str,
    content_type: str,
    content_ids: List[str]
) -> ConvexResponse[List[Dict[str, Any]]]:
    """Get existing embeddings by content IDs"""
    try:
        raw_response = await call_convex_api(
            path="api/vectorSearch/action",
            method="POST",
            args={
                "userId": user_id,
                "operation": "get_by_content_ids",
                "contentType": content_type,
                "contentIds": content_ids
            }
        )
        return unwrap_convex_response(raw_response, context="get_embeddings_by_content_ids")
    except Exception as e:
        logger.error(f"❌ [VECTOR_SEARCH_CONVEX] get_embeddings_by_content_ids failed: {e}", exc_info=True)
        return ConvexResponse.error_response(f"get_embeddings_by_content_ids failed: {str(e)}")

async def store_embedding(
    user_id: str,
    content_id: str,
    content_type: str,
    title: str,
    content: str,
    embedding: List[float],
    metadata: Optional[Dict[str, Any]] = None
) -> ConvexResponse[Any]:
    """Store embedding in the database"""
    try:
        raw_response = await call_convex_api(
            path="api/vectorSearch/mutate",
            method="POST",
            args={
                "userId": user_id,
                "operation": "create_embedding_record",
                "contentId": content_id,
                "contentType": content_type,
                "title": title,
                "content": content,
                "embedding": embedding,
                "metadata": metadata or {}
            }
        )
        return unwrap_convex_response(raw_response, context="store_embedding")
    except Exception as e:
        logger.error(f"❌ [VECTOR_SEARCH_CONVEX] store_embedding failed: {e}", exc_info=True)
        return ConvexResponse.error_response(f"store_embedding failed: {str(e)}")

async def get_vector_search_data(
    operation: str,
    user_id: str,
    **kwargs
) -> ConvexResponse[Any]:
    """Generic vector search data operation"""
    try:
        payload = {
            "userId": user_id,
            "operation": operation,
            **kwargs
        }
        
        raw_response = await call_convex_api(
            path="api/vectorSearch/action",
            method="POST",
            args=payload
        )
        return unwrap_convex_response(raw_response, context=f"vector_search_{operation}")
    except Exception as e:
        logger.error(f"❌ [VECTOR_SEARCH_CONVEX] get_vector_search_data failed: {e}", exc_info=True)
        return ConvexResponse.error_response(f"get_vector_search_data failed: {str(e)}")

async def mutate_vector_search_data(
    operation: str,
    user_id: str,
    **kwargs
) -> ConvexResponse[Any]:
    """Generic vector search mutation operation"""
    try:
        payload = {
            "userId": user_id,
            "operation": operation,
            **kwargs
        }
        
        raw_response = await call_convex_api(
            path="api/vectorSearch/mutate",
            method="POST",
            args=payload
        )
        return unwrap_convex_response(raw_response, context=f"vector_search_mutate_{operation}")
    except Exception as e:
        logger.error(f"❌ [VECTOR_SEARCH_CONVEX] mutate_vector_search_data failed: {e}", exc_info=True)
        return ConvexResponse.error_response(f"mutate_vector_search_data failed: {str(e)}")

async def search_similar_content(
    user_id: str,
    query: str,
    content_types: Optional[List[str]] = None,
    limit: int = 10,
    threshold: float = 0.35,
    filters: Optional[Dict[str, Any]] = None
) -> ConvexResponse[List[Dict[str, Any]]]:
    """
    Search for similar content - alias for similarity_search.
    
    Args:
        user_id: User ID for filtering
        query: Search query text
        content_types: Content types to search (e.g. ["note", "message"])
        limit: Max results
        threshold: Minimum similarity score
        filters: Additional filters (e.g. {"conversationId": "conv_123"} for message search)
        
    Returns:
        ConvexResponse with list of search results
    """
    return await similarity_search(user_id, query, content_types, limit, threshold, filters)

async def search_with_context_grading(
    user_id: str,
    query: str,
    content_types: Optional[List[str]] = None,
    limit: int = 10,
    threshold: float = 0.35
) -> ConvexResponse[List[Dict[str, Any]]]:
    """Search with context grading - enhanced similarity search"""
    try:
        raw_response = await call_convex_api(
            path="api/vectorSearch/action",
            method="POST",
            args={
                "userId": user_id,
                "operation": "search_with_context_grading",
                "query": query,
                "contentTypes": content_types or ["note", "cognitive_field", "conversation", "shard", "stardust"],
                "limit": limit,
                "threshold": threshold
            }
        )
        return unwrap_convex_response(raw_response, context="search_with_context_grading")
    except Exception as e:
        logger.error(f"❌ [VECTOR_SEARCH_CONVEX] search_with_context_grading failed: {e}", exc_info=True)
        return ConvexResponse.error_response(f"search_with_context_grading failed: {str(e)}")

async def get_average_embedding(
    user_id: str,
    content_type: str,
    content_ids: List[str]
) -> ConvexResponse[List[float]]:
    """Get average embedding for content items (uses existing embeddings, no generation)"""
    try:
        raw_response = await call_convex_api(
            path="api/vectorSearch/getAverageEmbedding",
            method="POST",
            args={
                "userId": user_id,
                "contentType": content_type,
                "contentIds": content_ids
            }
        )
        return unwrap_convex_response(raw_response, context="get_average_embedding")
    except Exception as e:
        logger.error(f"❌ [VECTOR_SEARCH_CONVEX] get_average_embedding failed: {e}", exc_info=True)
        return ConvexResponse.error_response(f"get_average_embedding failed: {str(e)}")

async def search_by_embedding(
    user_id: str,
    embedding: List[float],
    content_types: Optional[List[str]] = None,
    limit: int = 10,
    threshold: float = 0.35
) -> ConvexResponse[List[Dict[str, Any]]]:
    """Search using pre-computed embedding (no generation, for attachment detection)"""
    try:
        raw_response = await call_convex_api(
            path="api/vectorSearch/searchByEmbedding",
            method="POST",
            args={
                "userId": user_id,
                "embedding": embedding,
                "contentTypes": content_types or ["cognitive_field"],
                "limit": limit,
                "threshold": threshold
            }
        )
        return unwrap_convex_response(raw_response, context="search_by_embedding")
    except Exception as e:
        logger.error(f"❌ [VECTOR_SEARCH_CONVEX] search_by_embedding failed: {e}", exc_info=True)
        return ConvexResponse.error_response(f"search_by_embedding failed: {str(e)}")

async def migrate_crystal_content_types() -> ConvexResponse[Dict[str, Any]]:
    """Migrate all existing 'crystal' content types to 'cognitive_field' for backwards compatibility"""
    try:
        raw_response = await call_convex_api(
            path="api/vectorSearch/migrateCrystalContentTypes",
            method="POST",
            args={}
        )
        return unwrap_convex_response(raw_response, context="migrate_crystal_content_types")
    except Exception as e:
        logger.error(f"❌ [VECTOR_SEARCH_CONVEX] migrate_crystal_content_types failed: {e}", exc_info=True)
        return ConvexResponse.error_response(f"migrate_crystal_content_types failed: {str(e)}")