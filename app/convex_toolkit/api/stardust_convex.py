"""
Stardust Convex Toolkit

Toolkit functions for accessing stardust via Convex HTTP API.
Stardust are detected via code-based analysis and stored in dedicated stardust table.

🌟 STARDUST SYSTEM:
- Parallel species to crystals ("What You Do" vs "Who You Are")
- Code-based detection (zero LLM cost)
- Flows through crystal dam alongside shards
- Evolves into star organisms (projects)

Follows standard toolkit pattern:
- Uses base.call_convex_api() for HTTP calls
- Returns properly unwrapped responses via convex_response_handler
- Type-safe operations
"""

import logging
from typing import List, Optional, Dict, Any
from .base import call_convex_api
from app.convex_toolkit.convex_response_handler import (
    ConvexResponseHandler,
    StandardConvexResponse,
    unwrap_convex_response,
    unwrap_convex_list
)
from app.models.stardust_models import StardustCreate, Stardust, StardustUpdate


logger = logging.getLogger(__name__)


async def get_stardust(
    user_id: str,
    min_confidence: Optional[float] = None,
    include_promoted: bool = False,
    limit: Optional[int] = None
) -> StandardConvexResponse[List[Dict[str, Any]]]:
    """
    List all stardust for a user.
    
    Args:
        user_id: User ID
        min_confidence: Optional minimum confidence threshold (0-1)
        include_promoted: Whether to include already-promoted stardust
        limit: Optional maximum number of stardust to return
    
    Returns:
        StandardConvexResponse with stardust data
    """
    try:
        path = "api/stardust/list"
        
        args = {
            "userId": user_id,
            "includePromoted": include_promoted,
        }
        
        if min_confidence is not None:
            args["minConfidence"] = min_confidence
        
        if limit is not None:
            args["limit"] = limit
        
        response = await call_convex_api(path, method="POST", args=args)
        return unwrap_convex_response(response, context="get_stardust")
    except Exception as e:
        logger.error(f"❌ [STARDUST_CONVEX] get_stardust failed: {e}", exc_info=True)
        return StandardConvexResponse(success=False, error=f"get_stardust failed: {str(e)}")


async def get_stardust_by_id(
    stardust_id: str
) -> Dict[str, Any]:
    """
    Get a specific stardust by ID.
    
    Args:
        stardust_id: Convex stardust ID
    
    Returns:
        Dict with structure: {"success": bool, "data": Dict, "error": Optional[str]}
    """
    path = "api/stardust/get"
    
    response = await call_convex_api(path, method="POST", args={"stardustId": stardust_id})
    unwrapped = ConvexResponseHandler.unwrap_convex_response(response, context="get_stardust")
    
    if unwrapped.success:
        return {"success": True, "data": unwrapped.data}
    else:
        return {"success": False, "error": unwrapped.error or "Failed to get stardust"}


async def get_stardust_ready_for_promotion(
    user_id: str,
    confidence_threshold: float
) -> Dict[str, Any]:
    """
    Get stardust ready for promotion (above threshold).
    
    Args:
        user_id: User ID
        confidence_threshold: Minimum confidence for promotion
    
    Returns:
        Dict with structure: {"success": bool, "data": List[Dict], "error": Optional[str]}
    """
    path = "api/stardust/readyForPromotion"
    
    args = {
        "userId": user_id,
        "confidenceThreshold": confidence_threshold,
    }
    
    response = await call_convex_api(path, method="POST", args=args)
    unwrapped = ConvexResponseHandler.unwrap_convex_response(response, context="get_stardust_ready_for_promotion")
    
    if unwrapped.success:
        return {"success": True, "data": unwrapped.data}
    else:
        return {"success": False, "error": unwrapped.error or "Failed to get stardust ready for promotion"}


async def get_stardust_statistics(
    user_id: str
) -> Dict[str, Any]:
    """
    Get stardust statistics for a user.
    
    Args:
        user_id: User ID
    
    Returns:
        Dict with structure: {"success": bool, "data": Dict, "error": Optional[str]}
    """
    path = "api/stardust/statistics"
    
    response = await call_convex_api(path, method="POST", args={"userId": user_id})
    unwrapped = ConvexResponseHandler.unwrap_convex_response(response, context="get_stardust_statistics")
    
    if unwrapped.success:
        return {"success": True, "data": unwrapped.data}
    else:
        return {"success": False, "error": unwrapped.error or "Failed to get stardust statistics"}


async def create_stardust(
    user_id: str,
    stardust_data: StardustCreate
) -> Dict[str, Any]:
    """
    Create a new stardust using typed model.
    
    Args:
        user_id: User ID
        stardust_data: StardustCreate model with all required fields
    
    Returns:
        Dict with structure: {"success": bool, "data": {"stardustId": str}, "error": Optional[str]}
    """
    path = "api/stardust/create"
    
    # Convert model to dict for API call
    args = stardust_data.model_dump(by_alias=True, exclude_none=True)
    
    response = await call_convex_api(path, method="POST", args=args)
    unwrapped = ConvexResponseHandler.unwrap_convex_response(response, context="create_stardust")
    
    if unwrapped.success:
        return {"success": True, "data": unwrapped.data}
    else:
        return {"success": False, "error": unwrapped.error or "Failed to create stardust"}


async def save_stardust_batch(
    user_id: str,
    stardust_list: List[StardustCreate]
) -> Dict[str, Any]:
    """
    Batch create multiple stardust using typed models.
    
    Args:
        user_id: User ID
        stardust_list: List of StardustCreate models
    
    Returns:
        Dict with structure: {"success": bool, "saved_count": int, "stardust_ids": List[str], "error": Optional[str]}
    """
    if not stardust_list:
        return {"success": True, "saved_count": 0, "stardust_ids": []}
    
    path = "api/stardust/batchCreate"
    
    # Convert models to dicts for API call
    stardust_with_user = [
        stardust.model_dump(by_alias=True, exclude_none=True)
        for stardust in stardust_list
    ]
    
    args = {"stardustList": stardust_with_user}
    
    response = await call_convex_api(path, method="POST", args=args)
    unwrapped = ConvexResponseHandler.unwrap_convex_response(response, context="save_stardust_batch")
    
    if unwrapped.success:
        stardust_ids = unwrapped.data if isinstance(unwrapped.data, list) else []
        return {
            "success": True,
            "saved_count": len(stardust_ids),
            "stardust_ids": stardust_ids
        }
    else:
        return {
            "success": False,
            "saved_count": 0,
            "error": unwrapped.error or "Failed to batch create stardust"
        }


async def batch_update_stardust(
    updates: List[Dict[str, Any]]
) -> Dict[str, Any]:
    """
    Batch update multiple stardust.
    
    Args:
        updates: List of update objects with structure: [{"id": str, "data": Dict}]
    
    Returns:
        Dict with structure: {"success": bool, "data": List[str], "error": Optional[str]}
    """
    if not updates:
        return {"success": True, "data": []}
    
    path = "api/stardust/batchUpdate"
    
    args = {"updates": updates}
    
    response = await call_convex_api(path, method="POST", args=args)
    unwrapped = ConvexResponseHandler.unwrap_convex_response(response, context="batch_update_stardust")
    
    if unwrapped.success:
        return {"success": True, "data": unwrapped.data}
    else:
        return {"success": False, "error": unwrapped.error or "Failed to batch update stardust"}


async def update_stardust(
    stardust_id: str,
    updates: StardustUpdate
) -> Dict[str, Any]:
    """
    Update a stardust using typed model.
    
    Args:
        stardust_id: Convex stardust ID
        updates: StardustUpdate model with fields to update
    
    Returns:
        Dict with structure: {"success": bool, "data": {"stardustId": str}, "error": Optional[str]}
    """
    path = "api/stardust/update"
    
    # Convert model to dict for API call
    update_dict = updates.model_dump(by_alias=False, exclude_none=True)
    
    args = {
        "stardustId": stardust_id,
        "updates": update_dict,
    }
    
    response = await call_convex_api(path, method="POST", args=args)
    unwrapped = ConvexResponseHandler.unwrap_convex_response(response, context="update_stardust")
    
    if unwrapped.success:
        return {"success": True, "data": unwrapped.data}
    else:
        return {"success": False, "error": unwrapped.error or "Failed to update stardust"}


async def promote_stardust(
    stardust_id: str,
    project_id: str,
    confidence_at_promotion: float
) -> Dict[str, Any]:
    """
    Mark a stardust as promoted to project (star organism).
    
    Args:
        stardust_id: Convex stardust ID
        project_id: Convex project ID
        confidence_at_promotion: Confidence score at promotion
    
    Returns:
        Dict with structure: {"success": bool, "data": {"stardustId": str}, "error": Optional[str]}
    """
    path = "api/stardust/promote"
    
    args = {
        "stardustId": stardust_id,
        "projectId": project_id,
        "confidenceAtPromotion": confidence_at_promotion,
    }
    
    response = await call_convex_api(path, method="POST", args=args)
    unwrapped = ConvexResponseHandler.unwrap_convex_response(response, context="promote_stardust")
    
    if unwrapped.success:
        return {"success": True, "data": unwrapped.data}
    else:
        return {"success": False, "error": unwrapped.error or "Failed to promote stardust"}


async def delete_stardust(
    stardust_id: str
) -> Dict[str, Any]:
    """
    Delete a stardust.
    
    Args:
        stardust_id: Convex stardust ID
    
    Returns:
        Dict with structure: {"success": bool, "error": Optional[str]}
    """
    path = "api/stardust/delete"
    
    response = await call_convex_api(path, method="POST", args={"stardustId": stardust_id})
    unwrapped = ConvexResponseHandler.unwrap_convex_response(response, context="delete_stardust")
    
    if unwrapped.success:
        return {"success": True}
    else:
        return {"success": False, "error": unwrapped.error or "Failed to delete stardust"}


async def batch_delete_stardust(
    stardust_ids: List[str]
) -> Dict[str, Any]:
    """
    Batch delete multiple stardust.
    
    Args:
        stardust_ids: List of Convex stardust IDs
    
    Returns:
        Dict with structure: {"success": bool, "data": Dict, "error": Optional[str]}
    """
    path = "api/stardust/batchDelete"
    
    args = {"stardustIds": stardust_ids}
    
    response = await call_convex_api(path, method="POST", args=args)
    unwrapped = ConvexResponseHandler.unwrap_convex_response(response, context="batch_delete_stardust")
    
    if unwrapped.success:
        return {"success": True, "data": unwrapped.data}
    else:
        return {"success": False, "error": unwrapped.error or "Failed to batch delete stardust"}


async def evolve_stardust_lifecycle(
    stardust_id: str,
    new_stage: str,
    health_delta: Optional[float] = None,
    energy_delta: Optional[float] = None
) -> Dict[str, Any]:
    """
    Evolve stardust lifecycle stage.
    
    Args:
        stardust_id: Convex stardust ID
        new_stage: New lifecycle stage
        health_delta: Optional health change
        energy_delta: Optional energy change
    
    Returns:
        Dict with structure: {"success": bool, "data": {"stardustId": str}, "error": Optional[str]}
    """
    path = "api/stardust/evolveLifecycle"
    
    args = {
        "stardustId": stardust_id,
        "newStage": new_stage,
    }
    
    if health_delta is not None:
        args["healthDelta"] = health_delta
    
    if energy_delta is not None:
        args["energyDelta"] = energy_delta
    
    response = await call_convex_api(path, method="POST", args=args)
    unwrapped = ConvexResponseHandler.unwrap_convex_response(response, context="evolve_stardust_lifecycle")
    
    if unwrapped.success:
        return {"success": True, "data": unwrapped.data}
    else:
        return {"success": False, "error": unwrapped.error or "Failed to evolve stardust lifecycle"}


async def create_symbiotic_pair(
    stardust_id: str,
    crystal_id: str,
    pair_description: str
) -> Dict[str, Any]:
    """
    Create symbiotic relationship between stardust and crystal.
    
    Args:
        stardust_id: Convex stardust ID
        crystal_id: Crystal ID
        pair_description: Description of the symbiotic relationship
    
    Returns:
        Dict with structure: {"success": bool, "data": {"stardustId": str}, "error": Optional[str]}
    """
    path = "api/stardust/createSymbioticPair"
    
    args = {
        "stardustId": stardust_id,
        "crystalId": crystal_id,
        "pairDescription": pair_description,
    }
    
    response = await call_convex_api(path, method="POST", args=args)
    unwrapped = ConvexResponseHandler.unwrap_convex_response(response, context="create_symbiotic_pair")
    
    if unwrapped.success:
        return {"success": True, "data": unwrapped.data}
    else:
        return {"success": False, "error": unwrapped.error or "Failed to create symbiotic pair"}

