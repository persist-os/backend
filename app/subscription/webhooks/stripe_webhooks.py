"""
Stripe webhook event handling and Convex DB sync.
This module handles all Stripe webhook events and syncs data to Convex DB.
"""
# Import stripe_init first to ensure API key is set
from app.subscription.utility import stripe_init
import stripe
import asyncio
from fastapi import HTTPException

from app.subscription.utility.stripe_utils import get_plan_interval_from_price_id, log_and_raise
from app.convex_toolkit.api.stripe_convex import (
    save_subscription_to_db, update_subscription_in_db, get_user_id_from_subscription,
    update_customer_in_db
)
import logging
import time
from typing import Dict, Any
from app.subscription.utility.subscription_utils import resolve_user_id, save_or_update_subscription

logger = logging.getLogger("stripe_webhooks")

async def handle_checkout_session_completed(event_data: Dict[str, Any]) -> Dict[str, Any]:
    """Handle checkout.session.completed event"""
    customer_id = event_data.customer
    subscription_id = event_data.subscription
    user_id = event_data.client_reference_id or event_data.metadata.get("user_id")
    
    if not user_id:
        logger.error("No user_id found in checkout session")
        return {"status": "error", "message": "No user_id found"}
        
    # Run Stripe subscription retrieval in a separate thread to avoid blocking the event loop
    loop = asyncio.get_running_loop()
    subscription = await loop.run_in_executor(None, stripe.Subscription.retrieve, subscription_id)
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
        interval=interval,
        price_id=price_id,
        included_requests=100,
        used_requests=0,
        subscription_item_id=None
    )
    
    if not result.get("success"):
        logger.warning(f"Failed to save subscription to Convex: {result.get('error')}")
        
    logger.info(f"Checkout completed for user {user_id}, subscription {subscription_id}, plan {plan_id}")
    return {"status": "success"}


async def handle_subscription_updated(event_data: Dict[str, Any]) -> Dict[str, Any]:
    """Handle customer.subscription.updated event"""
    subscription_id = event_data.id
    status = event_data.status

    # Always resolve user_id and use save_or_update_subscription for a full update
    user_id, _ = await resolve_user_id(event_data)
    if not user_id:
        logger.error(f"No user found for subscription {subscription_id}")
        return {"status": "error", "message": "No user found for subscription"}

    # Always perform a full update to Convex with all relevant fields
    result = await save_or_update_subscription(user_id, event_data)

    if not result.get("success"):
        logger.warning(f"Failed to update subscription in Convex: {result.get('error')}")

    logger.info(f"Subscription updated for user {user_id}, new status: {status}")
    return {"status": "success"}


async def handle_subscription_deleted(event_data: Dict[str, Any]) -> Dict[str, Any]:
    """Handle customer.subscription.deleted event"""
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
    return {"status": "success"}


async def handle_invoice_payment_succeeded(event_data: Dict[str, Any]) -> Dict[str, Any]:
    """Handle invoice.payment_succeeded event"""
    subscription_id = event_data.subscription
    if not subscription_id:
        logger.info("Invoice payment succeeded but no subscription ID found")
        return {"status": "success"}
    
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
    return {"status": "success"}


async def handle_invoice_payment_failed(event_data: Dict[str, Any]) -> Dict[str, Any]:
    """Handle invoice.payment_failed event"""
    subscription_id = event_data.subscription
    if not subscription_id:
        logger.info("Invoice payment failed but no subscription ID found")
        return {"status": "success"}
    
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


async def handle_payment_method_attached(event_data: Dict[str, Any]) -> Dict[str, Any]:
    """Handle payment_method.attached event"""
    # This event occurs when a customer adds a payment method
    # We don't need to do anything special here, as the payment method is already attached in Stripe
    logger.info(f"Payment method {event_data.id} attached to customer {event_data.customer}")
    return {"status": "success"}


async def handle_payment_method_detached(event_data: Dict[str, Any]) -> Dict[str, Any]:
    """Handle payment_method.detached event"""
    # This event occurs when a customer removes a payment method
    # We don't need to do anything special here, as the payment method is already detached in Stripe
    logger.info(f"Payment method {event_data.id} detached from customer {event_data.customer}")
    return {"status": "success"}


async def handle_customer_updated(event_data: Dict[str, Any]) -> Dict[str, Any]:
    """Handle customer.updated event"""
    # This event occurs when a customer's details are updated
    # We should update our database with the new customer information
    customer_id = event_data.id
    metadata = event_data.metadata
    
    if not metadata or not metadata.get("user_id"):
        logger.warning(f"Customer {customer_id} updated but no user_id found in metadata")
        return {"status": "success"}
    
    user_id = metadata.get("user_id")
    
    # Update customer data in Convex
    result = await update_customer_in_db(
        user_id=user_id,
        data={
            "email": event_data.email,
            "name": event_data.name,
            "default_payment_method": event_data.invoice_settings.default_payment_method
        }
    )
    
    if not result.get("success"):
        logger.warning(f"Failed to update customer in Convex: {result.get('error')}")
        
    logger.info(f"Customer updated for user {user_id}")
    return {"status": "success"}


async def handle_webhook_event(payload: bytes, signature_header: str, webhook_secret: str) -> dict:
    """Main webhook event handler that routes events to specific handlers"""
    try:
        # Verify the webhook signature
        event = stripe.Webhook.construct_event(
            payload, signature_header, webhook_secret
        )
        
        event_data = event.data.object
        event_type = event.type
        
        logger.info(f"Processing Stripe webhook event: {event_type}")
        
        # Route the event to the appropriate handler
        if event_type == "checkout.session.completed":
            return await handle_checkout_session_completed(event_data)
            
        elif event_type == "customer.subscription.updated":
            return await handle_subscription_updated(event_data)
            
        elif event_type == "customer.subscription.deleted":
            return await handle_subscription_deleted(event_data)
            
        elif event_type == "invoice.payment_succeeded":
            return await handle_invoice_payment_succeeded(event_data)
            
        elif event_type == "invoice.payment_failed":
            return await handle_invoice_payment_failed(event_data)
            
        elif event_type == "payment_method.attached":
            return await handle_payment_method_attached(event_data)
            
        elif event_type == "payment_method.detached":
            return await handle_payment_method_detached(event_data)
            
        elif event_type == "customer.updated":
            return await handle_customer_updated(event_data)
            
        else:
            # Log unhandled event types
            logger.info(f"Unhandled event type: {event_type}")
            return {"status": "success"}
            
    except stripe.error.SignatureVerificationError as e:
        log_and_raise("Invalid webhook signature", exc=e)
    except Exception as e:
        logger.error(f"Error processing webhook: {str(e)}")
        log_and_raise("Error processing webhook", exc=e)
