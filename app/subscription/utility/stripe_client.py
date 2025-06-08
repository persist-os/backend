"""
Stripe service orchestrator for HeyContent backend.
Delegates all logic to focused modules for customer, subscription, webhook, and utility logic.
"""
from datetime import datetime
from typing import Optional
import stripe
import logging
import asyncio

# Import utility functions
from app.subscription.utility.price_config import PRICE_CONFIG
from app.convex_toolkit.api.stripe_convex import (
    get_subscription_from_db,
    update_subscription_in_db,
    get_subscription_item_id,
    get_customer_id_from_db,
    save_subscription_to_db
)

# Import from stripe_customers
from app.subscription.customers.stripe_customers import get_or_create_customer, attach_and_set_default_payment_method

# Import from stripe_subscriptions
from app.subscription.stripe_subscriptions import (
    create_subscription, 
    cancel_subscription, 
    update_payment_method, 
)

# Import from stripe_usage
from app.subscription.usage.stripe_usage import (
    report_usage,
    get_usage_summary,
    check_rate_limit
)

# Import from stripe_payments
from app.subscription.payments.stripe_payments import (
    create_checkout_session,
    handle_payment_webhook as handle_webhook_event
)

# Import from stripe_webhooks
from app.subscription.webhooks.stripe_webhooks import handle_webhook_event as handle_webhook_event_direct

# Import from convex
from app.convex_toolkit.api.stripe_convex import get_subscription_from_db, update_subscription_in_db

# Import config
from app.subscription.utility.price_config import PRICE_CONFIG

# Import from stripe_utils
from app.subscription.utility.stripe_utils import extract_subscription_details

logger = logging.getLogger("stripe_client")

async def create_customer(user_id: str, email: str):
    """
    Orchestrate customer creation or retrieval.
    """
    return await get_or_create_customer(user_id, email)

# Re-export main subscription functions from stripe_subscriptions
# create_subscription, cancel_subscription, update_payment_method, report_usage

# Re-export webhook handler
# handle_webhook_event

async def get_subscription_status(user_id: str):
    """
    Get current subscription status and quotas for a user.
    Implements a robust retrieval strategy:
    1. Try to get subscription from Convex DB
    2. If the subscription ID is invalid, try to find active subscriptions for the customer directly
    3. Fall back to Stripe direct lookup if Convex fails
    """
    status = "inactive"
    tier = "monthly_basic"
    current_period_end = None
    cancel_at_period_end = False
    stripe_customer_id = None
    plan_name = "Basic Monthly"
    is_subscribed = False
    
    try:
        # First try to get subscription data from Convex
        subscription_data = None
        try:
            subscription_data = await get_subscription_from_db(user_id)
            if subscription_data:
                logger.info(f"Found subscription data in Convex for user {user_id}")
        except Exception as convex_error:
            logger.warning(f"Failed to get subscription from Convex for user {user_id}: {str(convex_error)}")
            # Continue with direct Stripe lookup
        
        # If we have subscription data from Convex, try to use it
        if subscription_data:
            # Extract customer ID for potential fallback
            stripe_customer_id = subscription_data.get("stripeCustomerId")
            
            # Try to get subscription using the stored subscription ID
            stripe_subscription_id = subscription_data.get("stripeSubscriptionId")
            if stripe_subscription_id:
                try:
                    loop = asyncio.get_running_loop()
                    subscription = await loop.run_in_executor(None, stripe.Subscription.retrieve, stripe_subscription_id)
                    details = extract_subscription_details(subscription)
                    status = details["status"]
                    is_subscribed = status in ["active", "trialing", "past_due"]
                    current_period_end = datetime.fromtimestamp(details["current_period_end"]) if details["current_period_end"] else None
                    cancel_at_period_end = details["cancel_at_period_end"]

                    # --- DETERMINISTIC PLAN MAPPING ---
                    price_id = details["price_id"]
                    logger.info(f"[get_subscription_status] Stripe price_id: {price_id}")
                    from app.subscription.utility.stripe_utils import resolve_plan_details
                    try:
                        plan_id, interval = await resolve_plan_details(price_id)
                        logger.info(f"[get_subscription_status] Resolved plan_id: {plan_id}, interval: {interval} from price_id: {price_id}")
                    except Exception as e:
                        logger.error(f"[get_subscription_status] Failed to resolve plan_id for price_id={price_id}: {e}")
                        raise
                    tier = f"{interval}_{plan_id}"
                    plan_name = f"{plan_id.capitalize()} {interval.capitalize()}"

                    # Update Convex with the latest subscription data
                    await save_subscription_to_db(
                        user_id=user_id,
                        stripe_subscription_id=stripe_subscription_id,
                        stripe_customer_id=stripe_customer_id,
                        status=status,
                        current_period_start=details["current_period_start"],
                        current_period_end=details["current_period_end"],
                        cancel_at_period_end=details["cancel_at_period_end"],
                        plan_id=tier,
                        interval=interval,
                        price_id=None,
                        included_requests=100,
                        used_requests=0,
                        subscription_item_id=None
                    )
                    
                except Exception as e:
                    logger.error(f"Error retrieving subscription from Stripe: {str(e)}")
                    # Fallback: If we have customer ID, try to find active subscriptions
                    if stripe_customer_id:
                        try:
                            subscription = await _find_active_subscription_by_customer(stripe_customer_id)
                            if subscription:
                                await _update_subscription_id_in_convex(user_id, subscription.id)
                                status = subscription.status
                                is_subscribed = status in ['active', 'trialing', 'past_due']
                                if subscription.items and subscription.items.data:
                                    price_id = subscription.items.data[0].price.id
                                    logger.info(f"[get_subscription_status] Fallback Stripe price_id: {price_id}")
                                    from app.subscription.utility.stripe_utils import resolve_plan_details
                                    try:
                                        plan_id, interval = await resolve_plan_details(price_id)
                                        logger.info(f"[get_subscription_status] Fallback resolved plan_id: {plan_id}, interval: {interval} from price_id: {price_id}")
                                    except Exception as e:
                                        logger.error(f"[get_subscription_status] Fallback failed to resolve plan_id for price_id={price_id}: {e}")
                                        raise
                                    tier = f"{interval}_{plan_id}"
                                    plan_name = f"{plan_id.capitalize()} {interval.capitalize()}"
                                else:
                                    logger.error("[get_subscription_status] No subscription items found for fallback subscription.")
                                    raise Exception("No subscription items found for fallback subscription.")
                                current_period_end = datetime.fromtimestamp(subscription.current_period_end)
                                cancel_at_period_end = subscription.cancel_at_period_end
                                await save_subscription_to_db(
                                    user_id=user_id,
                                    stripe_subscription_id=subscription.id,
                                    stripe_customer_id=stripe_customer_id,
                                    status=status,
                                    current_period_start=subscription.current_period_start,
                                    current_period_end=subscription.current_period_end,
                                    cancel_at_period_end=subscription.cancel_at_period_end,
                                    plan_id=tier,
                                    interval=interval,
                                    price_id=None,
                                    included_requests=100,
                                    used_requests=0,
                                    subscription_item_id=None
                                )
                                logger.info(f"Successfully updated subscription data from Stripe for user {user_id}")
                            else:
                                logger.info(f"No active subscription found for customer {stripe_customer_id}")
                                raise Exception("No active subscription found for customer.")
                        except stripe.error.StripeError as stripe_err:
                            logger.error(f"Stripe error finding subscription for customer {stripe_customer_id}: {str(stripe_err)}")
                            raise
                    else:
                        try:
                            customer_id = await get_customer_id_from_db(user_id)
                            if customer_id:
                                subscription = await _find_active_subscription_by_customer(customer_id)
                                if subscription:
                                    await _update_subscription_id_in_convex(user_id, subscription.id)
                                    status = subscription.status
                                    is_subscribed = status in ['active', 'trialing', 'past_due']
                                    if subscription.items and subscription.items.data:
                                        price_id = subscription.items.data[0].price.id
                                        logger.info(f"[get_subscription_status] Fallback2 Stripe price_id: {price_id}")
                                        from app.subscription.utility.stripe_utils import resolve_plan_details
                                        try:
                                            plan_id, interval = await resolve_plan_details(price_id)
                                            logger.info(f"[get_subscription_status] Fallback2 resolved plan_id: {plan_id}, interval: {interval} from price_id: {price_id}")
                                        except Exception as e:
                                            logger.error(f"[get_subscription_status] Fallback2 failed to resolve plan_id for price_id={price_id}: {e}")
                                            raise
                                        tier = f"{interval}_{plan_id}"
                                        plan_name = f"{plan_id.capitalize()} {interval.capitalize()}"
                                    else:
                                        logger.error("[get_subscription_status] No subscription items found for fallback2 subscription.")
                                        raise Exception("No subscription items found for fallback2 subscription.")
                                    current_period_end = datetime.fromtimestamp(subscription.current_period_end)
                                    cancel_at_period_end = subscription.cancel_at_period_end
                                    await save_subscription_to_db(
                                        user_id=user_id,
                                        stripe_subscription_id=subscription.id,
                                        stripe_customer_id=customer_id,
                                        status=status,
                                        current_period_start=subscription.current_period_start,
                                        current_period_end=subscription.current_period_end,
                                        cancel_at_period_end=subscription.cancel_at_period_end,
                                        plan_id=tier,
                                        interval=interval,
                                        price_id=None,
                                        included_requests=100,
                                        used_requests=0,
                                        subscription_item_id=None
                                    )
                                    logger.info(f"Successfully created subscription data in Convex for user {user_id}")
                                else:
                                    logger.info(f"No active subscription found for customer {customer_id}")
                                    raise Exception("No active subscription found for customer.")
                            else:
                                logger.warning(f"No Stripe customer ID found for user {user_id}")
                                raise Exception("No Stripe customer ID found for user.")
                        except Exception as e:
                            logger.error(f"Error getting customer ID for user {user_id}: {str(e)}")
                            raise
                except Exception as e:
                    logger.error(f"Error retrieving subscription from Stripe: {str(e)}")
                    raise
        
        # Get quotas and price based on the determined tier
        # Determine plan and interval for price lookup
        plan_key = None
        interval_key = None
        if '_' in tier:
            interval_key, plan_key = tier.split('_', 1)
        else:
            plan_key = tier
            interval_key = 'monthly'
        
        # Build quotas structure properly - quotas should be Dict[str, Dict[str, Any]]
        quotas = {}
        price = None
        try:
            price_info = PRICE_CONFIG.get(plan_key, {}).get(interval_key, {})
            if price_info:
                included_requests = price_info.get('included_requests', 0)
                overage_rate = price_info.get('overage_rate', 0)
                
                # Check if DB has different included_requests value and log warning
                if subscription_data:
                    db_included_requests = subscription_data.get("includedRequests") or subscription_data.get("included_requests")
                    if db_included_requests is not None and db_included_requests != included_requests:
                        logger.warning(f"[get_subscription_status] DB included_requests ({db_included_requests}) differs from config ({included_requests}) for plan_id={plan_key}, interval={interval_key}")
                
                # Structure quotas as nested dictionaries as expected by the Pydantic model
                quotas = {
                    "api_requests": {
                        "included": included_requests,
                        "overage_rate": overage_rate,
                        "currency": price_info.get('currency', 'usd')
                    }
                }
                price = price_info.get('flat_fee')
            else:
                # No price info found, use fallback
                quotas = {
                    "api_requests": {
                        "included": 100,
                        "overage_rate": 0.025,
                        "currency": "usd"
                    }
                }
        except Exception as e:
            logger.error(f"Error building quotas structure: {str(e)}")
            # Fallback quotas structure
            quotas = {
                "api_requests": {
                    "included": 100,
                    "overage_rate": 0.025,
                    "currency": "usd"
                }
            }
            price = None

        return {
            "user_id": user_id,
            "status": status,
            "is_subscribed": is_subscribed,
            "plan_type": tier,
            "plan_name": plan_name,
            "current_period_end": current_period_end,
            "cancel_at_period_end": cancel_at_period_end,
            "quotas": quotas,
            "price": price
        }
    except Exception as e:
        logger.error(f"Error getting subscription status: {str(e)}")
        # Build fallback quotas structure properly
        fallback_quotas = {
            "api_requests": {
                "included": 100,
                "overage_rate": 0.025,
                "currency": "usd"
            }
        }
        return {
            "user_id": user_id,
            "status": "inactive",
            "is_subscribed": False,
            "plan_type": "monthly_basic",
            "plan_name": "Basic Monthly",
            "current_period_end": None,
            "cancel_at_period_end": False,
            "quotas": fallback_quotas,
            "price": None
        }


async def _find_active_subscription_by_customer(customer_id: str) -> Optional[stripe.Subscription]:
    """
    Find active subscriptions for a customer directly from Stripe.
    This is a fallback mechanism when the stored subscription ID is invalid.
    
    Args:
        customer_id: The Stripe customer ID
        
    Returns:
        The active subscription object or None if not found
    """
    try:
        # List all subscriptions for the customer - include all statuses, not just active
        loop = asyncio.get_running_loop()
        subscriptions = await loop.run_in_executor(
            None,
            lambda: stripe.Subscription.list(customer=customer_id, limit=10)
        )
        
        logger.info(f"Found {len(subscriptions.data) if subscriptions else 0} subscriptions for customer {customer_id}")
        
        # First try to find an active subscription
        for sub in subscriptions.data if subscriptions else []:
            if sub.status == 'active' or sub.status == 'trialing':
                logger.info(f"Found active subscription {sub.id} for customer {customer_id}")
                return sub
                
        # If no active subscription, return the most recent one regardless of status
        if subscriptions and subscriptions.data:
            logger.info(f"No active subscription found, using most recent subscription {subscriptions.data[0].id}")
            return subscriptions.data[0]
            
        logger.warning(f"No subscriptions found for customer {customer_id}")
        return None
    except Exception as e:
        logger.error(f"Error finding subscriptions for customer {customer_id}: {str(e)}")
        return None


async def _update_subscription_id_in_convex(user_id: str, subscription_id: str) -> bool:
    """
    Update the subscription ID in Convex database.
    This is called when we find a valid subscription but the stored ID was invalid.
    
    Args:
        subscription_id: The new Stripe subscription ID
    Returns:
        True if update was successful, False otherwise
    """
    try:
        await update_subscription_in_db(subscription_id, {"stripeSubscriptionId": subscription_id})
        logger.info(f"Updated subscription ID in Convex to {subscription_id}")
        return True
    except Exception as e:
        logger.error(f"Error updating subscription ID in Convex: {str(e)}")
        return False


def _map_price_id_to_tier(price_id: str) -> tuple:
    """
    Map a Stripe price ID to a subscription tier and plan name using PRICE_CONFIG only.
    Args:
        price_id: The Stripe price ID
    Returns:
        Tuple of (subscription_tier, plan_name), or (None, None) if not found
    """
    for plan, intervals in PRICE_CONFIG.items():
        for interval, info in intervals.items():
            if info.get("flat_price_id") == price_id:
                tier = f"{interval}_{plan}"
                plan_name = f"{plan.capitalize()} {interval.capitalize()}"
                return tier, plan_name
            if info.get("metered_price_id") == price_id:
                tier = f"{interval}_{plan}"
                plan_name = f"{plan.capitalize()} {interval.capitalize()} (Metered)"
                return tier, plan_name
    logger.error(f"Unknown price_id: {price_id} (not found in PRICE_CONFIG)")
    return None, None


def get_normalized_plan_id_from_price_id(price_id: str) -> str:
    """
    Deterministically resolve normalized plan_id (e.g., 'monthly_pro') from a Stripe price_id using PRICE_CONFIG only.
    Raises ValueError if not found.
    """
    for plan, intervals in PRICE_CONFIG.items():
        for interval, info in intervals.items():
            if info.get("flat_price_id") == price_id or info.get("metered_price_id") == price_id:
                return f"{interval}_{plan}"
    raise ValueError(f"Unknown price_id: {price_id} (not found in PRICE_CONFIG)")


def get_normalized_plan_id_from_lookup_key(lookup_key: str) -> str:
    """
    Deterministically resolve normalized plan_id (e.g., 'monthly_pro') from a Stripe lookup_key using PRICE_CONFIG only.
    Raises ValueError if not found.
    """
    for plan, intervals in PRICE_CONFIG.items():
        for interval, info in intervals.items():
            if info.get("lookup_key") == lookup_key:
                return f"{interval}_{plan}"
    raise ValueError(f"Unknown lookup_key: {lookup_key} (not found in PRICE_CONFIG)")