"""
Project Seed Convex Toolkit

Toolkit functions for accessing project seed data via Convex HTTP API.
Project seeds are emergent project opportunities detected by crystal formation agent.

Follows standard toolkit pattern:
- Uses base.call_convex_api() for HTTP calls
- Returns properly unwrapped responses via convex_response_handler
- Type-safe with Pydantic models
"""

from .base import call_convex_api
from typing import List, Optional, Dict, Any
from app.convex_toolkit.convex_response_handler import unwrap_convex_response
from app.models.crystal_models import Crystal


async def get_project_seeds(
    user_id: str,
    min_confidence: Optional[float] = None,
    include_promoted: bool = False,
    limit: Optional[int] = None
) -> Dict[str, Any]:
    """
    Get all project seeds for a user.
    
    Fetches project seed crystals (crystal_type="project_seed") with optional filtering
    by confidence level. Seeds are returned in descending order by confidence score.
    
    Args:
        user_id: User ID
        min_confidence: Optional minimum confidence threshold (0-1)
        include_promoted: Whether to include already-promoted seeds (default: False)
        limit: Optional maximum number of seeds to return
    
    Returns:
        Dict with structure: {"success": bool, "data": List[Crystal], "error": Optional[str]}
    """
    path = "api/project-seed/list"
    
    args = {
        "userId": user_id,
        "includePromoted": include_promoted,
    }
    
    if min_confidence is not None:
        args["minConfidence"] = min_confidence
    
    if limit is not None:
        args["limit"] = limit
    
    response = await call_convex_api(path, method="POST", args=args)
    
    # Unwrap the nested Convex response structure
    unwrapped = unwrap_convex_response(response, context="get_project_seeds")
    
    if unwrapped.success:
        return {"success": True, "data": unwrapped.data}
    else:
        return {"success": False, "error": unwrapped.error or "Failed to fetch project seeds"}


async def get_project_seed_by_id(
    user_id: str,
    seed_id: str
) -> Dict[str, Any]:
    """
    Get a specific project seed by ID.
    
    Args:
        user_id: User ID (for security)
        seed_id: Crystal ID of the seed (crystal_id field, NOT Convex _id)
    
    Returns:
        Dict with structure: {"success": bool, "data": Crystal|None, "error": Optional[str]}
    """
    path = "api/project-seed/get"
    
    args = {
        "userId": user_id,
        "seedId": seed_id,
    }
    
    response = await call_convex_api(path, method="POST", args=args)
    
    # Unwrap the nested Convex response structure
    unwrapped = unwrap_convex_response(response, context="get_project_seed_by_id")
    
    if unwrapped.success:
        return {"success": True, "data": unwrapped.data}
    else:
        return {"success": False, "error": unwrapped.error or "Failed to fetch project seed"}


async def get_seeds_ready_for_promotion(
    user_id: str,
    confidence_threshold: float
) -> Dict[str, Any]:
    """
    Get project seeds ready for auto-promotion.
    
    Returns seeds that meet the promotion criteria:
    - Not yet promoted (auto_promoted = false or undefined)
    - Confidence above threshold
    - Recent activity (updated in last 30 days)
    
    Used by the lifecycle manager to find seeds ready for auto-promotion.
    
    Args:
        user_id: User ID
        confidence_threshold: Minimum confidence for promotion (MAB-learned per user)
    
    Returns:
        Dict with structure: {"success": bool, "data": List[Crystal], "error": Optional[str]}
    """
    path = "api/project-seed/ready-for-promotion"
    
    args = {
        "userId": user_id,
        "confidenceThreshold": confidence_threshold,
    }
    
    response = await call_convex_api(path, method="POST", args=args)
    
    # Unwrap the nested Convex response structure
    unwrapped = unwrap_convex_response(response, context="get_seeds_ready_for_promotion")
    
    if unwrapped.success:
        return {"success": True, "data": unwrapped.data}
    else:
        return {"success": False, "error": unwrapped.error or "Failed to fetch seeds ready for promotion"}


async def get_seeds_with_content_counts(
    user_id: str,
    limit: Optional[int] = None
) -> Dict[str, Any]:
    """
    Get project seeds with their related content counts.
    
    Returns seeds along with counts of related notes and conversations.
    Useful for displaying seed richness in the UI. Seeds are sorted by
    total content count (richest first).
    
    Args:
        user_id: User ID
        limit: Optional maximum number of seeds to return
    
    Returns:
        Dict with structure: {
            "success": bool, 
            "data": List[{
                "seed": Crystal,
                "noteCount": int,
                "conversationCount": int,
                "totalContentCount": int
            }], 
            "error": Optional[str]
        }
    """
    path = "api/project-seed/with-content-counts"
    
    args = {
        "userId": user_id,
    }
    
    if limit is not None:
        args["limit"] = limit
    
    response = await call_convex_api(path, method="POST", args=args)
    
    # Unwrap the nested Convex response structure
    unwrapped = unwrap_convex_response(response, context="get_seeds_with_content_counts")
    
    if unwrapped.success:
        return {"success": True, "data": unwrapped.data}
    else:
        return {"success": False, "error": unwrapped.error or "Failed to fetch seeds with content counts"}
