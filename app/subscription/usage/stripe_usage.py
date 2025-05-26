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
from app.subscription.utility.stripe_utils import log_and_raise
from app.convex_toolkit.api.stripe_convex import (
    get_subscription_id_from_db, get_subscription_item_id, get_subscription_from_db
)

logger = logging.getLogger("stripe_usage")

async def report_usage(user_id: str, meter_name: str = "api_requests", quantity: int = 1, timestamp: int = None):
    """
    Report usage to Stripe Meter Event API for a given user and meter.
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

    # Get Stripe customer ID for the user
    subscription_data = await get_subscription_from_db(user_id)
    stripe_customer_id = None
    if subscription_data:
        if isinstance(subscription_data, dict):
            stripe_customer_id = subscription_data.get("stripe_customer_id") or subscription_data.get("stripeCustomerId")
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

    event_name = meter_name
    event_timestamp = timestamp or int(datetime.now().timestamp())
    payload = {
        "stripe_customer_id": stripe_customer_id,
        "value": int(quantity)
    }
    # Generate a deterministic idempotency key for this usage event
    idempotency_key = f"usage-{user_id}-{event_name}-{event_timestamp}-{uuid.uuid4().hex[:8]}"

    from app.subscription.usage.stripe_usage_retry import enqueue_failed_usage
    import redis.asyncio as redis
    redis_client = None
    try:
        # Get the subscription item ID for the user's subscription
        subscription_item_id = await get_subscription_item_id(user_id, meter_name)
        if not subscription_item_id:
            logger.warning(f"No subscription item found for user {user_id} and meter {meter_name}. Usage will not be reported.")
            return {
                "success": False,
                "error": f"No subscription item found for meter '{meter_name}'. Usage not reported.",
                "user_id": user_id,
                "meter_name": meter_name
            }
            
        # Report usage using the new Meter Events API
        import os
        stripe_api_key = os.getenv("STRIPE_API_KEY")
        headers = {"Authorization": f"Bearer {stripe_api_key}"}
        data = {
            "event_name": event_name,
            "timestamp": event_timestamp,
            "payload[stripe_customer_id]": stripe_customer_id,
            "payload[value]": quantity,
            "idempotency_key": idempotency_key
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
        
        logger.info(f"Reported usage for user {user_id}: {quantity} units of {event_name} (customer {stripe_customer_id})")
        
        return {
            "success": True,
            "usage_record_id": getattr(meter_event, "id", None),
            "quantity": quantity,
            "stripe_customer_id": stripe_customer_id,
            "subscription_item_id": subscription_item_id
        }
    except stripe.error.StripeError as e:
        error_msg = f"Stripe API error reporting usage: {str(e)}"
        logger.error(error_msg)
        
        # Enqueue for retry if Redis available
        try:
            from app.rate_limiter.redis_client import get_redis_client
            redis_client = await get_redis_client()
            if redis_client:
                await enqueue_failed_usage(redis_client, {
                    "user_id": user_id,
                    "meter_name": meter_name,
                    "quantity": quantity,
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
                    "quantity": quantity,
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
    """Get usage summary for a user's current billing period.
    
    Args:
        user_id: The user's ID
        meter_name: The name of the meter/usage type to get usage for
        
    Returns:
        dict: Contains usage data and subscription information
        
    Raises:
        HTTPException: If there's an error getting usage summary
    """
    # Get subscription data
    subscription_data = await get_subscription_from_db(user_id)
    if not subscription_data:
        logger.warning(f"No subscription found for user {user_id}")
        return {
            "success": False,
            "error": "No subscription found",
            "usage": 0,
            "total_usage": 0,
            "usage_records": []
        }
    
    stripe_customer_id = subscription_data.get("stripeCustomerId")
    subscription_id = subscription_data.get("stripeSubscriptionId")
    
    if not subscription_id or not stripe_customer_id:
        logger.warning(f"Incomplete subscription data for user {user_id}")
        return {
            "success": False,
            "error": "Incomplete subscription data",
            "usage": 0,
            "total_usage": 0,
            "usage_records": []
        }
    
    try:
        # Retrieve subscription from Stripe
        subscription = stripe.Subscription.retrieve(subscription_id)
        
        # Get current billing period
        current_period_start = subscription.get("current_period_start")
        current_period_end = subscription.get("current_period_end")
        
        # Use Stripe Meter Event Summary API to get usage summary for the current billing period
        usage = 0
        usage_records = []
        try:
            import os
            meter_id = os.getenv("STRIPE_METER_ID") or "mtr_test_61Sb2Lrl8EihzyOQX41QVZgE1OBX499M"  # fallback to your meter id
            stripe_api_key = os.getenv("STRIPE_API_KEY")
            headers = {"Authorization": f"Bearer {stripe_api_key}"}
            params = {
                "customer": stripe_customer_id,
                "start_time": current_period_start,
                "end_time": current_period_end,
                "value_grouping_window": "day"
            }
            response = requests.get(
                f"https://api.stripe.com/v1/billing/meters/{meter_id}/event_summaries",
                headers=headers,
                params=params
            )
            response.raise_for_status()
            summary_resp = response.json()
            for event in summary_resp.get("data", []):
                usage += float(event.get("aggregated_value", 0))
                usage_records.append({
                    "start_time": event.get("start_time"),
                    "end_time": event.get("end_time"),
                    "value": float(event.get("aggregated_value", 0))
                })
        except Exception as meter_e:
            logger.error(f"Error retrieving usage from Stripe Meter Event Summary API: {meter_e}")
            usage = 0
            usage_records = []

        logger.info(f"Retrieved subscription {subscription_id} for billing period {current_period_start} to {current_period_end} with usage={usage}")
        
        return {
            "success": True,
            "subscription_id": subscription_id,
            "stripe_customer_id": stripe_customer_id,
            "current_period_start": current_period_start,
            "current_period_end": current_period_end,
            "usage": usage,
            "total_usage": usage,
            "plan_id": subscription_data.get("planId"),
            "status": subscription.status,
            "usage_records": usage_records,
            "note": "Usage summary is based on Stripe Meter Event Summaries API."
        }
    except stripe.error.StripeError as e:
        logger.error(f"Failed to get usage summary: {str(e)}")
        log_and_raise("Failed to get usage summary", exc=e)
    except Exception as e:
        logger.error(f"Error getting usage summary: {str(e)}")
        log_and_raise("Error getting usage summary", exc=e)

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
