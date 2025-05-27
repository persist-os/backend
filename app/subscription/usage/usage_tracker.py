"""
Usage tracking for subscription plans.
Handles tracking request usage and reporting overages to Stripe.
"""
import logging
from app.convex_toolkit.api.stripe_convex_usage import (
    log_usage_event, get_usage_summary as convex_get_usage_summary, update_user_usage as convex_update_user_usage
)
from app.subscription.payments.stripe_payments import report_usage_to_stripe
from app.rate_limiter.redis_client import get_redis_client
import asyncio
import uuid

logger = logging.getLogger("usage_tracker")

async def check_and_report_usage(user_id: str, subscription_data: dict, current_usage: int, new_requests: int = 1):
    """
    Check if a user has exceeded their included request quota and report overages to Stripe if needed.
    Uses Convex for usage and quota tracking.
    
    Args:
        user_id: The user's ID
        subscription_data: The user's subscription data from Convex
        current_usage: The user's current usage count for the billing period
        new_requests: Number of new requests to add (default: 1)
        
    Returns:
        dict: Result containing updated usage information and whether overages were reported
    """
    try:
        # Extract subscription details
        subscription_id = subscription_data.get("stripe_subscription_id")
        plan_id = subscription_data.get("plan_id")
        tier = subscription_data.get("tier")  # e.g., "basic", "pro"
        interval = subscription_data.get("interval")  # e.g., "monthly", "yearly"
        meter_name = "api_requests"

        if not subscription_id or not tier or not interval:
            logger.warning(f"Missing subscription data for user {user_id}: subscription_id={subscription_id}, tier={tier}, interval={interval}")
            return {
                "success": False, 
                "error": "Missing subscription data",
                "can_proceed": True  # Allow requests even with errors to avoid blocking users
            }
        
        lock_key = f"usage_lock:{user_id}"
        lock_ttl = 10  # seconds
        lock_id = str(uuid.uuid4())
        max_retries = 5
        retry_delay = 0.2
        redis_client = await get_redis_client()
        have_lock = False
        for attempt in range(max_retries):
            if redis_client:
                try:
                    have_lock = await redis_client.set(lock_key, lock_id, nx=True, ex=lock_ttl)
                except Exception as e:
                    logger.warning(f"Redis lock error for user {user_id}: {e}")
            if have_lock:
                break
            await asyncio.sleep(retry_delay)
        if not have_lock:
            logger.warning(f"Could not acquire usage lock for user {user_id} after {max_retries} attempts. Possible contention.")
            return {
                "success": False,
                "error": "Could not acquire usage lock. Please retry.",
                "can_proceed": False
            }
        try:
            # Log usage event to Convex
            import time
            now = int(time.time())
            await log_usage_event(user_id, now, meter_name, "success", new_requests)
            await convex_update_user_usage(user_id, new_requests)

            # Get usage summary from Convex
            usage_summary = await convex_get_usage_summary(user_id)
            included_requests = usage_summary.get("included", 0)
            total_usage = usage_summary.get("total", 0)
            overage = usage_summary.get("overage", 0)
            new_total_usage = total_usage
            
            # Check if user has exceeded their included requests
            if total_usage - new_requests <= included_requests and new_total_usage > included_requests:
                # User just crossed the threshold - report the excess
                excess_requests = new_total_usage - included_requests
                logger.info(f"User {user_id} exceeded included requests ({included_requests}). Reporting {excess_requests} excess requests.")
                
                # Report usage to Stripe
                result = await report_usage_to_stripe(subscription_id, excess_requests)
                
                return {
                    "success": True,
                    "usage_updated": True,
                    "current_usage": new_total_usage,
                    "included_requests": included_requests,
                    "excess_requests": excess_requests,
                    "usage_reported": result.get("success", False),
                    "can_proceed": True
                }
            
            # If already over the limit, report the new requests directly
            elif new_total_usage > included_requests:
                logger.info(f"User {user_id} already over limit. Reporting {new_requests} additional requests.")
                
                # Report new requests to Stripe
                result = await report_usage_to_stripe(subscription_id, new_requests)
                
                return {
                    "success": True,
                    "usage_updated": True,
                    "current_usage": new_total_usage,
                    "included_requests": included_requests,
                    "excess_requests": new_requests,
                    "usage_reported": result.get("success", False),
                    "can_proceed": True
                }
            
            # User still within their included requests
            else:
                return {
                    "success": True,
                    "usage_updated": True,
                    "current_usage": new_total_usage,
                    "included_requests": included_requests,
                    "excess_requests": 0,
                    "usage_reported": False,
                    "can_proceed": True
                }
        finally:
            # Release lock only if we still own it
            if redis_client:
                try:
                    lock_val = await redis_client.get(lock_key)
                    if lock_val and lock_val == lock_id:
                        await redis_client.delete(lock_key)
                except Exception as e:
                    logger.warning(f"Error releasing usage lock for user {user_id}: {e}")
    except Exception as e:
        logger.error(f"Error in check_and_report_usage for user {user_id}: {str(e)}")
        return {
            "success": False,
            "error": f"Error tracking usage: {str(e)}",
            "can_proceed": True  # Allow requests even with errors to avoid blocking users
        }
