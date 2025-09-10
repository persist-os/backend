"""
Stripe service orchestrator for HeyContent backend.
Delegates all logic to focused modules for customer, subscription, webhook, and utility logic.
ALWAYS uses price_config.py as the source of truth - NO HARDCODED VALUES.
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
    save_subscription_to_db,
    get_customer_id_from_db,
    update_subscription_in_db
)

# Import from stripe_customers
from app.subscription.customers.stripe_customers import get_or_create_customer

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
from app.subscription.payments.stripe_payments import create_checkout_session

# Import from stripe_utils
from app.subscription.utility.stripe_utils import extract_subscription_details, get_included_requests, get_default_plan_config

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
    Get current subscription status and quotas for a user using price_config.py as the source of truth.
    Implements a robust retrieval strategy:
    1. Try to get subscription from Convex DB
    2. If the subscription ID is invalid, try to find active subscriptions for the customer directly
    3. Fall back to Stripe direct lookup if Convex fails
    4. All quota/plan information comes from price_config.py
    """
    status = "inactive"
    tier = None
    current_period_end = None
    cancel_at_period_end = False
    stripe_customer_id = None
    plan_name = None
    is_subscribed = False
    
    # Get default plan configuration from price_config.py
    try:
        default_plan_id, default_interval, default_included_requests = get_default_plan_config()
        default_tier = f"{default_interval}_{default_plan_id}"
        default_plan_name = f"{default_plan_id.capitalize()} {default_interval.capitalize()}"
        logger.info(f"Using default plan configuration: {default_tier} with {default_included_requests} requests")
    except Exception as e:
        logger.error(f"Could not get default plan configuration: {e}")
        raise Exception("Invalid price_config.py - no valid plans found")
    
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

                    # --- DETERMINISTIC PLAN MAPPING using price_config.py ---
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

                    # Get the correct included_requests from price_config
                    try:
                        included_requests = get_included_requests(plan_id, interval)
                    except Exception as e:
                        logger.warning(f"Could not get included_requests for {plan_id}/{interval}, using default: {e}")
                        included_requests = default_included_requests
                    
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
                        included_requests=included_requests,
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
                                
                                # Get the correct included_requests from price_config
                                try:
                                    included_requests = get_included_requests(plan_id, interval)
                                except Exception as e:
                                    logger.warning(f"Could not get included_requests for {plan_id}/{interval}, using default: {e}")
                                    included_requests = default_included_requests
                                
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
                                    included_requests=included_requests,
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
                                    
                                    # Get the correct included_requests from price_config
                                    try:
                                        included_requests = get_included_requests(plan_id, interval)
                                    except Exception as e:
                                        logger.warning(f"Could not get included_requests for {plan_id}/{interval}, using default: {e}")
                                        included_requests = default_included_requests
                                    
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
                                        included_requests=included_requests,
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
        
        # Set final tier and plan_name if not already set
        if not tier:
            tier = default_tier
            plan_name = default_plan_name
        
        # Get quotas and price based on the determined tier using price_config.py
        plan_key = None
        interval_key = None
        if '_' in tier:
            interval_key, plan_key = tier.split('_', 1)
        else:
            plan_key = tier
            interval_key = default_interval
        
        # Build quotas structure from price_config.py - no hardcoded values
        quotas = {}
        price = None
        try:
            price_info = PRICE_CONFIG.get(plan_key, {}).get(interval_key, {})
            if price_info:
                included_requests = price_info.get('included_requests')
                overage_rate = price_info.get('overage_rate')
                currency = price_info.get('currency', 'usd')
                
                # Structure quotas as nested dictionaries as expected by the Pydantic model
                quotas = {
                    "api_requests": {
                        "included": included_requests,
                        "overage_rate": overage_rate,
                        "currency": currency
                    }
                }
                price = price_info.get('flat_fee')
            else:
                logger.warning(f"No price info found for plan_key={plan_key}, interval_key={interval_key}, using default")
                # Use default plan config from price_config.py
                default_price_info = PRICE_CONFIG.get(default_plan_id, {}).get(default_interval, {})
                quotas = {
                    "api_requests": {
                        "included": default_price_info.get('included_requests', default_included_requests),
                        "overage_rate": default_price_info.get('overage_rate', 0.025),
                        "currency": default_price_info.get('currency', 'usd')
                    }
                }
                price = default_price_info.get('flat_fee')
        except Exception as e:
            logger.error(f"Error building quotas structure: {str(e)}")
            # Use default plan config from price_config.py
            default_price_info = PRICE_CONFIG.get(default_plan_id, {}).get(default_interval, {})
            quotas = {
                "api_requests": {
                    "included": default_price_info.get('included_requests', default_included_requests),
                    "overage_rate": default_price_info.get('overage_rate', 0.025),
                    "currency": default_price_info.get('currency', 'usd')
                }
            }
            price = default_price_info.get('flat_fee')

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
        # Build fallback quotas using default plan from price_config.py
        try:
            default_plan_id, default_interval, default_included_requests = get_default_plan_config()
            default_price_info = PRICE_CONFIG.get(default_plan_id, {}).get(default_interval, {})
            fallback_quotas = {
                "api_requests": {
                    "included": default_price_info.get('included_requests', default_included_requests),
                    "overage_rate": default_price_info.get('overage_rate', 0.025),
                    "currency": default_price_info.get('currency', 'usd')
                }
            }
            fallback_tier = f"{default_interval}_{default_plan_id}"
            fallback_plan_name = f"{default_plan_id.capitalize()} {default_interval.capitalize()}"
        except Exception as config_error:
            logger.error(f"Could not get fallback config: {config_error}")
            # Absolute fallback if price_config.py is completely broken
            fallback_quotas = {
                "api_requests": {
                    "included": 0,
                    "overage_rate": 0,
                    "currency": "usd"
                }
            }
            fallback_tier = "unknown"
            fallback_plan_name = "Unknown Plan"
        
        return {
            "user_id": user_id,
            "status": "inactive",
            "is_subscribed": False,
            "plan_type": "none",  # No subscription = no plan
            "plan_name": "No Plan",
            "current_period_end": None,
            "cancel_at_period_end": False,
            "quotas": {
                "api_requests": {
                    "included": 0,
                    "overage_rate": 0,
                    "currency": "usd"
                }
            },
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


