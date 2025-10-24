"""
Vector Search Convex Toolkit Integration

Follows optimized patterns from convex-optimized-queries-mutations.mdc and 
convex-performance-optimization.mdc for efficient vector search operations.
"""

from .base import call_convex_api
from typing import Union, List, Optional, Dict, Any
from app.convex_toolkit.models.base import ConvexResponse

# ==== OPTIMIZED GENERIC VECTOR SEARCH PATTERNS ====

async def query_vector_search_data(
    user_id: str, 
    operation: str, 
    table: str = "vector_embeddings",
    **kwargs
) -> Dict[str, Any]:
    """
    Generic vector search action following optimized patterns.
    
    NOTE: Changed from query to action to support ctx.runAction() calls
    
    Args:
        user_id: User ID for data isolation
        operation: Operation type (search, similarity, batch_search, etc.)
        table: Target table for vector operations
        **kwargs: Operation-specific parameters
    """
    # Changed from query to action endpoint since it calls ctx.runAction
    path = f"api/vectorSearch/action"
    response = await call_convex_api(
        path, 
        method="POST",
        args={
            "userId": user_id, 
            "operation": operation,
            "table": table,
            **kwargs
        }
    )
    return response

async def mutate_vector_search_data(
    operation: str,
    user_id: str,
    table: str = "vector_embeddings", 
    **kwargs
) -> Dict[str, Any]:
    """
    Generic vector search mutation following batch operation patterns.
    
    Args:
        operation: Operation type (create_embedding, batch_create, update_index, etc.)
        user_id: User ID for data isolation
        table: Target table for vector operations
        **kwargs: Operation-specific parameters
    """
    path = f"api/vectorSearch/mutate"
    response = await call_convex_api(
        path,
        method="POST", 
        args={
            "operation": operation,
            "userId": user_id,
            "table": table,
            **kwargs
        }
    )
    return response

# ==== CONVENIENCE FUNCTIONS WITH PROPER ERROR HANDLING ====

async def search_similar_content(
    user_id: str,
    query: str,
    content_types: List[str] = None,
    limit: int = 10,
    threshold: float = 0.7,
    use_index: str = "by_user_type_score",
    include_metadata: bool = True
) -> ConvexResponse:
    """
    Search for similar content using optimized vector search.
    
    Uses proper indexing and pagination for performance.
    """
    import logging
    logger = logging.getLogger(__name__)
    
    try:
        response = await query_vector_search_data(
            user_id=user_id,
            operation="similarity_search",
            query=query,
            contentTypes=content_types or ["note", "crystal", "conversation", "shard"],
            limit=min(limit, 50),  # Cap at 50 for performance
            threshold=threshold,
            useIndex=use_index,
            includeMetadata=include_metadata
        )
        
        # DEBUG: Log the raw Convex response
        logger.info(
            f"[VectorSearchConvex] RAW CONVEX RESPONSE - user: {user_id} | "
            f"Type: {type(response).__name__} | "
            f"Is dict: {isinstance(response, dict)} | "
            f"Keys: {list(response.keys()) if isinstance(response, dict) else 'N/A'} | "
            f"Success: {response.get('success') if isinstance(response, dict) else 'N/A'} | "
            f"Data type: {type(response.get('data')).__name__ if isinstance(response, dict) else 'N/A'} | "
            f"Full response: {str(response)[:300]}"
        )
        
        # Handle case where response might be a string or unexpected type
        if not isinstance(response, dict):
            return ConvexResponse.error_response(f"Unexpected response type: {type(response).__name__} - {str(response)}")
        
        if response.get("success"):
            data = response.get("data", [])
            
            # Check if data is actually a nested response with its own success/error
            if isinstance(data, dict) and "success" in data:
                # Nested response structure - unwrap it
                if data.get("success"):
                    actual_data = data.get("data", [])
                    logger.info(
                        f"[VectorSearchConvex] UNWRAPPED SUCCESS - user: {user_id} | "
                        f"Data type: {type(actual_data).__name__} | Count: {len(actual_data) if isinstance(actual_data, list) else 'N/A'}"
                    )
                    return ConvexResponse.success_response(actual_data)
                else:
                    # Nested response has an error
                    error_msg = data.get("error", "Unknown error from Convex")
                    logger.error(
                        f"[VectorSearchConvex] NESTED ERROR - user: {user_id} | Error: {error_msg}"
                    )
                    return ConvexResponse.error_response(error_msg)
            
            # Normal response structure
            logger.info(
                f"[VectorSearchConvex] SUCCESS PATH - user: {user_id} | "
                f"Data type: {type(data).__name__} | Data: {str(data)[:300]}"
            )
            return ConvexResponse.success_response(data)
        else:
            return ConvexResponse.error_response(response.get("error", "Search failed"))
            
    except Exception as e:
        return ConvexResponse.error_response(f"Vector search failed: {str(e)}")

async def batch_vector_search(
    user_id: str,
    queries: List[Dict[str, Any]],
    max_concurrent: int = 5
) -> ConvexResponse:
    """
    Perform batch vector searches with optimized concurrency.
    
    Follows batch operation patterns for efficiency.
    """
    try:
        # Limit batch size for performance
        if len(queries) > 20:
            queries = queries[:20]
        
        response = await query_vector_search_data(
            user_id=user_id,
            operation="batch_search",
            queries=queries,
            maxConcurrent=min(max_concurrent, 5),  # Cap concurrency
            useIndex="by_user_type_score"
        )
        
        if response.get("success"):
            batch_results = response.get("data", [])
            return ConvexResponse.success_response({
                "results": batch_results,
                "totalQueries": len(queries),
                "successfulQueries": len([r for r in batch_results if r.get("success", False)]),
                "failedQueries": len([r for r in batch_results if not r.get("success", False)])
            })
        else:
            return ConvexResponse.error_response(response.get("error", "Batch search failed"))
            
    except Exception as e:
        return ConvexResponse.error_response(f"Batch vector search failed: {str(e)}")

async def generate_embedding(
    text: str,
    content_id: str = None,
    content_type: str = None,
    user_id: str = None
) -> ConvexResponse:
    """
    Generate embedding with proper error handling and validation.
    """
    try:
        if not text or len(text.strip()) == 0:
            return ConvexResponse.error_response("Text cannot be empty")
        
        # Limit text length for performance
        if len(text) > 10000:
            text = text[:10000]
        
        response = await mutate_vector_search_data(
            operation="generate_embedding",
            user_id=user_id or "system",
            text=text,
            contentId=content_id,
            contentType=content_type
        )
        
        if response.get("success") and response.get("data"):
            return ConvexResponse.success_response({
                "embedding": response["data"],
                "contentId": content_id,
                "contentType": content_type,
                "textLength": len(text)
            })
        else:
            return ConvexResponse.error_response(response.get("error", "Embedding generation failed"))
            
    except Exception as e:
        return ConvexResponse.error_response(f"Embedding generation failed: {str(e)}")

async def batch_generate_embeddings(
    user_id: str,
    items: List[Dict[str, Any]],
    max_concurrent: int = 3
) -> ConvexResponse:
    """
    Generate embeddings in batches with performance optimization.
    
    Follows batch mutation patterns for efficiency.
    """
    try:
        # Limit batch size for memory management
        if len(items) > 10:
            items = items[:10]
        
        # Validate items
        valid_items = []
        for item in items:
            if item.get("text") and len(item["text"].strip()) > 0:
                # Limit text length
                item_copy = item.copy()
                if len(item_copy["text"]) > 10000:
                    item_copy["text"] = item_copy["text"][:10000]
                valid_items.append(item_copy)
        
        if not valid_items:
            return ConvexResponse.error_response("No valid items to process")
        
        response = await mutate_vector_search_data(
            operation="batch_generate_embeddings",
            user_id=user_id,
            items=valid_items,
            maxConcurrent=min(max_concurrent, 3)  # Conservative concurrency
        )
        
        if response.get("success"):
            results = response.get("data", [])
            successful_count = len([r for r in results if r.get("success", False)])
            
            return ConvexResponse.success_response({
                "results": results,
                "totalItems": len(valid_items),
                "successfulItems": successful_count,
                "failedItems": len(valid_items) - successful_count,
                "successRate": successful_count / len(valid_items) if valid_items else 0
            })
        else:
            return ConvexResponse.error_response(response.get("error", "Batch embedding generation failed"))
            
    except Exception as e:
        return ConvexResponse.error_response(f"Batch embedding generation failed: {str(e)}")

async def create_embedding_record(
    user_id: str,
    content_id: str,
    content_type: str,
    embedding: List[float],
    title: str,
    content: str,
    metadata: Dict[str, Any] = None
) -> ConvexResponse:
    """
    Create embedding record in database with optimized indexing.
    """
    try:
        response = await mutate_vector_search_data(
            operation="create_embedding_record",
            user_id=user_id,
            contentId=content_id,
            contentType=content_type,
            embedding=embedding,
            title=title,
            content=content,
            metadata=metadata or {},
            createdAt=None  # Let Convex set the timestamp
        )
        
        if response.get("success"):
            return ConvexResponse.success_response(response.get("data"))
        else:
            return ConvexResponse.error_response(response.get("error", "Failed to create embedding record"))
            
    except Exception as e:
        return ConvexResponse.error_response(f"Failed to create embedding record: {str(e)}")

async def search_with_context_grading(
    user_id: str,
    query: str,
    content_types: List[str] = None,
    limit: int = 10,
    threshold: float = 0.7
) -> ConvexResponse:
    """
    Perform vector search with integrated context grading.
    
    Combines search and grading for efficiency.
    """
    try:
        response = await query_vector_search_data(
            user_id=user_id,
            operation="search_with_grading",
            query=query,
            contentTypes=content_types or ["note", "crystal", "conversation"],
            limit=min(limit, 20),  # Conservative limit for grading
            threshold=threshold,
            useIndex="by_user_type_score"
        )
        
        if response.get("success"):
            data = response.get("data", {})
            return ConvexResponse.success_response({
                "searchResults": data.get("searchResults", []),
                "gradedResults": data.get("gradedResults", []),
                "gradingSummary": data.get("gradingSummary", {}),
                "metadata": {
                    "searchPerformed": True,
                    "gradingPerformed": True,
                    "processingTimeMs": data.get("processingTimeMs", 0)
                }
            })
        else:
            return ConvexResponse.error_response(response.get("error", "Search with grading failed"))
            
    except Exception as e:
        return ConvexResponse.error_response(f"Search with grading failed: {str(e)}")

async def get_user_embedding_stats(user_id: str) -> ConvexResponse:
    """
    Get user's embedding statistics with optimized query.
    """
    try:
        response = await query_vector_search_data(
            user_id=user_id,
            operation="get_stats",
            useIndex="by_user"
        )
        
        if response.get("success"):
            return ConvexResponse.success_response(response.get("data", {}))
        else:
            return ConvexResponse.error_response(response.get("error", "Failed to get embedding stats"))
            
    except Exception as e:
        return ConvexResponse.error_response(f"Failed to get embedding stats: {str(e)}")

async def delete_user_embeddings(
    user_id: str,
    content_type: str = None,
    content_ids: List[str] = None
) -> ConvexResponse:
    """
    Delete user embeddings with batch operations.
    """
    try:
        response = await mutate_vector_search_data(
            operation="batch_delete_embeddings",
            user_id=user_id,
            contentType=content_type,
            contentIds=content_ids or []
        )
        
        if response.get("success"):
            return ConvexResponse.success_response(response.get("data", {}))
        else:
            return ConvexResponse.error_response(response.get("error", "Failed to delete embeddings"))
            
    except Exception as e:
        return ConvexResponse.error_response(f"Failed to delete embeddings: {str(e)}")

# ==== HEALTH CHECK AND MONITORING ====

async def health_check() -> ConvexResponse:
    """
    Perform health check on vector search system.
    """
    try:
        response = await query_vector_search_data(
            user_id="system",
            operation="health_check"
        )
        
        if response.get("success"):
            return ConvexResponse.success_response(response.get("data", {}))
        else:
            return ConvexResponse.error_response(response.get("error", "Health check failed"))
            
    except Exception as e:
        return ConvexResponse.error_response(f"Health check failed: {str(e)}")