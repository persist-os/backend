from .base import call_convex_api
from typing import Union, List, Optional, Dict, Any
from app.models.crystal_models import CrystalShard
from app.convex_toolkit.models.base import ConvexResponse
from app.convex_toolkit.convex_response_handler import unwrap_convex_response, unwrap_convex_list, StandardConvexResponse

# === SHARD OPERATIONS ===
# Mirror the HTTP endpoints exactly - no unnecessary abstraction

async def mutate_shard(operation: str, data: Optional[Dict] = None, shard_id: Optional[str] = None) -> ConvexResponse:
    """
    Single shard mutation function - mirrors /api/shard/mutate endpoint.
    
    Args:
        operation: "create", "update", or "delete"
        data: Shard data for create/update operations
        shard_id: Shard ID for update/delete operations
        
    Returns:
        ConvexResponse with result
    """
    args = {"operation": operation}
    if data:
        args["data"] = data
    if shard_id:
        args["id"] = shard_id
    
    response = await call_convex_api(
        path="api/shard/mutate",
        method="POST",
        args=args
    )
    
    return unwrap_convex_response(response, context="shard_mutation")

async def batch_mutate_shards(operations: List[Dict]) -> ConvexResponse:
    """
    Batch shard operations - mirrors /api/shard/batch-mutate endpoint.
    
    Args:
        operations: List of operation objects
        
    Returns:
        ConvexResponse with batch results
    """
    response = await call_convex_api(
        path="api/shard/batch-mutate",
        method="POST",
        args={"operations": operations}
    )
    
    return unwrap_convex_response(response, context="shard_batch_mutation")

# === QUERY FUNCTIONS ===
# Mirror HTTP endpoints exactly for consistent backend access

async def get_shards(user_id: str, limit: Optional[int] = None) -> StandardConvexResponse:
    """
    Get shards by user ID - mirrors /api/shard/getByUser endpoint.
    
    Args:
        user_id: User ID to query shards for
        limit: Optional limit on number of shards to return
        
    Returns:
        StandardConvexResponse with shard list
    """
    args = {"userId": user_id}
    if limit is not None:
        args["limit"] = limit
    
    response = await call_convex_api(
        path="api/shard/getByUser",
        method="POST",
        args=args
    )
    
    return unwrap_convex_response(response, context="get_shards")

async def get_shards_by_ids(user_id: str, shard_ids: List[str]) -> StandardConvexResponse:
    """
    Get shards by their IDs - mirrors /api/shard/getByIds endpoint.
    
    Args:
        user_id: User ID for ownership validation
        shard_ids: List of shard IDs to retrieve
        
    Returns:
        StandardConvexResponse with shard list
    """
    response = await call_convex_api(
        path="api/shard/getByIds",
        method="POST",
        args={"userId": user_id, "shardIds": shard_ids}
    )
    
    return unwrap_convex_response(response, context="get_shards_by_ids")

async def get_shards_by_widget_id(user_id: str, widget_id: str) -> StandardConvexResponse:
    """
    Get shards by widget ID - mirrors /api/shard/getByWidgetId endpoint.
    
    Args:
        user_id: User ID for ownership validation
        widget_id: Widget ID to query shards for
        
    Returns:
        StandardConvexResponse with shard list
    """
    response = await call_convex_api(
        path="api/shard/getByWidgetId",
        method="POST",
        args={"userId": user_id, "widgetId": widget_id}
    )
    
    return unwrap_convex_response(response, context="get_shards_by_widget_id")

async def get_shards_by_status(user_id: str, status: str, limit: Optional[int] = None) -> StandardConvexResponse:
    """
    Get shards by status - mirrors /api/shard/getByStatus endpoint.
    
    Args:
        user_id: User ID to query shards for
        status: Status to filter by (unprocessed, reserved, used_for_crystal, archived)
        limit: Optional limit on number of shards to return
        
    Returns:
        StandardConvexResponse with shard list
    """
    args = {"userId": user_id, "status": status}
    if limit is not None:
        args["limit"] = limit
    
    response = await call_convex_api(
        path="api/shard/getByStatus",
        method="POST",
        args=args
    )
    
    return unwrap_convex_response(response, context="get_shards_by_status")

async def get_unprocessed_shards_count(user_id: str) -> StandardConvexResponse:
    """
    Get count of unprocessed shards - mirrors /api/shard/getUnprocessedCount endpoint.
    
    Args:
        user_id: User ID to count shards for
        
    Returns:
        StandardConvexResponse with count (integer)
    """
    response = await call_convex_api(
        path="api/shard/getUnprocessedCount",
        method="POST",
        args={"userId": user_id}
    )
    
    return unwrap_convex_response(response, context="get_unprocessed_shards_count")

async def search_shards_for_inline_writing(
    user_id: str,
    dimensions: Optional[List[str]] = None,
    tags: Optional[List[str]] = None,
    keywords: Optional[List[str]] = None,
    min_confidence: Optional[str] = None,
    limit: int = 50
) -> List[Dict[str, Any]]:
    """
    Search shards for inline writing - mirrors /api/query/searchShardsForInlineWriting endpoint.
    
    Args:
        user_id: User ID
        dimensions: List of dimensions to filter by (e.g., ["career", "creativity"])
        tags: List of tags to filter by
        keywords: List of keywords to search in text fields
        min_confidence: Minimum confidence level ("low", "medium", "high")
        limit: Maximum number of results (default 50)
        
    Returns:
        List of matching shards (empty list on error)
    """
    args = {"userId": user_id}
    if dimensions:
        args["dimensions"] = dimensions
    if tags:
        args["tags"] = tags
    if keywords:
        args["keywords"] = keywords
    if min_confidence:
        args["minConfidence"] = min_confidence
    if limit:
        args["limit"] = limit
    
    try:
        response = await call_convex_api(
            path="api/query/searchShardsForInlineWriting",
            method="POST",
            args=args
        )
        
        # Use unwrap_convex_list to return list directly (not wrapped in response dict)
        return unwrap_convex_list(response, context="search_shards_inline_writing")
        
    except Exception as e:
        import logging
        logger = logging.getLogger(__name__)
        logger.error(f"Error searching shards for inline writing: {str(e)}", exc_info=True)
        return []

# === CONVENIENCE WRAPPER ===

async def save_shard_response(user_id: str, shard: CrystalShard) -> ConvexResponse[str]:
    """
    Convenience wrapper for saving a shard - uses mutate_shard internally.
    """
    shard_data = shard.to_convex_dict()
    shard_data["userId"] = user_id
    
    return await mutate_shard("create", data=shard_data)
