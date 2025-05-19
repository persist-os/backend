"""
Stripe webhook event handling and Convex DB sync.
"""
# Import stripe_init first to ensure API key is set
from app.subscription.utility import stripe_init
import stripe
from fastapi import HTTPException
from app.subscription.utility.stripe_utils import get_plan_interval_from_price_id, log_and_raise
from app.convex_toolkit.api.stripe_convex import (
    save_subscription_to_db, update_subscription_in_db, get_user_id_from_subscription
)
import logging
import time
from datetime import datetime

logger = logging.getLogger("stripe_webhooks")

async def handle_webhook_event(payload: bytes, signature_header: str, webhook_secret: str) -> dict:
    try:
        event = stripe.Webhook.construct_event(
            payload, signature_header, webhook_secret
        )
        event_data = event.data.object
        event_type = event.type
        logger.info(f"Processing Stripe webhook event: {event_type}")
        if event_type == "checkout.session.completed":
            customer_id = event_data.customer
            subscription_id = event_data.subscription
            user_id = event_data.client_reference_id or event_data.metadata.get("user_id")
            if not user_id:
                logger.error("No user_id found in checkout session")
                return {"status": "error", "message": "No user_id found"}
            subscription = stripe.Subscription.retrieve(subscription_id)
            price_id = subscription.items.data[0].price.id
            plan_id, interval = get_plan_interval_from_price_id(price_id)
            result = await save_subscription_to_db(
                user_id=user_id,
                stripe_subscription_id=subscription_id,
                stripe_customer_id=customer_id,
                status=subscription.status,
                current_period_start=subscription.current_period_start,
                current_period_end=subscription.current_period_end,
                cancel_at_period_end=subscription.cancel_at_period_end,
                plan_id=plan_id,
                interval=interval
            )
            if not result.get("success"):
                logger.warning(f"Failed to save subscription to Convex: {result.get('error')}")
            logger.info(f"Checkout completed for user {user_id}, subscription {subscription_id}, plan {plan_id}")
        elif event_type == "customer.subscription.updated":
            subscription_id = event_data.id
            status = event_data.status
            user_id = await get_user_id_from_subscription(subscription_id)
            if not user_id:
                logger.error(f"No user found for subscription {subscription_id}")
                return {"status": "error", "message": "No user found for subscription"}
            result = await update_subscription_in_db(
                subscription_id=subscription_id,
                data={
                    "status": status,
                    "current_period_start": event_data.current_period_start,
                    "current_period_end": event_data.current_period_end,
                    "cancel_at_period_end": event_data.cancel_at_period_end
                }
            )
            if not result.get("success"):
                logger.warning(f"Failed to update subscription in Convex: {result.get('error')}")
            logger.info(f"Subscription updated for user {user_id}, new status: {status}")
        elif event_type == "customer.subscription.deleted":
            subscription_id = event_data.id
            user_id = await get_user_id_from_subscription(subscription_id)
            if not user_id:
                logger.error(f"No user found for subscription {subscription_id}")
                return {"status": "error", "message": "No user found for subscription"}
            result = await update_subscription_in_db(
                subscription_id=subscription_id,
                data={
                    "status": "canceled",
                    "cancel_at_period_end": False
                }
            )
            if not result.get("success"):
                logger.warning(f"Failed to update subscription in Convex: {result.get('error')}")
            logger.info(f"Subscription canceled for user {user_id}")
        elif event_type == "invoice.payment_succeeded":
            invoice = event_data
            subscription_id = invoice.subscription
            if subscription_id:
                user_id = await get_user_id_from_subscription(subscription_id)
                if not user_id:
                    logger.error(f"No user found for subscription {subscription_id}")
                    return {"status": "error", "message": "No user found for subscription"}
                result = await update_subscription_in_db(
                    subscription_id=subscription_id,
                    data={
                        "status": "active",
                        "last_payment_date": int(time.time())
                    }
                )
                if not result.get("success"):
                    logger.warning(f"Failed to update subscription in Convex: {result.get('error')}")
                logger.info(f"Payment succeeded for user {user_id}, subscription {subscription_id}")
        elif event_type == "invoice.payment_failed":
            invoice = event_data
            subscription_id = invoice.subscription
            if subscription_id:
                user_id = await get_user_id_from_subscription(subscription_id)
                if not user_id:
                    logger.error(f"No user found for subscription {subscription_id}")
                    return {"status": "error", "message": "No user found for subscription"}
                result = await update_subscription_in_db(
                    subscription_id=subscription_id,
                    data={
                        "status": "past_due"
                    }
                )
                if not result.get("success"):
                    logger.warning(f"Failed to update subscription in Convex: {result.get('error')}")
                logger.info(f"Payment failed for user {user_id}, subscription {subscription_id}")
        return {"status": "success"}
    except stripe.error.SignatureVerificationError as e:
        log_and_raise("Invalid webhook signature", exc=e)
    except Exception as e:
        log_and_raise("Error processing webhook", exc=e)
