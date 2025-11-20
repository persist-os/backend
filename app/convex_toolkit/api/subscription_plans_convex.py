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
from app.services.safeguard_service import get_safeguard_service

logger = logging.getLogger(__name__)


async def sync_plans(
    plans: List[Dict[str, Any]]
) -> Dict[str, Any]:
    """
    Sync subscription plans to Convex cache.
    
    Called by backend on startup and when pricing changes.
    Creates or updates plans in Convex for instant frontend access.
    
    Uses USS mutation locking to prevent concurrent mutation conflicts (NEW).
    Prevents race conditions when multiple instances sync plans simultaneously.
    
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
    # Use USS mutation locking to prevent concurrent sync conflicts (NEW)
    safeguard_service = await get_safeguard_service()
    mutation_key = "syncPlans:global"  # Global mutation key (no user/project scope)
    
    async def _sync_plans_internal():
        """Internal function to sync plans (called within mutation lock)."""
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
    
    # Wrap mutation with USS mutation lock (prevents concurrent mutations)
    try:
        async with safeguard_service.with_mutation_lock(
            mutation_key=mutation_key,
            timeout_seconds=30  # 30s timeout (plans sync should be quick)
        ) as lock_info:
            logger.debug(
                f"[SYNC_PLANS] Acquired mutation lock (lock_id: {lock_info.lock_id})"
            )
            return await _sync_plans_internal()
    except RuntimeError as e:
        if "Failed to acquire mutation lock" in str(e):
            # Another instance is already syncing plans
            logger.warning(
                "[SYNC_PLANS] Mutation lock already held by another instance, skipping sync"
            )
            return {
                "success": False,
                "error": "Plans sync already in progress (concurrent sync prevented)"
            }
        raise  # Re-raise other errors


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

