"""
Free Tier Subscription Management

Provides Convex-only free tier initialization without Stripe infrastructure.
Users get 50 free requests immediately upon registration.
Stripe is only created when users upgrade to paid plans.
"""
import logging
import time
from typing import Dict, Any
from fastapi import HTTPException

logger = logging.getLogger("free_tier")


async def initialize_free_tier(user_id: str, email: str, name: str) -> Dict[str, Any]:
    """
    Initialize free tier subscription in Convex ONLY.
    No Stripe infrastructure created until user upgrades.
    
    CRITICAL: This function is IDEMPOTENT - safe to call multiple times
    for the same user (e.g., if registration is retried).
    
    Args:
        user_id: Firebase user ID
        email: User email
        name: User name
        
    Returns:
        Dict with success status and subscription data
        
    Raises:
        HTTPException: If Convex save fails
    """
    try:
        from app.convex_toolkit.api.stripe_convex import save_subscription_to_db, get_subscription_from_db
        
        # Check if user already has a subscription (idempotency)
        existing_sub = await get_subscription_from_db(user_id)
        
        if existing_sub:
            logger.info(f"User {user_id} already has subscription, skipping free tier init")
            return {
                "success": True,
                "message": "Subscription already exists",
                "data": {
                    "plan": existing_sub.get("plan", "unknown"),
                    "included_requests": existing_sub.get("includedRequests", 0)
                }
            }
        
        # Create free tier subscription object in Convex
        now = int(time.time())
        subscription_data = {
            "userId": user_id,
            "customerId": None,  # No Stripe customer yet
            "subscriptionId": None,  # No Stripe subscription yet
            "status": "active",
            "plan": "free",
            "planId": "free",
            "interval": "monthly",
            "includedRequests": 50,
            "usedRequests": 0,
            "currentPeriodStart": now,
            "currentPeriodEnd": now + (30 * 24 * 60 * 60),  # 30 days from now
            "cancelAtPeriodEnd": False,
            "ubpEnabled": False,  # No overage for free tier
            "createdAt": now,
        }
        
        logger.info(f"Initializing free tier for user {user_id}")
        result = await save_subscription_to_db(subscription_data, None)
        
        if not result.get("success"):
            logger.error(f"Failed to save free tier subscription: {result}")
            raise HTTPException(
                status_code=500,
                detail="Failed to initialize free tier subscription"
            )
        
        logger.info(f"Free tier initialized successfully for user {user_id}")
        return {
            "success": True,
            "message": "Free tier initialized successfully",
            "data": {
                "plan": "free",
                "included_requests": 50,
                "used_requests": 0
            }
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to initialize free tier for user {user_id}: {e}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Free tier initialization failed: {str(e)}"
        )

