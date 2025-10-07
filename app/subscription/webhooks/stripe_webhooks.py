"""
SINGLE SOURCE OF TRUTH for all Stripe webhook event handling and Convex DB sync.
This is the ONLY webhook handler - all other webhook handlers should be removed.
Uses price_config.py as the sole source of truth for all subscription parameters.
"""
# Import stripe_init first to ensure API key is set
from app.subscription.utility import stripe_init
import stripe
import asyncio
from fastapi import HTTPException

from app.subscription.utility.stripe_utils import log_and_raise
from app.convex_toolkit.api.stripe_convex import (
    save_subscription_to_db, update_subscription_in_db, get_user_id_from_subscription,
    update_customer_in_db
)
import logging
import time
from typing import Dict, Any
from app.subscription.utility.subscription_utils import resolve_user_id, save_or_update_subscription

logger = logging.getLogger("stripe_webhooks")

def success_response(message: str = "Success") -> Dict[str, Any]:
    """Helper to create standardized success responses"""
    return {"success": True, "message": message}

def error_response(error: str) -> Dict[str, Any]:
    """Helper to create standardized error responses"""
    return {"success": False, "error": error, "message": error}

async def handle_checkout_session_completed(event_data: Dict[str, Any]) -> Dict[str, Any]:
    """Handle checkout.session.completed event"""
    customer_id = event_data.customer
    subscription_id = event_data.get('subscription')
    user_id = event_data.client_reference_id or event_data.metadata.get("user_id")
    
    if not user_id:
        logger.error("No user_id found in checkout session")
        return error_response("No user_id found")
        
    if not subscription_id:
        logger.error("No subscription_id found in checkout session")
        return error_response("No subscription_id found")
        
    # Run Stripe subscription retrieval in a separate thread to avoid blocking the event loop
    loop = asyncio.get_running_loop()
    subscription = await loop.run_in_executor(None, stripe.Subscription.retrieve, subscription_id)
    
    # Handle metered price component if provided in metadata
    metered_price_id = event_data.get("metadata", {}).get("metered_price_id")
    if metered_price_id and metered_price_id.startswith("price_"):
        try:
            logger.info(f"Adding metered price component {metered_price_id} to subscription {subscription_id}")
            
            # Check if metered component already exists
            metered_item_exists = False
            for item in subscription.items.data:
                if item.price.id == metered_price_id:
                    metered_item_exists = True
                    break
            
            # Only add if it doesn't exist
            if not metered_item_exists:
                # Update the subscription to add the metered component
                await loop.run_in_executor(
                    None,
                    lambda: stripe.Subscription.modify(
                        subscription_id,
                        items=[
                            # Keep existing items
                            *[{"id": item.id} for item in subscription.items.data],
                            # Add metered component
                            {"price": metered_price_id}
                        ],
                        proration_behavior="none"
                    )
                )
                # Re-fetch subscription with updated items
                subscription = await loop.run_in_executor(None, stripe.Subscription.retrieve, subscription_id)
                logger.info(f"Successfully added metered component to subscription {subscription_id}")
        except Exception as e:
            logger.error(f"Error adding metered component to subscription: {str(e)}")
            # Continue with sync even if adding metered component fails
    
    # Use save_or_update_subscription for consistent data handling using price_config.py
    result = await save_or_update_subscription(user_id, subscription.to_dict())
    
    if not result.get("success"):
        logger.warning(f"Failed to save subscription to Convex: {result.get('error')}")
        
    logger.info(f"Checkout completed for user {user_id}, subscription {subscription_id}")
    return success_response(f"Checkout completed for user {user_id}")


async def handle_subscription_updated(event_data: Dict[str, Any]) -> Dict[str, Any]:
    """Handle customer.subscription.updated event"""
    subscription_id = event_data.id
    status = event_data.status

    # Always resolve user_id and use save_or_update_subscription for a full update
    user_id, _ = await resolve_user_id(event_data)
    if not user_id:
        logger.error(f"No user found for subscription {subscription_id}")
        return error_response("No user found for subscription")

    # Always perform a full update to Convex with all relevant fields using price_config.py
    result = await save_or_update_subscription(user_id, event_data)

    if not result.get("success"):
        logger.warning(f"Failed to update subscription in Convex: {result.get('error')}")

    logger.info(f"Subscription updated for user {user_id}, new status: {status}")
    return success_response(f"Subscription updated for user {user_id}")


async def handle_subscription_deleted(event_data: Dict[str, Any]) -> Dict[str, Any]:
    """Handle customer.subscription.deleted event"""
    subscription_id = event_data.id
    
    user_id = await get_user_id_from_subscription(subscription_id)
    if not user_id:
        logger.error(f"No user found for subscription {subscription_id}")
        return error_response("No user found for subscription")
    
    # Mark subscription as canceled and perform full sync using price_config.py
    canceled_event_data = dict(event_data)
    canceled_event_data["status"] = "canceled"
    canceled_event_data["cancel_at_period_end"] = False
    
    result = await save_or_update_subscription(user_id, canceled_event_data)
    
    if not result.get("success"):
        logger.warning(f"Failed to update subscription in Convex: {result.get('error')}")
        
    logger.info(f"Subscription canceled for user {user_id}")
    return success_response(f"Subscription canceled for user {user_id}")


def extract_subscription_id_from_invoice(event_data: Dict[str, Any]) -> str:
    """Robustly extract the subscription ID from a Stripe invoice event."""
    # Try the standard field first
    subscription_id = event_data.get('subscription')
    if subscription_id:
        return subscription_id
    # Try parent.subscription_details.subscription
    parent = event_data.get('parent', {})
    if 'subscription_details' in parent:
        subscription_id = parent['subscription_details'].get('subscription')
        if subscription_id:
            return subscription_id
    # Try lines.data[0].parent.subscription_item_details.subscription
    lines = event_data.get('lines', {}).get('data', [])
    if lines and 'parent' in lines[0]:
        sub_item_details = lines[0]['parent'].get('subscription_item_details', {})
        subscription_id = sub_item_details.get('subscription')
        if subscription_id:
            return subscription_id
    return None


async def handle_invoice_payment_succeeded(event_data: Dict[str, Any]) -> Dict[str, Any]:
    """Handle invoice.payment_succeeded and invoice.paid events"""
    subscription_id = extract_subscription_id_from_invoice(event_data)
    if not subscription_id:
        logger.info(f"Invoice payment succeeded but no subscription ID found")
        return success_response("No subscription ID on invoice; likely a one-off invoice")
    user_id = await get_user_id_from_subscription(subscription_id)
    if not user_id:
        logger.error(f"No user found for subscription {subscription_id}")
        return error_response("No user found for subscription")
    try:
        # Get the full subscription details from Stripe to ensure we have complete data
        loop = asyncio.get_running_loop()
        subscription = await loop.run_in_executor(None, stripe.Subscription.retrieve, subscription_id)
        # Ensure the subscription status is set to active and perform full sync using price_config.py
        subscription_data = subscription.to_dict()
        subscription_data["status"] = "active"
        subscription_data["last_payment_date"] = int(time.time())
        # Use save_or_update_subscription for complete synchronization with price_config
        result = await save_or_update_subscription(user_id, subscription_data)
        if not result.get("success"):
            logger.warning(f"Failed to sync subscription after payment: {result.get('error')}")
        logger.info(f"Payment succeeded and subscription synced for user {user_id}, subscription {subscription_id}")
        return success_response(f"Payment succeeded for user {user_id}")
    except Exception as e:
        logger.error(f"Error syncing subscription after payment succeeded: {str(e)}")
        return error_response(f"Error syncing subscription: {str(e)}")


async def handle_invoice_payment_failed(event_data: Dict[str, Any]) -> Dict[str, Any]:
    """Handle invoice.payment_failed event"""
    subscription_id = extract_subscription_id_from_invoice(event_data)
    if not subscription_id:
        logger.info(f"Invoice payment failed but no subscription ID found")
        return success_response("No subscription ID on invoice; likely a one-off invoice")
    user_id = await get_user_id_from_subscription(subscription_id)
    if not user_id:
        logger.error(f"No user found for subscription {subscription_id}")
        return error_response("No user found for subscription")
    try:
        # Get the full subscription details from Stripe
        loop = asyncio.get_running_loop()
        subscription = await loop.run_in_executor(None, stripe.Subscription.retrieve, subscription_id)
        # Update the subscription status and perform full sync using price_config.py
        subscription_data = subscription.to_dict()
        subscription_data["status"] = "past_due"
        result = await save_or_update_subscription(user_id, subscription_data)
        if not result.get("success"):
            logger.warning(f"Failed to sync subscription after payment failed: {result.get('error')}")
        logger.info(f"Payment failed and subscription synced for user {user_id}, subscription {subscription_id}")
        return success_response(f"Payment failed for user {user_id}")
    except Exception as e:
        logger.error(f"Error syncing subscription after payment failed: {str(e)}")
        return error_response(f"Error syncing subscription: {str(e)}")


async def handle_payment_method_attached(event_data: Dict[str, Any]) -> Dict[str, Any]:
    """Handle payment_method.attached event"""
    logger.info(f"Payment method {event_data.id} attached to customer {event_data.customer}")
    return success_response("Payment method attached")


async def handle_payment_method_detached(event_data: Dict[str, Any]) -> Dict[str, Any]:
    """Handle payment_method.detached event"""
    logger.info(f"Payment method {event_data.id} detached from customer {event_data.customer}")
    return success_response("Payment method detached")


async def handle_customer_updated(event_data: Dict[str, Any]) -> Dict[str, Any]:
    """Handle customer.updated event"""
    customer_id = event_data.id
    metadata = event_data.metadata
    
    if not metadata or not metadata.get("user_id"):
        logger.warning(f"Customer {customer_id} updated but no user_id found in metadata")
        return success_response("Customer updated (no user_id in metadata)")
    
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
    return success_response(f"Customer updated for user {user_id}")


async def handle_invoice_created(event_data: Dict[str, Any]) -> Dict[str, Any]:
    """Handle invoice.created event"""
    subscription_id = extract_subscription_id_from_invoice(event_data)
    if not subscription_id:
        logger.info(f"Invoice created but no subscription ID found - likely a one-off invoice")
        return success_response("Invoice created (no subscription ID)")
    
    # Resolve user ID from subscription
    user_id = await get_user_id_from_subscription(subscription_id)
    if not user_id:
        logger.error(f"No user found for subscription {subscription_id} in invoice.created")
        return error_response("No user found for subscription")
    
    try:
        # Get the full subscription details from Stripe to ensure we have complete data
        loop = asyncio.get_running_loop()
        subscription = await loop.run_in_executor(None, stripe.Subscription.retrieve, subscription_id)
        
        # Perform full subscription sync using existing infrastructure
        result = await save_or_update_subscription(user_id, subscription.to_dict())
        
        if not result.get("success"):
            logger.warning(f"Failed to sync subscription after invoice created: {result.get('error')}")
        
        logger.info(f"Invoice created and subscription synced for user {user_id}, subscription {subscription_id}")
        return success_response(f"Invoice created for user {user_id}")
        
    except Exception as e:
        logger.error(f"Error syncing subscription after invoice created: {str(e)}")
        return error_response(f"Error syncing subscription: {str(e)}")


async def handle_subscription_created(event_data: Dict[str, Any]) -> Dict[str, Any]:
    """Handle customer.subscription.created event"""
    subscription_id = event_data.id
    status = event_data.status
    customer_id = event_data.customer
    
    # Resolve user ID from customer
    user_id = await get_user_id_from_subscription(subscription_id)
    if not user_id:
        # Try resolving from customer ID
        from app.convex_toolkit.api.stripe_convex import get_user_id_from_customer
        user_id = await get_user_id_from_customer(customer_id)
    
    if not user_id:
        logger.error(f"No user found for subscription {subscription_id} or customer {customer_id}")
        return error_response("No user found for subscription")
    
    # Perform full subscription sync using save_or_update_subscription
    result = await save_or_update_subscription(user_id, event_data)
    
    if not result.get("success"):
        logger.warning(f"Failed to save new subscription in Convex: {result.get('error')}")
    
    logger.info(f"Subscription created for user {user_id}, subscription {subscription_id}, status: {status}")
    return success_response(f"Subscription created for user {user_id}")


async def handle_subscription_paused(event_data: Dict[str, Any]) -> Dict[str, Any]:
    """Handle customer.subscription.paused event"""
    subscription_id = event_data.id
    
    user_id = await get_user_id_from_subscription(subscription_id)
    if not user_id:
        logger.error(f"No user found for subscription {subscription_id}")
        return error_response("No user found for subscription")
    
    # Update subscription status to paused
    paused_data = dict(event_data)
    paused_data["status"] = "paused"
    
    result = await save_or_update_subscription(user_id, paused_data)
    
    if not result.get("success"):
        logger.warning(f"Failed to update paused subscription in Convex: {result.get('error')}")
    
    logger.info(f"Subscription paused for user {user_id}, subscription {subscription_id}")
    return success_response(f"Subscription paused for user {user_id}")


async def handle_subscription_resumed(event_data: Dict[str, Any]) -> Dict[str, Any]:
    """Handle customer.subscription.resumed event"""
    subscription_id = event_data.id
    
    user_id = await get_user_id_from_subscription(subscription_id)
    if not user_id:
        logger.error(f"No user found for subscription {subscription_id}")
        return error_response("No user found for subscription")
    
    # Update subscription status to active
    resumed_data = dict(event_data)
    resumed_data["status"] = "active"
    
    result = await save_or_update_subscription(user_id, resumed_data)
    
    if not result.get("success"):
        logger.warning(f"Failed to update resumed subscription in Convex: {result.get('error')}")
    
    logger.info(f"Subscription resumed for user {user_id}, subscription {subscription_id}")
    return success_response(f"Subscription resumed for user {user_id}")


async def handle_trial_will_end(event_data: Dict[str, Any]) -> Dict[str, Any]:
    """Handle customer.subscription.trial_will_end event (3 days before trial ends)"""
    subscription_id = event_data.id
    trial_end = event_data.get("trial_end")
    
    user_id = await get_user_id_from_subscription(subscription_id)
    if not user_id:
        logger.error(f"No user found for subscription {subscription_id}")
        return error_response("No user found for subscription")
    
    # Check if user has a payment method
    has_payment_method = event_data.get("default_payment_method") is not None
    
    logger.info(f"Trial ending soon for user {user_id}, subscription {subscription_id}, trial_end: {trial_end}, has_payment_method: {has_payment_method}")
    
    # TODO: Send notification to user about trial ending
    # This should be implemented as part of a notification system
    
    return success_response(f"Trial will end notification logged for user {user_id}")


async def handle_invoice_finalized(event_data: Dict[str, Any]) -> Dict[str, Any]:
    """Handle invoice.finalized event"""
    subscription_id = extract_subscription_id_from_invoice(event_data)
    invoice_id = event_data.get("id")
    
    if not subscription_id:
        logger.info(f"Invoice {invoice_id} finalized but no subscription ID found")
        return success_response("Invoice finalized (no subscription ID)")
    
    user_id = await get_user_id_from_subscription(subscription_id)
    if not user_id:
        logger.error(f"No user found for subscription {subscription_id}")
        return error_response("No user found for subscription")
    
    logger.info(f"Invoice {invoice_id} finalized for user {user_id}, subscription {subscription_id}")
    
    # Invoice is now immutable and ready for payment
    # No action needed in Convex, but logged for tracking
    
    return success_response(f"Invoice finalized for user {user_id}")


async def handle_payment_action_required(event_data: Dict[str, Any]) -> Dict[str, Any]:
    """Handle invoice.payment_action_required event (3DS authentication required)"""
    subscription_id = extract_subscription_id_from_invoice(event_data)
    invoice_id = event_data.get("id")
    payment_intent = event_data.get("payment_intent")
    
    if not subscription_id:
        logger.info(f"Payment action required for invoice {invoice_id} but no subscription ID")
        return success_response("Payment action required (no subscription ID)")
    
    user_id = await get_user_id_from_subscription(subscription_id)
    if not user_id:
        logger.error(f"No user found for subscription {subscription_id}")
        return error_response("No user found for subscription")
    
    logger.warning(f"Payment action required for user {user_id}, invoice {invoice_id}, payment_intent {payment_intent}")
    
    # TODO: Send notification to user with payment link for 3DS authentication
    # This should be implemented as part of a notification system
    
    return success_response(f"Payment action required logged for user {user_id}")


async def handle_payment_intent_failed(event_data: Dict[str, Any]) -> Dict[str, Any]:
    """Handle payment_intent.payment_failed event"""
    payment_intent_id = event_data.get("id")
    customer_id = event_data.get("customer")
    failure_message = event_data.get("last_payment_error", {}).get("message")
    
    if not customer_id:
        logger.info(f"Payment intent {payment_intent_id} failed but no customer ID")
        return success_response("Payment intent failed (no customer ID)")
    
    # Try to get user from customer
    from app.convex_toolkit.api.stripe_convex import get_user_id_from_customer
    user_id = await get_user_id_from_customer(customer_id)
    
    if not user_id:
        logger.error(f"No user found for customer {customer_id}")
        return error_response("No user found for customer")
    
    logger.warning(f"Payment intent {payment_intent_id} failed for user {user_id}, reason: {failure_message}")
    
    # TODO: Send notification to user about payment failure
    # This should be implemented as part of a notification system
    
    return success_response(f"Payment intent failure logged for user {user_id}")


async def handle_customer_deleted(event_data: Dict[str, Any]) -> Dict[str, Any]:
    """Handle customer.deleted event"""
    customer_id = event_data.id
    
    # Get user ID from customer
    from app.convex_toolkit.api.stripe_convex import get_user_id_from_customer
    user_id = await get_user_id_from_customer(customer_id)
    
    if not user_id:
        logger.warning(f"Customer {customer_id} deleted but no user found")
        return success_response("Customer deleted (no user found)")
    
    # Mark customer as deleted in Convex
    # This should archive subscription data and clean up sensitive information
    logger.info(f"Customer {customer_id} deleted for user {user_id}")
    
    # TODO: Implement customer deletion cleanup
    # - Archive subscription data
    # - Clean up sensitive data per GDPR
    # - Mark user's stripeCustomerId as null
    
    return success_response(f"Customer deletion logged for user {user_id}")


async def handle_webhook_event_dict(event: Dict[str, Any]) -> Dict[str, Any]:
    """
    SINGLE SOURCE OF TRUTH for webhook event handling.
    Routes Stripe webhook events to appropriate handlers.
    """
    event_type = event.get("type")
    event_data = event.get("data", {}).get("object", {})
    
    logger.info(f"Processing webhook event: {event_type}")
    
    # Route to appropriate handler
    if event_type == "checkout.session.completed":
        return await handle_checkout_session_completed(event_data)
    # Subscription lifecycle events
    elif event_type == "customer.subscription.created":
        return await handle_subscription_created(event_data)
    elif event_type == "customer.subscription.updated":
        return await handle_subscription_updated(event_data)
    elif event_type == "customer.subscription.deleted":
        return await handle_subscription_deleted(event_data)
    elif event_type == "customer.subscription.paused":
        return await handle_subscription_paused(event_data)
    elif event_type == "customer.subscription.resumed":
        return await handle_subscription_resumed(event_data)
    elif event_type == "customer.subscription.trial_will_end":
        return await handle_trial_will_end(event_data)
    # Invoice events
    elif event_type == "invoice.created":
        return await handle_invoice_created(event_data)
    elif event_type == "invoice.finalized":
        return await handle_invoice_finalized(event_data)
    elif event_type in ["invoice.payment_succeeded", "invoice.paid"]:
        return await handle_invoice_payment_succeeded(event_data)
    elif event_type == "invoice.payment_failed":
        return await handle_invoice_payment_failed(event_data)
    elif event_type == "invoice.payment_action_required":
        return await handle_payment_action_required(event_data)
    # Payment method events
    elif event_type == "payment_method.attached":
        return await handle_payment_method_attached(event_data)
    elif event_type == "payment_method.detached":
        return await handle_payment_method_detached(event_data)
    # Payment intent events
    elif event_type == "payment_intent.succeeded":
        customer_id = event_data.get("customer")
        logger.info(f"Payment intent succeeded for customer {customer_id}")
        return success_response("Payment intent succeeded")
    elif event_type == "payment_intent.payment_failed":
        return await handle_payment_intent_failed(event_data)
    # Customer events
    elif event_type == "customer.updated":
        return await handle_customer_updated(event_data)
    elif event_type == "customer.deleted":
        return await handle_customer_deleted(event_data)
    # Checkout session events
    elif event_type == "checkout.session.async_payment_succeeded":
        return await handle_checkout_session_completed(event_data)
    elif event_type == "checkout.session.async_payment_failed":
        user_id = event_data.get("client_reference_id")
        logger.info(f"Async payment failed for user {user_id}")
        return success_response("Async payment failure handled")
    else:
        logger.info(f"Unhandled event type: {event_type}")
        return success_response(f"Event {event_type} received but not processed")
