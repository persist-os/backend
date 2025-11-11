"""
Subscription service layer that coordinates between different utility modules.
This module provides a clean interface for the endpoints to use.
"""
import logging
import stripe
import asyncio
from typing import Dict, Any, Optional
from app.config import FRONTEND_URL

# Import utility functions
from app.subscription.utility.stripe_utils import log_and_raise, validate_plan_and_interval

# Import from stripe_customers
from app.subscription.customers.stripe_customers import get_or_create_customer as create_stripe_customer
from app.convex_toolkit.api.stripe_convex import get_customer_id_from_db

# Payment operations
from app.subscription.payments.stripe_payments import create_checkout_session as stripe_create_checkout_session

# Import from stripe_subscriptions
from app.subscription.stripe_subscriptions import (
    create_subscription as create_stripe_subscription,
    cancel_subscription as cancel_stripe_subscription,
    update_payment_method as update_stripe_payment_method
)

# Import from stripe_usage
from app.subscription.usage.stripe_usage import (
    report_usage as report_stripe_usage,
    get_usage_summary as get_stripe_usage_summary,
    check_rate_limit as check_stripe_rate_limit
)

# Import from stripe_webhooks - unified webhook handler
from app.subscription.webhooks.stripe_webhooks import handle_webhook_event_dict

# Import Convex utilities
from app.convex_toolkit.api.stripe_convex import get_subscription_from_db
from app.utility.async_resource_manager import managed_http_client
from app.convex_toolkit.api.stripe_convex_usage import (
    get_last_reported_overage, 
    set_last_reported_overage, 
    get_usage_summary as convex_get_usage_summary
)
from app.subscription.utility.price_config import get_price_info
import time

# Import from stripe_client
from app.subscription.utility.stripe_client import get_subscription_status as get_stripe_subscription_status

# Import config
from app.subscription.utility.price_config import PRICE_CONFIG

logger = logging.getLogger("subscription_service")

# Customer operations
async def create_customer(user_id: str, email: str, name: str = None) -> Dict[str, Any]:
    """
    Create a Stripe customer for a user.
    
    Args:
        user_id: The user's ID
        email: The user's email
        name: The user's name (optional)
        
    Returns:
        Dict with customer information
    """
    try:
        # create_stripe_customer is the imported get_or_create_customer function
        logger.info(f"Creating Stripe customer for user {user_id}")
        
        # Properly await the async function
        customer_id = await create_stripe_customer(user_id, email, name)
        
        return {
            "success": True,
            "message": "Customer created successfully",
            "customer_id": customer_id
        }
    except Exception as e:
        log_and_raise(f"Failed to create customer for user {user_id}", exc=e)

# Subscription operations
async def create_subscription(
    user_id: str, 
    plan_id: str, 
    payment_method_id: str, 
    interval: str = "monthly",
    trial_days: Optional[int] = None,
    coupon: Optional[str] = None,
    metadata: Optional[Dict[str, str]] = None
) -> Dict[str, Any]:
    """
    Create a subscription for a user with both flat and metered price items.
    Args:
        user_id: The user's ID
        plan_id: The plan ID (e.g., 'basic', 'pro')
        payment_method_id: The Stripe payment method ID
        interval: The billing interval ('monthly' or 'yearly')
        metadata: Optional metadata for the subscription
    Returns:
        Dict with subscription information
    """
    try:
        # Validate plan and interval
        price_info = validate_plan_and_interval(plan_id, interval)
        flat_price_id = price_info["flat_price_id"]
        metered_price_id = price_info["metered_price_id"]

        # Create metadata if not provided
        if metadata is None:
            metadata = {}
        # Add standard metadata
        metadata.update({
            "user_id": user_id,
            "plan_id": plan_id,
            "interval": interval,
            "source": "api"
        })
        # Create the subscription with both price IDs
        subscription = await create_stripe_subscription(
            user_id=user_id,
            payment_method_id=payment_method_id,
            flat_price_id=flat_price_id,
            metered_price_id=metered_price_id,
            metadata=metadata
        )
        # Format the response
        return {
            "subscription_id": subscription.id,
            "customer": subscription.customer,
            "status": subscription.status,
            "current_period_end": subscription.get("current_period_end"),
            "plan": plan_id,
            "interval": interval,
            "current_period_start": subscription.get("current_period_start")
        }
    except Exception as e:
        log_and_raise(f"Failed to create subscription for user {user_id}", exc=e)

async def cancel_subscription(
    user_id: str,
    cancel_at_period_end: bool = True,
    proration_behavior: Optional[str] = None,
    cancellation_reason: Optional[str] = None
) -> Dict[str, Any]:
    """
    Cancel a subscription for a user.
    
    Args:
        user_id: The user's ID
        cancel_at_period_end: Whether to cancel at the end of the current period
        proration_behavior: How to handle prorations
        cancellation_reason: Optional reason for cancellation
        
    Returns:
        Dict with cancellation information
    """
    try:
        subscription = await cancel_stripe_subscription(
            user_id=user_id,
            cancel_at_period_end=cancel_at_period_end,
            proration_behavior=proration_behavior,
            cancellation_reason=cancellation_reason
        )
        
        # Format the response
        return {
            "subscription_id": subscription.id,
            "status": subscription.status,
            "cancel_at_period_end": subscription.get("cancel_at_period_end"),
            "canceled_at": subscription.get("canceled_at"),
            "current_period_end": subscription.get("current_period_end")
        }
    except Exception as e:
        log_and_raise(f"Failed to cancel subscription for user {user_id}", exc=e)

async def update_payment_method(user_id: str, payment_method_id: str) -> Dict[str, Any]:
    """
    Update the payment method for a user's subscription.
    
    Args:
        user_id: The user's ID
        payment_method_id: The Stripe payment method ID
        
    Returns:
        Dict with payment method information
    """
    try:
        payment_method = await update_stripe_payment_method(user_id, payment_method_id)
        
        # Format the response
        pm_obj = payment_method["payment_method"]
        return {
            "payment_method_id": pm_obj.id,
            "customer": pm_obj.customer,
            "card": {
                "brand": pm_obj.card.brand,
                "last4": pm_obj.card.last4,
                "exp_month": pm_obj.card.exp_month,
                "exp_year": pm_obj.card.exp_year
            }
        }
    except Exception as e:
        log_and_raise(f"Failed to update payment method for user {user_id}", exc=e)

async def get_subscription_status(user_id: str) -> Dict[str, Any]:
    """
    Get the subscription status for a user.
    
    Args:
        user_id: The user's ID
        
    Returns:
        Dict with subscription status information
    """
    try:
        # get_stripe_subscription_status is now an async function
        return await get_stripe_subscription_status(user_id)
    except Exception as e:
        log_and_raise(f"Failed to get subscription status for user {user_id}", exc=e)


async def create_checkout_session(
    user_id: str,
    email: str,
    name: str,
    plan_id: str,
    return_url: str = None
) -> Dict[str, Any]:
    """
    Service wrapper to create a checkout session for a user using the Stripe payments module.
    """
    try:
        return await stripe_create_checkout_session(user_id, email, name, plan_id, return_url=return_url)
    except Exception as e:
        log_and_raise(f"Failed to create checkout session for user {user_id}", exc=e)

async def handle_webhook_event(event: Dict[str, Any]) -> Dict[str, Any]:
    """
    UNIFIED webhook event handler that delegates to the streamlined stripe_webhooks.py handlers.
    This is the SINGLE ENTRY POINT for all webhook events - uses price_config.py as source of truth.
    
    Args:
        event: The Stripe webhook event
        
    Returns:
        Dict with result of handling the event
    """
    try:
        event_type = event.get("type")
        logger.info(f"[subscription_service] Received webhook event: {event_type}")
        logger.debug(f"Event ID: {event.get('id')}, API Version: {event.get('api_version')}")
        
        # Delegate to the unified webhook handler which uses price_config.py as source of truth
        result = await handle_webhook_event_dict(event)
        
        logger.info(f"[subscription_service] Webhook event {event_type} processed with result: {result}")
        return result
        
    except Exception as e:
        logger.error(f"Failed to handle webhook event {event.get('type')}: {str(e)}")
        log_and_raise(f"Failed to handle webhook event: {event.get('type')}", exc=e)

# Usage operations
async def report_usage(
    user_id: str, 
    quantity: int = 1, 
    meter_name: str = "api_requests",
    timestamp: Optional[int] = None,
    rate_limiter = None,
    route: Optional[str] = None
) -> Dict[str, Any]:
    """
    Report usage for a user's subscription.
    - Only calls report_stripe_usage if overage delta > 0.
    """
    try:
        # Usage logging is now handled by middleware; do not log usage here
        now = timestamp or int(time.time())
        
        # Get subscription data
        subscription_data = await get_subscription_from_db(user_id)
        if not subscription_data:
            # No subscription found - treat as free tier user
            included_requests = 50  # Default free tier limit
            logger.info(f"[report_usage] No subscription found for user {user_id}, treating as free tier with {included_requests} requests")
        else:
            # Always use price_config.py for included_requests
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
                
                try:
                    plan_info = get_price_info(plan_key, interval_key)
                    included_requests = plan_info["included_requests"]
                except ValueError:
                    # If plan not found in config, use default free tier
                    included_requests = 50
                    logger.warning(f"[report_usage] Plan {plan_key} not found in config for user {user_id}, using default free tier limit")
                
                db_included_requests = subscription_data.get("includedRequests") or subscription_data.get("included_requests")
                if db_included_requests is not None and db_included_requests != included_requests:
                    logger.warning(f"[report_usage] Overriding included_requests from DB ({db_included_requests}) with config value ({included_requests}) for plan_id={plan_key}, interval={interval_key}")
            else:
                included_requests = 50  # Default free tier limit
                logger.info(f"[report_usage] No valid plan_id/interval for user {user_id}, using default free tier limit")
        
        # Fetch usage summary from Convex (client=None will use managed_http_client internally)
        usage_summary = await convex_get_usage_summary(user_id, None)
        usage = usage_summary.get("total", 0)
        overage = max(0, usage - included_requests)
        last_reported = await get_last_reported_overage(user_id, meter_name, None)
        delta = overage - (last_reported or 0)
        
        # Only call Stripe if there's an overage delta
        if delta > 0:
            result = await report_stripe_usage(user_id, meter_name, delta, timestamp)
            if result.get("success"):
                await set_last_reported_overage(user_id, meter_name, overage, None)
            return {
                "success": True,
                "message": f"Usage reported successfully: {quantity} units (overage: {delta})",
                "quantity": quantity,
                "usage_record_id": result.get("usage_record_id"),
                "overage": delta
            }
        
        # Otherwise, just return success for logging usage
        return {
            "success": True,
            "message": f"Usage reported successfully: {quantity} units (no overage)",
            "quantity": quantity,
            "overage": 0
        }
    except Exception as e:
        log_and_raise(f"Failed to report usage for user {user_id}", exc=e)

async def get_usage_summary(user_id: str, meter_name: str = "api_requests") -> Dict[str, Any]:
    """
    Get usage summary for a user.
    
    Args:
        user_id: The user's ID
        meter_name: The name of the meter to get usage for
        
    Returns:
        Dict with usage summary information
    """
    try:
        return await get_stripe_usage_summary(user_id, meter_name)
    except Exception as e:
        log_and_raise(f"Failed to get usage summary for user {user_id}", exc=e)

async def check_rate_limit(user_id: str, rate_limiter, route: str = None) -> Dict[str, Any]:
    """
    Check rate limit for a user.
    
    Args:
        user_id: The user's ID
        rate_limiter: The rate limiter instance
        route: Optional route name
        
    Returns:
        Dict with rate limit information
    """
    try:
        return await check_stripe_rate_limit(user_id, rate_limiter, route)
    except Exception as e:
        log_and_raise(f"Failed to check rate limit for user {user_id}", exc=e)

# Plan operations
async def create_customer_portal_session(user_id: str, email: str = None, return_url: Optional[str] = None) -> Dict[str, Any]:
    """
    Create a customer portal session for a user.
    
    CRITICAL: Uses the customer_id from the user's active subscription if available,
    to ensure the portal shows the correct subscription. Falls back to get_or_create_customer
    if no subscription exists.
    """
    if not user_id:
        logger.error("Cannot create portal session: user_id is empty")
        raise ValueError("User ID is required to create a portal session")
    if not email:
        logger.error("Cannot create portal session: email is required if customer needs to be created")
        raise ValueError("Email is required to create a customer portal session")
    try:
        logger.info(f"Creating portal session for user {user_id}")
        
        # CRITICAL FIX: First try to get customer_id from active subscription
        # This ensures portal shows the correct subscription even if customer lookup fails
        customer_id = None
        try:
            from app.convex_toolkit.api.stripe_convex import get_subscription_id_from_db
            from app.subscription.utility.stripe_client import _find_active_subscription_by_customer
            
            # Try to get subscription ID from Convex
            subscription_id = await get_subscription_id_from_db(user_id)
            if subscription_id:
                logger.info(f"Found subscription {subscription_id} for user {user_id}, retrieving customer_id")
                # Retrieve subscription to get customer_id
                subscription = await asyncio.to_thread(stripe.Subscription.retrieve, subscription_id)
                if subscription:
                    customer_id = subscription.customer
                    if isinstance(customer_id, dict):
                        customer_id = customer_id.get("id", customer_id)
                    logger.info(f"Using customer_id {customer_id} from subscription {subscription_id}")
            
            # If no subscription_id in Convex, try to find active subscription by customer
            if not customer_id:
                logger.info(f"No subscription_id in Convex for user {user_id}, checking by customer_id")
                existing_customer_id = await get_customer_id_from_db(user_id)
                if existing_customer_id:
                    subscription = await _find_active_subscription_by_customer(existing_customer_id)
                    if subscription:
                        customer_id = subscription.customer
                        if isinstance(customer_id, dict):
                            customer_id = customer_id.get("id", customer_id)
                        logger.info(f"Found active subscription for customer {existing_customer_id}, using customer_id {customer_id}")
        except Exception as e:
            logger.warning(f"Could not get customer_id from subscription for user {user_id}: {e}. Falling back to get_or_create_customer")
        
        # Fallback to get_or_create_customer if no subscription found
        if not customer_id:
            logger.info(f"No active subscription found for user {user_id}, using get_or_create_customer")
            customer_id = await create_stripe_customer(user_id, email)
        
        logger.info(f"Using Stripe customer {customer_id} for user {user_id}")
        # Set a default return URL if none is provided
        if not return_url:
            return_url = f"{FRONTEND_URL.rstrip('/')}/settings"
            logger.info(f"Using default return URL: {return_url}")
        else:
            logger.info(f"Using provided return URL: {return_url}")
        # Create the portal session
        logger.info(f"Creating Stripe portal session for customer {customer_id}")
        # Note: Stripe Customer Portal configuration is set in the Dashboard.
        # The portal allows plan switching but grays out "Continue" when current plan is selected.
        # This is a Stripe limitation - portal is designed for switching plans, not updating same plan.
        session = stripe.billing_portal.Session.create(
            customer=customer_id,
            return_url=return_url
        )
        logger.info(f"Successfully created portal session {session.id} for user {user_id}")
        return {
            "url": session.url,
            "session_id": session.id
        }
    except stripe.StripeError as e:
        error_msg = str(e)
        logger.error(f"Stripe error creating portal session for user {user_id}: {error_msg}")
        # Provide more helpful error messages for common issues
        if "No configuration provided" in error_msg or "default configuration has not been created" in error_msg:
            error_msg = (
                "Stripe Customer Portal is not configured. Please configure it in the Stripe Dashboard at "
                "https://dashboard.stripe.com/settings/billing/portal. "
                "Make sure to enable 'Allow customers to update subscriptions' in the portal settings."
            )
        log_and_raise(f"Failed to create customer portal session for user {user_id}: {error_msg}", exc=e)

def list_plans() -> Dict[str, Dict[str, Any]]:
    """
    List all available subscription plans with both monthly and yearly intervals.

    Returns:
        Dict with plan information for each interval
    """
    try:
        plans_response = {}
        for plan_id, plan_details in PRICE_CONFIG.items():
            plans_response[plan_id] = {"name": plan_id.capitalize()}
            for interval in ("monthly", "yearly"):
                if interval in plan_details:
                    plan = plan_details[interval]
                    
                    # Get values directly from the config
                    included_requests = plan.get("included_requests", 0)
                    overage_rate = plan.get("overage_rate", 0)
                    flat_fee = plan.get("flat_fee", 0)
                    
                    features = [
                        f"{included_requests} requests/{interval}",
                        f"${overage_rate:.3f} per additional request",
                        "Priority support" if plan_id == "pro" else "Basic support",
                        "All basic features" if plan_id == "pro" else "All content tools",
                        "Advanced AI Insights" if plan_id == "pro" else None
                    ]
                    # Remove None from features
                    features = [f for f in features if f is not None]
                    
                    # Create the plan response with both flat fee and metered components
                    plans_response[plan_id][interval] = {
                        "price_id": plan.get("flat_price_id"),  # Use flat_price_id as the main price_id
                        "product_id": plan.get("product_id"),
                        "currency": plan.get("currency"),
                        "interval": plan.get("interval"),
                        "amount": flat_fee,  # Use the flat fee amount
                        "included_requests": included_requests,
                        "overage": overage_rate,
                        "features": features,
                        "flat_price_id": plan.get("flat_price_id"),
                        "metered_price_id": plan.get("metered_price_id"),
                        "is_metered": True  # Indicate this is a metered plan
                    }

        return plans_response
    except Exception as e:
        log_and_raise("Failed to list plans", exc=e)
