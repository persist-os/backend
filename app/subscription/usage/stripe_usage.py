"""
Usage-based billing functionality for Stripe integrations.
This module handles usage reporting, rate limiting, and usage summaries.
"""
# Import stripe_init first to ensure API key is set
from app.subscription.utility import stripe_init
import stripe
import requests
from fastapi import HTTPException
import uuid
from datetime import datetime
import logging
from app.convex_toolkit.api.stripe_convex import (
    get_subscription_item_id, get_subscription_from_db
)
from app.subscription.utility.stripe_utils import log_and_raise
from app.convex_toolkit.api.stripe_convex_usage import (
    get_usage_summary as convex_get_usage_summary, reset_usage_for_period as convex_reset_usage_for_period, get_last_reported_overage, set_last_reported_overage
)

logger = logging.getLogger("stripe_usage")

async def report_usage(user_id: str, meter_name: str = "api_requests", quantity: int = 1, timestamp: int = None):
    """
    Report usage to Stripe Meter Event API for a given user and meter, but only for overage (above included quota) and only if usage-based billing is enabled.
    This function no longer logs usage events to Convex; usage logging is handled by middleware only.
    Args:
        user_id: The user's ID
        meter_name: The name of the meter/usage type to report (default: api_requests)
        quantity: The number of units to report
        timestamp: Optional timestamp for the usage (defaults to now)
    Returns:
        dict: Result of the operation
    Raises:
        HTTPException: If there's an error reporting usage
    """
    if quantity < 1:
        log_and_raise("Quantity must be at least 1", status_code=400)

    # Get Stripe customer ID and plan info for the user
    subscription_data = await get_subscription_from_db(user_id)
    stripe_customer_id = None
    plan_id = None
    interval = None
    if subscription_data:
        if isinstance(subscription_data, dict):
            stripe_customer_id = subscription_data.get("stripe_customer_id") or subscription_data.get("stripeCustomerId")
            plan_id = subscription_data.get("planId") or subscription_data.get("plan")
            interval = subscription_data.get("interval") or "monthly"
        elif isinstance(subscription_data, str):
            stripe_customer_id = subscription_data
        else:
            logger.warning(f"Unexpected type for subscription_data: {type(subscription_data)}")
    if not stripe_customer_id:
        logger.warning(f"No Stripe customer ID found for user {user_id}")
        return {
            "success": False,
            "error": "No Stripe customer ID found for this user"
        }
    # Always use price_config.py for included_requests
    if plan_id and interval:
        # Remove any prefix like 'monthly_' or 'yearly_' from plan_id if present
        if plan_id.startswith("monthly_"):
            plan_key = plan_id.replace("monthly_", "")
            interval_key = "monthly"
        elif plan_id.startswith("yearly_"):
            plan_key = plan_id.replace("yearly_", "")
            interval_key = "yearly"
        else:
            plan_key = plan_id
            interval_key = interval
        from app.subscription.utility.price_config import get_price_info
        plan_info = get_price_info(plan_key, interval_key)
        included_requests = plan_info["included_requests"]
        # Log a warning if DB value mismatches config
        db_included_requests = subscription_data.get("includedRequests") or subscription_data.get("included_requests")
        if db_included_requests is not None and db_included_requests != included_requests:
            logger.warning(f"[report_usage] Overriding included_requests from DB ({db_included_requests}) with config value ({included_requests}) for plan_id={plan_key}, interval={interval_key}")
    else:
        logger.error(f"Missing plan_id or interval for user {user_id}, cannot determine included_requests.")
        return {
            "success": False,
            "error": "Missing plan_id or interval, cannot determine included_requests."
        }
    # 1. Get total usage for the current period from Convex (client=None will use managed_http_client internally)
    usage_summary = await convex_get_usage_summary(user_id, None)
    current_period_usage = usage_summary.get("total", 0)
    logger.info(f"User {user_id} usage: {current_period_usage}, included_requests: {included_requests}")
    # 2. Calculate overage
    overage = max(0, current_period_usage - included_requests)
    logger.info(f"User {user_id} overage calculation: usage={current_period_usage}, included={included_requests}, overage={overage}")
    # 3. Track last reported overage to avoid double-reporting
    last_reported = await get_last_reported_overage(user_id, meter_name, None)
    delta = overage - (last_reported or 0)
    logger.info(f"User {user_id} last_reported={last_reported}, delta={delta}")
    # 4. Only report to Stripe if usage-based billing is enabled and there is new overage
    if delta <= 0:
        return {
            "success": True,
            "message": "No overage to report to Stripe.",
            "quantity": 0,
            "stripe_customer_id": stripe_customer_id
        }
    # 5. Report only the delta to Stripe
    event_name = meter_name
    event_timestamp = timestamp or int(datetime.now().timestamp())
    from app.subscription.usage.stripe_usage_retry import enqueue_failed_usage
    import redis.asyncio as redis
    redis_client = None
    try:
        subscription_item_id = await get_subscription_item_id(user_id, meter_name)
        if not subscription_item_id:
            logger.warning(f"No subscription item found for user {user_id} and meter {meter_name}. Usage will not be reported.")
            return {
                "success": False,
                "error": f"No subscription item found for meter '{meter_name}'. Usage not reported.",
                "user_id": user_id,
                "meter_name": meter_name
            }
        import os
        stripe_api_key = os.getenv("STRIPE_API_KEY")
        headers = {"Authorization": f"Bearer {stripe_api_key}"}
        data = {
            "event_name": event_name,
            "timestamp": event_timestamp,
            "payload[stripe_customer_id]": stripe_customer_id,
            "payload[value]": delta
        }
        response = requests.post(
            "https://api.stripe.com/v1/billing/meter_events",
            headers=headers,
            data=data
        )
        try:
            response.raise_for_status()
        except requests.HTTPError as e:
            logger.error(f"Stripe API error: {e} | Status: {response.status_code} | Body: {response.text}")
            return {
                "success": False,
                "error": f"Stripe API error: {e}",
                "stripe_status": response.status_code,
                "stripe_body": response.text
            }
        meter_event = response.json()
        logger.info(f"Reported overage for user {user_id}: {delta} units of {event_name} (customer {stripe_customer_id})")
        # Update last reported overage
        await set_last_reported_overage(user_id, meter_name, overage, client)
        return {
            "success": True,
            "usage_record_id": meter_event.get("id"),
            "quantity": delta,
            "stripe_customer_id": stripe_customer_id,
            "subscription_item_id": subscription_item_id
        }
    except stripe.error.StripeError as e:
        error_msg = f"Stripe API error reporting usage: {str(e)}"
        logger.error(error_msg)
        try:
            from app.rate_limiter.redis_client import get_redis_client
            redis_client = await get_redis_client()
            if redis_client:
                await enqueue_failed_usage(redis_client, {
                    "user_id": user_id,
                    "meter_name": meter_name,
                    "quantity": delta,
                    "timestamp": event_timestamp,
                    "attempts": 1,
                    "error": str(e)
                })
                logger.info(f"Enqueued failed usage event for retry: user={user_id}, meter={meter_name}")
            else:
                logger.warning("Redis client not available, cannot enqueue failed usage event")
        except Exception as retry_e:
            logger.error(f"Could not enqueue failed Stripe usage event: {retry_e}")
        return {
            "success": False,
            "error": error_msg,
            "user_id": user_id,
            "meter_name": meter_name,
            "retry_queued": redis_client is not None
        }
    except Exception as e:
        error_msg = f"Unexpected error reporting usage: {str(e)}"
        logger.error(error_msg, exc_info=True)
        try:
            from app.rate_limiter.redis_client import get_redis_client
            redis_client = await get_redis_client()
            if redis_client:
                await enqueue_failed_usage(redis_client, {
                    "user_id": user_id,
                    "meter_name": meter_name,
                    "quantity": delta,
                    "timestamp": event_timestamp,
                    "attempts": 1,
                    "error": str(e)
                })
                logger.info(f"Enqueued failed usage event for retry after unexpected error")
        except Exception as retry_e:
            logger.error(f"Could not enqueue failed Stripe usage event: {retry_e}")
        return {
            "success": False,
            "error": "An unexpected error occurred while reporting usage",
            "user_id": user_id,
            "meter_name": meter_name,
            "retry_queued": 'redis_client' in locals() and redis_client is not None
        }

async def get_usage_summary(user_id: str, meter_name: str = "api_requests"):
    """Get usage summary for a user's current billing period, including overage. Uses Convex as the source of truth for usage, but always uses price_config.py for quota."""
    # Get subscription data
    subscription_data = await get_subscription_from_db(user_id)
    if not subscription_data:
        logger.warning(f"No subscription found for user {user_id}")
        return {
            "success": False,
            "error": "No subscription found",
            "usage": 0,
            "total_usage": 0,
            "overage": 0,
            "usage_records": []
        }
    plan_id = subscription_data.get("planId") or subscription_data.get("plan")
    interval = subscription_data.get("interval") or "monthly"
    if plan_id and interval:
        if plan_id.startswith("monthly_"):
            plan_key = plan_id.replace("monthly_", "")
            interval_key = "monthly"
        elif plan_id.startswith("yearly_"):
            plan_key = plan_id.replace("yearly_", "")
            interval_key = "yearly"
        else:
            plan_key = plan_id
            interval_key = interval
        from app.subscription.utility.price_config import get_price_info
        plan_info = get_price_info(plan_key, interval_key)
        included_requests = plan_info["included_requests"]
        db_included_requests = subscription_data.get("includedRequests") or subscription_data.get("included_requests")
        if db_included_requests is not None and db_included_requests != included_requests:
            logger.warning(f"[get_usage_summary] Overriding included_requests from DB ({db_included_requests}) with config value ({included_requests}) for plan_id={plan_key}, interval={interval_key}")
    else:
        included_requests = 0
    # Fetch usage summary from Convex (client=None will use managed_http_client internally)
    usage_summary = await convex_get_usage_summary(user_id, None)
    usage = usage_summary.get("total", 0)
    overage = max(0, usage - included_requests)
    return {
        "success": True,
        "usage": usage,
        "total_usage": usage,
        "overage": overage,
        "included_requests": included_requests,
        "usage_records": [],
        "note": "Usage summary is based on Convex. Overage is usage minus included quota from price_config.py."
    }

async def check_rate_limit(user_id: str, rate_limiter, route: str = None):
    """Check rate limit for a user without consuming it.
    
    Args:
        user_id: The user's ID
        rate_limiter: The rate limiter instance
        route: Optional route name for rate limiting
        
    Returns:
        dict: Rate limit information
    """
    # Generate a rate limit key for this user
    rate_limit_key = f"{user_id}:api_requests"
    route = route or "/api"
    
    try:
        # Check rate limit without consuming it
        is_allowed, retry_after, remaining = await rate_limiter.check_rate_limit_dry(
            rate_limit_key, route
        )
        
        # Get subscription data to determine plan
        subscription_data = await get_subscription_from_db(user_id)
        plan = subscription_data.get("plan_id", "monthly_basic") if subscription_data else "monthly_basic"
        
        return {
            "success": True,
            "user_id": user_id,
            "plan": plan,
            "rate_limit": {
                "is_allowed": is_allowed,
                "retry_after": retry_after,
                "remaining": remaining
            }
        }
    except Exception as e:
        logger.error(f"Error checking rate limit: {str(e)}")
        return {
            "success": False,
            "error": f"Error checking rate limit: {str(e)}",
            "user_id": user_id,
            "rate_limit": {
                "is_allowed": False,
                "retry_after": 60,
                "remaining": 0
            }
        }
