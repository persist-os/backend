"""
Usage-based billing functionality for Stripe integrations.
This module handles usage reporting, rate limiting, and usage summaries.
"""
# Import stripe_init first to ensure API key is set
from app.subscription.utility import stripe_init
import stripe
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
        stripe_customer_id = subscription_data.get("stripe_customer_id") or subscription_data.get("stripeCustomerId")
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
        # Use the latest Stripe Meter Events API
        usage_record = stripe.MeterEvent.create(
            event_name=event_name,
            timestamp=event_timestamp,
            payload=payload,
            idempotency_key=idempotency_key
        )
        logger.info(f"Reported usage for user {user_id}: {quantity} units of {event_name} (customer {stripe_customer_id})")
        return {
            "success": True,
            "usage_record_id": usage_record.id,
            "quantity": quantity,
            "stripe_customer_id": stripe_customer_id
        }
    except stripe.error.StripeError as e:
        logger.error(f"Failed to report usage to Stripe Meter Event API: {str(e)}")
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
                    "attempts": 1
                })
        except Exception as retry_e:
            logger.error(f"Could not enqueue failed Stripe usage event: {retry_e}")
        log_and_raise("Failed to report usage to Stripe Meter Event API", exc=e)
    except Exception as e:
        logger.error(f"Error reporting usage to Stripe Meter Event API: {str(e)}")
        try:
            from app.rate_limiter.redis_client import get_redis_client
            redis_client = await get_redis_client()
            if redis_client:
                await enqueue_failed_usage(redis_client, {
                    "user_id": user_id,
                    "meter_name": meter_name,
                    "quantity": quantity,
                    "timestamp": event_timestamp,
                    "attempts": 1
                })
        except Exception as retry_e:
            logger.error(f"Could not enqueue failed Stripe usage event: {retry_e}")
        log_and_raise("Error reporting usage to Stripe Meter Event API", exc=e)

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
            "total_usage": 0,
            "usage_records": []
        }
    
    subscription_id = subscription_data.get("stripe_subscription_id")
    subscription_item_id = subscription_data.get("subscription_item_id")
    
    if not subscription_id or not subscription_item_id:
        logger.warning(f"Incomplete subscription data for user {user_id}")
        return {
            "success": False,
            "error": "Incomplete subscription data",
            "total_usage": 0,
            "usage_records": []
        }
    
    try:
        # Retrieve subscription from Stripe
        subscription = stripe.Subscription.retrieve(subscription_id)
        
        # Get current billing period
        current_period_start = subscription.current_period_start
        current_period_end = subscription.current_period_end
        
        # Get usage records for the current period
        usage_records = stripe.SubscriptionItem.list_usage_record_summaries(
            subscription_item_id,
            limit=100
        )
        
        # Calculate total usage
        total_usage = sum(record.total_usage for record in usage_records.data)
        
        # Format usage records
        formatted_records = []
        for record in usage_records.data:
            formatted_records.append({
                "id": record.id,
                "quantity": record.total_usage,
                "period_start": record.period.start,
                "period_end": record.period.end,
                "timestamp": int(datetime.now().timestamp())  # Not provided by Stripe, using current time
            })
        
        return {
            "success": True,
            "subscription_id": subscription_id,
            "subscription_item_id": subscription_item_id,
            "current_period_start": current_period_start,
            "current_period_end": current_period_end,
            "total_usage": total_usage,
            "plan_id": subscription_data.get("plan_id"),
            "status": subscription.status,
            "usage_records": formatted_records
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
