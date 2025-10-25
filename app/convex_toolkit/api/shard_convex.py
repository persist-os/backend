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
            path="api/vectorSearch/vectorSearchShards",
            method="POST",
            args={
                "userId": user_id, 
                "query": query, 
                "limit": limit,
                "minSimilarity": 0.35
            }
        )
        return unwrap_convex_response(raw_response, context="search_shards_for_inline_writing")
    except Exception as e:
        logger.error(f"❌ [SHARD_CONVEX] search_shards_for_inline_writing failed: {e}", exc_info=True)
        return ConvexResponse.error_response(f"search_shards_for_inline_writing failed: {str(e)}")