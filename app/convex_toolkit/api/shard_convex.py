"""
Shard Convex API - Only Functions Backend Actually Uses

Based on actual usage patterns in the codebase.
Centralized functions eliminate need for parameter-specific ones.
"""

import logging
from typing import Union, List, Optional, Dict, Any
from .base import call_convex_api
from app.convex_toolkit.models.base import ConvexResponse
from app.convex_toolkit.convex_response_handler import unwrap_convex_response

logger = logging.getLogger(__name__)

# === CORE FUNCTIONS (ACTUALLY USED BY BACKEND) ===

async def get_shards(user_id: str, limit: int = 1000) -> ConvexResponse[List[Dict[str, Any]]]:
    """Get shards for a user - most commonly used function"""
    try:
        raw_response = await call_convex_api(
            path="api/shard/getByUser",
            method="POST",
            args={"userId": user_id, "limit": limit}
        )
        return unwrap_convex_response(raw_response, context="get_shards")
    except Exception as e:
        logger.error(f"❌ [SHARD_CONVEX] get_shards failed: {e}", exc_info=True)
        return ConvexResponse.error_response(f"get_shards failed: {str(e)}")

async def create_shard(shard_data: Dict[str, Any]) -> ConvexResponse[Any]:
    """Create a new shard"""
    try:
        args = {
            "operation": "create",
            "data": shard_data
        }
        raw_response = await call_convex_api(
            path="api/shard/mutate",
            method="POST",
            args=args
        )
        return unwrap_convex_response(raw_response, context="create_shard")
    except Exception as e:
        logger.error(f"❌ [SHARD_CONVEX] create_shard failed: {e}", exc_info=True)
        return ConvexResponse.error_response(f"create_shard failed: {str(e)}")

async def update_shard(shard_id: str, shard_data: Dict[str, Any]) -> ConvexResponse[Any]:
    """Update an existing shard"""
    try:
        args = {
            "operation": "update",
            "id": shard_id,
            "data": shard_data
        }
        raw_response = await call_convex_api(
            path="api/shard/mutate",
            method="POST",
            args=args
        )
        return unwrap_convex_response(raw_response, context="update_shard")
    except Exception as e:
        logger.error(f"❌ [SHARD_CONVEX] update_shard failed: {e}", exc_info=True)
        return ConvexResponse.error_response(f"update_shard failed: {str(e)}")

async def delete_shard(shard_id: str) -> ConvexResponse[Any]:
    """Delete a shard"""
    try:
        args = {
            "operation": "delete",
            "id": shard_id
        }
        raw_response = await call_convex_api(
            path="api/shard/mutate",
            method="POST",
            args=args
        )
        return unwrap_convex_response(raw_response, context="delete_shard")
    except Exception as e:
        logger.error(f"❌ [SHARD_CONVEX] delete_shard failed: {e}", exc_info=True)
        return ConvexResponse.error_response(f"delete_shard failed: {str(e)}")

async def batch_mutate_shards(operations: List[Dict[str, Any]]) -> ConvexResponse[Any]:
    """Batch shard operations for efficiency"""
    try:
        raw_response = await call_convex_api(
            path="api/shard/batch-mutate",
            method="POST",
            args={"operations": operations}
        )
        return unwrap_convex_response(raw_response, context="batch_mutate_shards")
    except Exception as e:
        logger.error(f"❌ [SHARD_CONVEX] batch_mutate_shards failed: {e}", exc_info=True)
        return ConvexResponse.error_response(f"batch_mutate_shards failed: {str(e)}")

async def get_unprocessed_shards(user_id: str, limit: int = 1000) -> ConvexResponse[List[Dict[str, Any]]]:
    """Get unprocessed shards for crystal formation"""
    try:
        raw_response = await call_convex_api(
            path="api/shard-lifecycle/unprocessed",
            method="POST",
            args={"userId": user_id, "limit": limit}
        )
        return unwrap_convex_response(raw_response, context="get_unprocessed_shards")
    except Exception as e:
        logger.error(f"❌ [SHARD_CONVEX] get_unprocessed_shards failed: {e}", exc_info=True)
        return ConvexResponse.error_response(f"get_unprocessed_shards failed: {str(e)}")

async def search_shards_for_inline_writing(user_id: str, query: str, limit: int = 10) -> ConvexResponse[List[Dict[str, Any]]]:
    """Search shards using vector search for inline writing context"""
    try:
        raw_response = await call_convex_api(
            path="api/vectorSearch/action",
            method="POST",
            args={
                "userId": user_id, 
                "operation": "similarity_search",
                "query": query, 
                "contentTypes": ["shard"],
                "limit": limit,
                "threshold": 0.35
            }
        )
        return unwrap_convex_response(raw_response, context="search_shards_for_inline_writing")
    except Exception as e:
        logger.error(f"❌ [SHARD_CONVEX] search_shards_for_inline_writing failed: {e}", exc_info=True)
        return ConvexResponse.error_response(f"search_shards_for_inline_writing failed: {str(e)}")

async def query_shard(user_id: str, use_index: Optional[str] = None, index_fields: Optional[Dict[str, Union[str, int, bool]]] = None, filters: Optional[Dict[str, Union[str, int, bool]]] = None, limit: Optional[int] = None, order_by: Optional[str] = None) -> ConvexResponse[List[Dict[str, Any]]]:
    """Query shards with flexible filtering and indexing options
    
    Args:
        user_id: User ID to query shards for
        use_index: Optional index to use for querying
        index_fields: Fields to match in the index
        filters: Additional filters to apply
        limit: Maximum number of results to return
        order_by: Sort order ('asc' or 'desc')
    """
    try:
        args = {
            "userId": user_id
        }
        
        if use_index is not None:
            args["useIndex"] = use_index
        if index_fields is not None:
            args["indexFields"] = index_fields
        if filters is not None:
            args["filters"] = filters
        if limit is not None:
            args["limit"] = limit
        if order_by is not None:
            args["orderBy"] = order_by
            
        raw_response = await call_convex_api(
            path="api/shard/query",
            method="POST",
            args=args
        )
        return unwrap_convex_response(raw_response, context="query_shard")
    except Exception as e:
        logger.error(f"❌ [SHARD_CONVEX] query_shard failed: {e}", exc_info=True)
        return ConvexResponse.error_response(f"query_shard failed: {str(e)}")