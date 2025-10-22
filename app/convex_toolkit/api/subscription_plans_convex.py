"""
Subscription Plans Convex Toolkit

Toolkit functions for syncing subscription plans to Convex cache.
Plans are static data fetched from Stripe and cached in Convex for instant frontend access.

Flow:
1. Backend fetches plans from Stripe on startup
2. Backend syncs plans to Convex via sync_plans()
3. Frontend queries cached plans directly (no backend calls)
4. Backend updates plans only when pricing changes

Follows standard toolkit pattern:
- Uses base.call_convex_api() for HTTP calls
- Returns properly unwrapped responses via convex_response_handler
- Type-safe operations
"""

import logging
from typing import List, Dict, Any
from .base import call_convex_api
from app.convex_toolkit.convex_response_handler import unwrap_convex_response

logger = logging.getLogger(__name__)


async def sync_plans(
    plans: List[Dict[str, Any]]
) -> Dict[str, Any]:
    """
    Sync subscription plans to Convex cache.
    
    Called by backend on startup and when pricing changes.
    Creates or updates plans in Convex for instant frontend access.
    
    Args:
        plans: List of plan objects with structure:
            {
                "planKey": str,  # "free", "basic", "pro"
                "planName": str,  # "Free", "Basic", "Pro"
                "interval": str,  # "month" or "year"
                "priceId": str,
                "productId": str,
                "meteredPriceId": str (optional),
                "amount": int,  # cents
                "currency": str,
                "includedRequests": int,
                "overage": float,
                "features": List[str],
                "isMetered": bool,
                "active": bool,
                "sortOrder": int
            }
    
    Returns:
        Dict with structure: {"success": bool, "syncedCount": int, "syncedPlans": List, "error": Optional[str]}
    """
    path = "api/subscription/plans/sync"
    
    response = await call_convex_api(path, method="POST", args={"plans": plans})
    unwrapped = unwrap_convex_response(response, context="sync_plans")
    
    if unwrapped.success:
        return {
            "success": True,
            "syncedCount": unwrapped.data.get("syncedCount", 0),
            "syncedPlans": unwrapped.data.get("syncedPlans", []),
            "timestamp": unwrapped.data.get("timestamp")
        }
    else:
        return {"success": False, "error": unwrapped.error or "Failed to sync plans"}


async def get_all_plans() -> Dict[str, Any]:
    """
    Get all subscription plans from Convex cache.
    
    Returns plans organized by plan key (free, basic, pro) with all intervals.
    Primarily for backend verification - frontend should query Convex directly.
    
    Returns:
        Dict with structure: {"success": bool, "data": Dict[str, Any], "error": Optional[str]}
    """
    path = "api/subscription/plans"
    
    response = await call_convex_api(path, method="GET")
    unwrapped = unwrap_convex_response(response, context="get_all_plans")
    
    if unwrapped.success:
        return {"success": True, "data": unwrapped.data}
    else:
        return {"success": False, "error": unwrapped.error or "Failed to get plans"}


async def check_plans_initialized() -> Dict[str, Any]:
    """
    Check if subscription plans are initialized in Convex.
    
    Used for health checks and initialization verification.
    
    Returns:
        Dict with structure: {"initialized": bool, "planCount": int, "timestamp": int}
    """
    path = "api/subscription/plans/status"
    
    response = await call_convex_api(path, method="GET")
    unwrapped = unwrap_convex_response(response, context="check_plans_initialized")
    
    if unwrapped.success:
        return unwrapped.data
    else:
        return {
            "initialized": False,
            "planCount": 0,
            "error": unwrapped.error or "Failed to check plans status"
        }

