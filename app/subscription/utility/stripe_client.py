"""
Stripe service orchestrator for HeyContent backend.
Delegates all logic to focused modules for customer, subscription, webhook, and utility logic.
"""
from datetime import datetime
import logging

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

def get_subscription_status(user_id: str):
    """
    Get current subscription status and quotas for a user.
    """
    try:
        # get_subscription_from_db is a synchronous function
        subscription_data = get_subscription_from_db(user_id)
        tier = "free"
        status = "inactive"
        current_period_end = None
        cancel_at_period_end = False
        if subscription_data:
            stripe_subscription_id = subscription_data.get("stripeSubscriptionId")
            if stripe_subscription_id:
                try:
                    import stripe
                    subscription = stripe.Subscription.retrieve(stripe_subscription_id)
                    status = subscription.status
                    if status == "active":
                        plan_id = subscription_data.get("planId")
                        if isinstance(plan_id, dict) and plan_id.get("_id"):
                            plan_id = plan_id.get("name").lower()
                        
                        # Map plan_id to SubscriptionPlanType value
                        if plan_id == "basic":
                            tier = "monthly_basic" if subscription_data.get("interval") != "yearly" else "yearly_basic"
                        elif plan_id == "pro":
                            tier = "monthly_pro" if subscription_data.get("interval") != "yearly" else "yearly_pro"
                        else:
                            # Default to monthly_basic if no valid plan is found
                            tier = "monthly_basic"
                        current_period_end = datetime.fromtimestamp(subscription.current_period_end)
                        cancel_at_period_end = subscription.cancel_at_period_end
                        if (subscription.current_period_end != subscription_data.get("current_period_end") or 
                            subscription.cancel_at_period_end != subscription_data.get("cancel_at_period_end") or
                            status != subscription_data.get("status")):
                            # update_subscription_in_db is synchronous
                            update_subscription_in_db(stripe_subscription_id, {
                                "status": status,
                                "current_period_end": subscription.current_period_end,
                                "cancel_at_period_end": subscription.cancel_at_period_end
                            })
                except Exception as e:
                    logger.error(f"Error retrieving subscription from Stripe: {str(e)}")
                    status = subscription_data.get("status", "inactive")
                    tier = subscription_data.get("planId", "free")
                    if isinstance(tier, dict) and tier.get("_id"):
                        tier = tier.get("name", "free").lower()
                    current_period_end = subscription_data.get("currentPeriodEnd")
                    if current_period_end:
                        current_period_end = datetime.fromtimestamp(current_period_end)
                    cancel_at_period_end = subscription_data.get("cancelAtPeriodEnd", False)
        quotas = PRICE_CONFIG.get(tier, {}).get("quotas", {})
        return {
            "user_id": user_id,
            "status": status,
            "plan_type": tier,
            "current_period_end": current_period_end,
            "cancel_at_period_end": cancel_at_period_end,
            "quotas": quotas
        }
    except Exception as e:
        logger.error(f"Error getting subscription status: {str(e)}")
        return {
            "user_id": user_id,
            "status": "inactive",
            "plan_type": "free",
            "quotas": PRICE_CONFIG.get("free", {}).get("quotas", {})
        }