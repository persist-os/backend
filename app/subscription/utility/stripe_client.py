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
                    # Primary approach: Get subscription directly by ID
                    loop = asyncio.get_running_loop()
                    subscription = await loop.run_in_executor(None, stripe.Subscription.retrieve, stripe_subscription_id)
                    status = subscription.status
                    is_subscribed = status in ['active', 'trialing', 'past_due']
                    
                    # Extract plan information
                    plan_id = subscription_data.get("planId")
                    if isinstance(plan_id, dict) and plan_id.get("_id"):
                        plan_id = plan_id.get("name").lower()
                    
                    # Map plan_id to SubscriptionPlanType value
                    if plan_id == "basic":
                        tier = "monthly_basic" if subscription_data.get("interval") != "yearly" else "yearly_basic"
                        plan_name = "Basic Monthly" if subscription_data.get("interval") != "yearly" else "Basic Yearly"
                    elif plan_id == "pro":
                        tier = "monthly_pro" if subscription_data.get("interval") != "yearly" else "yearly_pro"
                        plan_name = "Pro Monthly" if subscription_data.get("interval") != "yearly" else "Pro Yearly"
                    else:
                        # Default to monthly_basic if no valid plan is found
                        tier = "monthly_basic"
                        plan_name = "Basic Monthly"
                        
                    current_period_end = datetime.fromtimestamp(subscription.current_period_end)
                    cancel_at_period_end = subscription.cancel_at_period_end
                    
                    # Update Convex if data is outdated
                    if (subscription.current_period_end != subscription_data.get("current_period_end") or 
                        subscription.cancel_at_period_end != subscription_data.get("cancel_at_period_end") or
                        status != subscription_data.get("status")):
                        # update_subscription_in_db is synchronous
                        await update_subscription_in_db(stripe_subscription_id, {
                            "status": status,
                            "current_period_end": subscription.current_period_end,
                            "cancel_at_period_end": subscription.cancel_at_period_end
                        })
                        
                except stripe.error.InvalidRequestError as e:
                    # Subscription ID not found in Stripe - try fallback approach
                    error_msg = str(e).lower()
                    logger.warning(f"Subscription ID {stripe_subscription_id} not found in Stripe: {error_msg}")
                    
                    # Fallback: If we have customer ID, try to find active subscriptions
                    if stripe_customer_id:
                        try:
                            subscription = await _find_active_subscription_by_customer(stripe_customer_id)
                            if subscription:
                                # Update subscription ID in Convex
                                await _update_subscription_id_in_convex(user_id, subscription.id)
                                
                                # Extract subscription details
                                status = subscription.status
                                is_subscribed = status in ['active', 'trialing', 'past_due']
                                
                                # Determine plan tier from subscription items
                                if subscription.items and subscription.items.data:
                                    price_id = subscription.items.data[0].price.id
                                    tier, plan_name = _map_price_id_to_tier(price_id)
                                    
                                current_period_end = datetime.fromtimestamp(subscription.current_period_end)
                                cancel_at_period_end = subscription.cancel_at_period_end
                                
                                # Update Convex with the latest subscription data
                                await update_subscription_in_db(subscription.id, {
                                    "status": status,
                                    "current_period_end": subscription.current_period_end,
                                    "cancel_at_period_end": subscription.cancel_at_period_end
                                })
                                
                                logger.info(f"Successfully updated subscription data from Stripe for user {user_id}")
                            else:
                                # No active subscription found for customer
                                logger.info(f"No active subscription found for customer {stripe_customer_id}")
                                # Fall back to Convex data but mark as inactive
                                status = "inactive"
                                is_subscribed = False
                                tier = subscription_data.get("planId", "monthly_basic")
                                if isinstance(tier, dict) and tier.get("_id"):
                                    tier = tier.get("name", "monthly_basic").lower()
                                current_period_end = subscription_data.get("currentPeriodEnd")
                                if current_period_end:
                                    current_period_end = datetime.fromtimestamp(current_period_end)
                                cancel_at_period_end = False  # Ensure subscription is marked as inactive
                                
                                # Update Convex to reflect inactive status
                                await update_subscription_in_db(stripe_subscription_id, {
                                    "status": "inactive",
                                    "cancel_at_period_end": False
                                })
                        except stripe.error.StripeError as stripe_err:
                            logger.error(f"Stripe error finding subscription for customer {stripe_customer_id}: {str(stripe_err)}")
                            status = "inactive"
                            is_subscribed = False
                            tier = "monthly_basic"
                            plan_name = "Basic Monthly"
                            cancel_at_period_end = False
                    else:
                        # No customer ID available, try to get it from Stripe by email
                        try:
                            # Try to get customer ID from Stripe using email
                            customer_id = await get_customer_id_from_db(user_id)
                            if customer_id:
                                # Found customer ID, try to find active subscriptions
                                subscription = await _find_active_subscription_by_customer(customer_id)
                                if subscription:
                                    # Update subscription ID in Convex
                                    await _update_subscription_id_in_convex(user_id, subscription.id)
                                    
                                    # Extract subscription details
                                    status = subscription.status
                                    is_subscribed = status in ['active', 'trialing', 'past_due']
                                    
                                    # Determine plan tier from subscription items
                                    if subscription.items and subscription.items.data:
                                        price_id = subscription.items.data[0].price.id
                                        tier, plan_name = _map_price_id_to_tier(price_id)
                                        
                                    current_period_end = datetime.fromtimestamp(subscription.current_period_end)
                                    cancel_at_period_end = subscription.cancel_at_period_end
                                    
                                    # Update Convex with the latest subscription data
                                    await save_subscription_to_db(
                                        user_id=user_id,
                                        stripe_subscription_id=subscription.id,
                                        stripe_customer_id=customer_id,
                                        status=status,
                                        current_period_start=subscription.current_period_start,
                                        current_period_end=subscription.current_period_end,
                                        cancel_at_period_end=subscription.cancel_at_period_end,
                                        plan_id=tier.split('_')[1] if '_' in tier else 'basic',
                                        interval=tier.split('_')[0] if '_' in tier else 'monthly'
                                    )
                                    
                                    logger.info(f"Successfully created subscription data in Convex for user {user_id}")
                                else:
                                    # No active subscription found for customer
                                    logger.info(f"No active subscription found for customer {customer_id}")
                                    status = "inactive"
                                    is_subscribed = False
                                    tier = "monthly_basic"
                                    plan_name = "Basic Monthly"
                                    cancel_at_period_end = False
                            else:
                                # No customer ID available, mark as inactive
                                logger.warning(f"No Stripe customer ID found for user {user_id}")
                                status = "inactive"
                                is_subscribed = False
                                tier = "monthly_basic"
                                plan_name = "Basic Monthly"
                                cancel_at_period_end = False
                        except Exception as e:
                            logger.error(f"Error getting customer ID for user {user_id}: {str(e)}")
                            status = "inactive"
                            is_subscribed = False
                            tier = "monthly_basic"
                            plan_name = "Basic Monthly"
                            cancel_at_period_end = False
                        
                except Exception as e:
                    # Handle other Stripe API errors
                    logger.error(f"Error retrieving subscription from Stripe: {str(e)}")
                    # Fall back to Convex data
                    status = subscription_data.get("status", "inactive")
                    is_subscribed = status in ['active', 'trialing', 'past_due']
                    tier = subscription_data.get("planId", "monthly_basic")
                    if isinstance(tier, dict) and tier.get("_id"):
                        tier = tier.get("name", "monthly_basic").lower()
                        
                    # Map plan_id to plan_name
                    if tier == "basic" or tier == "monthly_basic":
                        plan_name = "Basic Monthly"
                    elif tier == "pro" or tier == "monthly_pro":
                        plan_name = "Pro Monthly"
                    elif tier == "yearly_basic":
                        plan_name = "Basic Yearly"
                    elif tier == "yearly_pro":
                        plan_name = "Pro Yearly"
                    else:
                        plan_name = "Basic Monthly"
                        
                    current_period_end = subscription_data.get("currentPeriodEnd")
                    if current_period_end:
                        current_period_end = datetime.fromtimestamp(current_period_end)
                    cancel_at_period_end = subscription_data.get("cancelAtPeriodEnd", False)
        else:
            # No subscription data from Convex, try to get customer ID and check Stripe directly
            try:
                # Try to get customer ID from Stripe using email
                customer_id = await get_customer_id_from_db(user_id)
                if customer_id:
                    # Found customer ID, try to find active subscriptions
                    subscription = await _find_active_subscription_by_customer(customer_id)
                    if subscription:
                        # Update subscription ID in Convex
                        await _update_subscription_id_in_convex(user_id, subscription.id)
                        
                        # Extract subscription details
                        status = subscription.status
                        is_subscribed = status in ['active', 'trialing', 'past_due']
                        
                        # Determine plan tier from subscription items
                        if subscription.items and subscription.items.data:
                            price_id = subscription.items.data[0].price.id
                            tier, plan_name = _map_price_id_to_tier(price_id)
                            
                        current_period_end = datetime.fromtimestamp(subscription.current_period_end)
                        cancel_at_period_end = subscription.cancel_at_period_end
                        
                        # Update Convex with the latest subscription data
                        await save_subscription_to_db(
                            user_id=user_id,
                            stripe_subscription_id=subscription.id,
                            stripe_customer_id=customer_id,
                            status=status,
                            current_period_start=subscription.current_period_start,
                            current_period_end=subscription.current_period_end,
                            cancel_at_period_end=subscription.cancel_at_period_end,
                            plan_id=tier.split('_')[1] if '_' in tier else 'basic',
                            interval=tier.split('_')[0] if '_' in tier else 'monthly'
                        )
                        
                        logger.info(f"Successfully created subscription data in Convex for user {user_id}")
                    else:
                        # No active subscription found for customer
                        logger.info(f"No active subscription found for customer {customer_id}")
                        status = "inactive"
                        is_subscribed = False
                        tier = "monthly_basic"
                        plan_name = "Basic Monthly"
                        cancel_at_period_end = False
                else:
                    # No customer ID available, mark as inactive
                    logger.warning(f"No Stripe customer ID found for user {user_id}")
                    status = "inactive"
                    is_subscribed = False
                    tier = "monthly_basic"
                    plan_name = "Basic Monthly"
                    cancel_at_period_end = False
            except Exception as e:
                logger.error(f"Error getting customer ID for user {user_id}: {str(e)}")
                status = "inactive"
                is_subscribed = False
                tier = "monthly_basic"
                plan_name = "Basic Monthly"
                cancel_at_period_end = False
        
        # Get quotas based on the determined tier
        quotas = PRICE_CONFIG.get(tier, {}).get("quotas", {})
        
        return {
            "user_id": user_id,
            "status": status,
            "is_subscribed": is_subscribed,
            "plan_type": tier,
            "plan_name": plan_name,
            "current_period_end": current_period_end,
            "cancel_at_period_end": cancel_at_period_end,
            "quotas": quotas
        }
    except Exception as e:
        logger.error(f"Error getting subscription status: {str(e)}")
        return {
            "user_id": user_id,
            "status": "inactive",
            "is_subscribed": False,
            "plan_type": "monthly_basic",
            "plan_name": "Basic Monthly",
            "current_period_end": None,
            "cancel_at_period_end": False,
            "quotas": PRICE_CONFIG.get("monthly_basic", {}).get("quotas", {})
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
    Map a Stripe price ID to a subscription tier and plan name.
    
    Args:
        price_id: The Stripe price ID
        
    Returns:
        Tuple of (subscription_tier, plan_name)
    """
    # Map from the known price IDs to tiers and plan names
    price_mapping = {
        "price_1RPSD8HUK9gLy34mXfLOgdgB": ("monthly_basic", "Basic Monthly"),  # Basic plan ($15)
        "price_1RPSDCHUK9gLy34mNjjBT53L": ("monthly_pro", "Pro Monthly")      # Pro plan ($25)
    }
    
    # Add yearly plans
    price_mapping["price_1RPSDgHUK9gLy34mUVZcXYZ"] = ("yearly_basic", "Basic Yearly")  # Basic yearly plan
    price_mapping["price_1RPSDkHUK9gLy34mabcDEF"] = ("yearly_pro", "Pro Yearly")      # Pro yearly plan
    
    # Return the mapped tier and plan name or default to monthly_basic
    return price_mapping.get(price_id, ("monthly_basic", "Basic Monthly"))