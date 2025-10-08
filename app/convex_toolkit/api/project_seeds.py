"""
Project Seeds Convex Toolkit

Toolkit functions for accessing project seeds via Convex HTTP API.
Seeds are detected via code-based analysis and stored in dedicated projectSeeds table.

Follows standard toolkit pattern:
- Uses base.call_convex_api() for HTTP calls
- Returns properly unwrapped responses via convex_response_handler
- Type-safe operations
"""

import logging
from typing import List, Optional, Dict, Any
from .base import call_convex_api
from app.convex_toolkit.convex_response_handler import unwrap_convex_response

logger = logging.getLogger(__name__)


async def list_project_seeds(
    user_id: str,
    min_confidence: Optional[float] = None,
    include_promoted: bool = False,
    limit: Optional[int] = None
) -> Dict[str, Any]:
    """
    List all project seeds for a user.
    
    Args:
        user_id: User ID
        min_confidence: Optional minimum confidence threshold (0-1)
        include_promoted: Whether to include already-promoted seeds
        limit: Optional maximum number of seeds to return
    
    Returns:
        Dict with structure: {"success": bool, "data": List[Dict], "error": Optional[str]}
    """
    path = "api/projectSeeds/list"
    
    args = {
        "userId": user_id,
        "includePromoted": include_promoted,
    }
    
    if min_confidence is not None:
        args["minConfidence"] = min_confidence
    
    if limit is not None:
        args["limit"] = limit
    
    response = await call_convex_api(path, method="POST", args=args)
    unwrapped = unwrap_convex_response(response, context="list_project_seeds")
    
    if unwrapped.success:
        return {"success": True, "data": unwrapped.data}
    else:
        return {"success": False, "error": unwrapped.error or "Failed to list project seeds"}


async def get_project_seed(
    seed_id: str
) -> Dict[str, Any]:
    """
    Get a specific project seed by ID.
    
    Args:
        seed_id: Convex seed ID
    
    Returns:
        Dict with structure: {"success": bool, "data": Dict, "error": Optional[str]}
    """
    path = "api/projectSeeds/get"
    
    response = await call_convex_api(path, method="POST", args={"seedId": seed_id})
    unwrapped = unwrap_convex_response(response, context="get_project_seed")
    
    if unwrapped.success:
        return {"success": True, "data": unwrapped.data}
    else:
        return {"success": False, "error": unwrapped.error or "Failed to get project seed"}


async def get_seeds_ready_for_promotion(
    user_id: str,
    confidence_threshold: float
) -> Dict[str, Any]:
    """
    Get seeds ready for promotion (above threshold).
    
    Args:
        user_id: User ID
        confidence_threshold: Minimum confidence for promotion
    
    Returns:
        Dict with structure: {"success": bool, "data": List[Dict], "error": Optional[str]}
    """
    path = "api/projectSeeds/readyForPromotion"
    
    args = {
        "userId": user_id,
        "confidenceThreshold": confidence_threshold,
    }
    
    response = await call_convex_api(path, method="POST", args=args)
    unwrapped = unwrap_convex_response(response, context="get_seeds_ready_for_promotion")
    
    if unwrapped.success:
        return {"success": True, "data": unwrapped.data}
    else:
        return {"success": False, "error": unwrapped.error or "Failed to get seeds ready for promotion"}


async def get_seed_statistics(
    user_id: str
) -> Dict[str, Any]:
    """
    Get seed statistics for a user.
    
    Args:
        user_id: User ID
    
    Returns:
        Dict with structure: {"success": bool, "data": Dict, "error": Optional[str]}
    """
    path = "api/projectSeeds/statistics"
    
    response = await call_convex_api(path, method="POST", args={"userId": user_id})
    unwrapped = unwrap_convex_response(response, context="get_seed_statistics")
    
    if unwrapped.success:
        return {"success": True, "data": unwrapped.data}
    else:
        return {"success": False, "error": unwrapped.error or "Failed to get seed statistics"}


async def create_project_seed(
    user_id: str,
    seed_data: Dict[str, Any]
) -> Dict[str, Any]:
    """
    Create a new project seed.
    
    Args:
        user_id: User ID
        seed_data: Seed data including all required fields
    
    Returns:
        Dict with structure: {"success": bool, "data": {"seedId": str}, "error": Optional[str]}
    """
    path = "api/projectSeeds/create"
    
    # Ensure userId is included
    args = {**seed_data, "userId": user_id}
    
    response = await call_convex_api(path, method="POST", args=args)
    unwrapped = unwrap_convex_response(response, context="create_project_seed")
    
    if unwrapped.success:
        return {"success": True, "data": unwrapped.data}
    else:
        return {"success": False, "error": unwrapped.error or "Failed to create project seed"}


async def update_project_seed(
    seed_id: str,
    updates: Dict[str, Any]
) -> Dict[str, Any]:
    """
    Update a project seed.
    
    Args:
        seed_id: Convex seed ID
        updates: Fields to update
    
    Returns:
        Dict with structure: {"success": bool, "data": {"seedId": str}, "error": Optional[str]}
    """
    path = "api/projectSeeds/update"
    
    args = {
        "seedId": seed_id,
        "updates": updates,
    }
    
    response = await call_convex_api(path, method="POST", args=args)
    unwrapped = unwrap_convex_response(response, context="update_project_seed")
    
    if unwrapped.success:
        return {"success": True, "data": unwrapped.data}
    else:
        return {"success": False, "error": unwrapped.error or "Failed to update project seed"}


async def promote_seed(
    seed_id: str,
    project_id: str,
    confidence_at_promotion: float
) -> Dict[str, Any]:
    """
    Mark a seed as promoted to project.
    
    Args:
        seed_id: Convex seed ID
        project_id: Convex project ID
        confidence_at_promotion: Confidence score at promotion
    
    Returns:
        Dict with structure: {"success": bool, "data": {"seedId": str}, "error": Optional[str]}
    """
    path = "api/projectSeeds/promote"
    
    args = {
        "seedId": seed_id,
        "projectId": project_id,
        "confidenceAtPromotion": confidence_at_promotion,
    }
    
    response = await call_convex_api(path, method="POST", args=args)
    unwrapped = unwrap_convex_response(response, context="promote_seed")
    
    if unwrapped.success:
        return {"success": True, "data": unwrapped.data}
    else:
        return {"success": False, "error": unwrapped.error or "Failed to promote seed"}


async def delete_project_seed(
    seed_id: str
) -> Dict[str, Any]:
    """
    Delete a project seed.
    
    Args:
        seed_id: Convex seed ID
    
    Returns:
        Dict with structure: {"success": bool, "error": Optional[str]}
    """
    path = "api/projectSeeds/delete"
    
    response = await call_convex_api(path, method="POST", args={"seedId": seed_id})
    unwrapped = unwrap_convex_response(response, context="delete_project_seed")
    
    if unwrapped.success:
        return {"success": True}
    else:
        return {"success": False, "error": unwrapped.error or "Failed to delete project seed"}
