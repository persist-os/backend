"""
Crystal Convex API - Only Functions Backend Actually Uses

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

async def get_crystals(user_id: str, limit: int = 1000) -> ConvexResponse[List[Dict[str, Any]]]:
    """Get crystals for a user - most commonly used function"""
    try:
        raw_response = await call_convex_api(
            path="api/crystal/getByUser",
            method="POST",
            args={"userId": user_id, "limit": limit}
        )
        return unwrap_convex_response(raw_response, context="get_crystals")
    except Exception as e:
        logger.error(f"❌ [CRYSTAL_CONVEX] get_crystals failed: {e}", exc_info=True)
        return ConvexResponse.error_response(f"get_crystals failed: {str(e)}")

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
        logger.error(f"❌ [CRYSTAL_CONVEX] get_unprocessed_shards failed: {e}", exc_info=True)
        return ConvexResponse.error_response(f"get_unprocessed_shards failed: {str(e)}")

async def create_crystal(crystal_data: Dict[str, Any], shard_ids: List[str]) -> ConvexResponse[Any]:
    """Create a new crystal with the specified shards
    
    Args:
        crystal_data: Dictionary containing crystal data
        shard_ids: List of shard IDs that this crystal will consume (required)
    """
    try:
        args = {
            "operation": "create",
            "data": crystal_data,
            "shardIds": shard_ids
        }
            
        raw_response = await call_convex_api(
            path="api/crystal/mutate",
            method="POST",
            args=args
        )
        return unwrap_convex_response(raw_response, context="create_crystal")
    except Exception as e:
        logger.error(f"❌ [CRYSTAL_CONVEX] create_crystal failed: {e}", exc_info=True)
        return ConvexResponse.error_response(f"create_crystal failed: {str(e)}")

async def update_crystal(crystal_id: str, crystal_data: Dict[str, Any], add_shard_ids: Optional[List[str]] = None, remove_shard_ids: Optional[List[str]] = None) -> ConvexResponse[Any]:
    """Update an existing crystal with optional shard changes"""
    try:
        args = {
            "operation": "update",
            "id": crystal_id,
            "data": crystal_data
        }
        if add_shard_ids:
            args["addShardIds"] = add_shard_ids
        if remove_shard_ids:
            args["removeShardIds"] = remove_shard_ids
            
        raw_response = await call_convex_api(
            path="api/crystal/mutate",
            method="POST",
            args=args
        )
        return unwrap_convex_response(raw_response, context="update_crystal")
    except Exception as e:
        logger.error(f"❌ [CRYSTAL_CONVEX] update_crystal failed: {e}", exc_info=True)
        return ConvexResponse.error_response(f"update_crystal failed: {str(e)}")

async def delete_crystal(crystal_id: str, release_shards: bool = False) -> ConvexResponse[Any]:
    """Delete a crystal with optional shard release"""
    try:
        args = {
            "operation": "delete",
            "id": crystal_id,
            "releaseShards": release_shards
        }
            
        raw_response = await call_convex_api(
            path="api/crystal/mutate",
            method="POST",
            args=args
        )
        return unwrap_convex_response(raw_response, context="delete_crystal")
    except Exception as e:
        logger.error(f"❌ [CRYSTAL_CONVEX] delete_crystal failed: {e}", exc_info=True)
        return ConvexResponse.error_response(f"delete_crystal failed: {str(e)}")

async def get_batch_crystal_data(user_id: str, crystal_ids: List[str], include_shards: Optional[bool] = None, include_related: Optional[bool] = None) -> ConvexResponse[Any]:
    """Batch fetch crystals by IDs for context enrichment"""
    try:
        args = {
            "userId": user_id,
            "crystalIds": crystal_ids
        }
        if include_shards is not None:
            args["includeShards"] = include_shards
        if include_related is not None:
            args["includeRelated"] = include_related
            
        raw_response = await call_convex_api(
            path="api/crystal/getBatch",
            method="POST",
            args=args
        )
        return unwrap_convex_response(raw_response, context="get_batch_crystal_data")
    except Exception as e:
        logger.error(f"❌ [CRYSTAL_CONVEX] get_batch_crystal_data failed: {e}", exc_info=True)
        return ConvexResponse.error_response(f"get_batch_crystal_data failed: {str(e)}")
