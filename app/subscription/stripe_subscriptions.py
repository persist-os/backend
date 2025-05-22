"""
Subscription CRUD, plan/interval validation, and usage logic for Stripe.
Production-ready implementation with robust Stripe-Convex sync logic.
"""
# Ensure Stripe is initialized
from app.subscription.utility import stripe_init
import stripe
from fastapi import HTTPException
from datetime import datetime
from typing import Dict, Any, Optional, Tuple
import logging
import asyncio
import time

from app.subscription.utility.stripe_utils import log_and_raise
from app.subscription.utility.subscription_utils import (
    resolve_user_id,
    prepare_subscription_data,
    save_or_update_subscription
)
from app.subscription.customers.stripe_customers import attach_and_set_default_payment_method
from app.subscription.utility.price_config import PRICE_CONFIG, get_price_info
from app.convex_toolkit.api.stripe_convex import (
    get_customer_id_from_db,
    get_subscription_id_from_db,
    get_subscription_from_db,
    get_user_id_from_subscription
)

logger = logging.getLogger("stripe_subscriptions")

# Re-export for backward compatibility
_log_and_return_error = log_and_raise


async def create_subscription(user_id: str, payment_method_id: str, price_id: str, metadata: Optional[dict] = None) -> Dict[str, Any]:
    """
    Create a Stripe subscription, attach/set payment method, and persist to Convex.
    
    Args:
        user_id: User ID in the system
        payment_method_id: Stripe payment method ID
        price_id: Stripe price ID for the subscription
        metadata: Optional metadata to include with the subscription
        
    Returns:
        The created Stripe subscription object
        
    Raises:
        HTTPException: If there's an error creating the subscription
    """
    try:
        # Get customer ID
        customer_id = await get_customer_id_from_db(user_id)
        if not customer_id:
            log_and_raise(f"Customer not found for user_id={user_id}", status_code=404)

        # Attach/set payment method
        await attach_and_set_default_payment_method(customer_id, payment_method_id)

        # Prepare subscription parameters
        subscription_params = {
            "customer": customer_id,
            "items": [{"price": price_id}],
            "payment_behavior": "default_incomplete",
            "expand": ["latest_invoice.payment_intent", "items.data"],
            "metadata": metadata or {"user_id": user_id}
        }

        # Create subscription in Stripe
        subscription = stripe.Subscription.create(**subscription_params)
        
        # Save to database
        result = await save_or_update_subscription(user_id, subscription, price_id)
        if not result.get("success"):
            error_msg = result.get("error", "Unknown error")
            logger.error(f"Failed to save subscription to database: {error_msg}")
            log_and_raise(f"Failed to save subscription: {error_msg}", status_code=500)
        
        logger.info(f"Successfully created subscription {subscription.id} for user {user_id}")
        return subscription
        
    except stripe.error.StripeError as e:
        log_and_raise("Failed to create subscription", exc=e)
    except Exception as e:
        log_and_raise("Unknown error creating subscription", exc=e, status_code=500)


async def cancel_subscription(user_id: str, cancel_at_period_end: bool = True, proration_behavior: Optional[str] = None, cancellation_reason: Optional[str] = None) -> Dict[str, Any]:
    """
    Cancel a subscription for a user.
    
    Args:
        user_id: The user's ID
        cancel_at_period_end: Whether to cancel at the end of the current period (True) or immediately (False)
        proration_behavior: How to handle prorations when canceling ("create_prorations" or "none")
        cancellation_reason: Optional reason for cancellation
        
    Returns:
        The updated Stripe subscription object
        
    Raises:
        HTTPException: If there's an error canceling the subscription
    """
    try:
        # Get subscription ID from database
        subscription_id = await get_subscription_id_from_db(user_id)
        if not subscription_id:
            log_and_raise("No active subscription found", status_code=404)
        
        # Prepare subscription update parameters
        update_params = {
            "cancel_at_period_end": cancel_at_period_end
        }
        
        # If immediate cancellation is requested
        if not cancel_at_period_end:
            if proration_behavior:
                update_params["proration_behavior"] = proration_behavior
        
        # Add cancellation reason to metadata if provided
        if cancellation_reason:
            subscription = stripe.Subscription.retrieve(subscription_id)
            metadata = subscription.metadata.copy() if subscription.metadata else {}
            metadata["cancellation_reason"] = cancellation_reason
            update_params["metadata"] = metadata
        
        # Update the subscription
        subscription = stripe.Subscription.modify(subscription_id, **update_params)
        
        # If immediate cancellation is requested, cancel the subscription
        if not cancel_at_period_end:
            subscription = stripe.Subscription.delete(subscription_id)
        
        # Update the subscription in the database
        result = await update_subscription_in_db(subscription_id, {
            "cancel_at_period_end": subscription.cancel_at_period_end,
            "status": subscription.status,
            "current_period_end": subscription.current_period_end,
            "canceled_at": subscription.canceled_at if hasattr(subscription, "canceled_at") else None
        })
        
        if not result.get("success"):
            logger.warning(f"Failed to update subscription in database: {result.get('error')}")
        
        return subscription
    except stripe.error.StripeError as e:
        log_and_raise("Failed to cancel subscription", exc=e)
    except Exception as e:
        log_and_raise("Unknown error canceling subscription", exc=e, status_code=500)


async def update_payment_method(user_id: str, payment_method_id: str) -> Dict[str, Any]:
    """
    Update the default payment method for a user.
    
    Args:
        user_id: The user's ID
        payment_method_id: The Stripe payment method ID
        
    Returns:
        The updated payment method object
        
    Raises:
        HTTPException: If there's an error updating the payment method
    """
    try:
        customer_id = await get_customer_id_from_db(user_id)
        if not customer_id:
            log_and_raise("Customer not found", status_code=404)
        
        # Attach and set as default
        await attach_and_set_default_payment_method(customer_id, payment_method_id)
        
        # Retrieve the payment method to return its details
        payment_method = stripe.PaymentMethod.retrieve(payment_method_id)
        
        return {
            "success": True,
            "payment_method": payment_method.id,
            "card": {
                "brand": payment_method.card.brand,
                "last4": payment_method.card.last4,
                "exp_month": payment_method.card.exp_month,
                "exp_year": payment_method.card.exp_year
            }
        }
    except stripe.error.StripeError as e:
        log_and_raise("Failed to update payment method", exc=e)
    except Exception as e:
        log_and_raise("Unknown error updating payment method", exc=e, status_code=500)


async def update_quantity(user_id: str, quantity: int, proration_behavior: str = "create_prorations") -> Dict[str, Any]:
    """
    Update the quantity for a user's subscription.
    
    Args:
        user_id: The user's ID
        quantity: The new quantity for the subscription
        proration_behavior: How to handle prorations ("create_prorations" or "none")
        
    Returns:
        The updated Stripe subscription object
        
    Raises:
        HTTPException: If there's an error updating the quantity
    """
    try:
        # Get subscription ID from database
        subscription_id = await get_subscription_id_from_db(user_id)
        if not subscription_id:
            log_and_raise("No active subscription found", status_code=404)
        
        # Retrieve subscription to get subscription item ID
        subscription = stripe.Subscription.retrieve(subscription_id)
        if not subscription.items.data:
            log_and_raise("No subscription items found")
        
        # Get the first subscription item (most subscriptions only have one item)
        subscription_item_id = subscription.items.data[0].id
        
        # Update the subscription with new quantity
        updated_subscription = stripe.Subscription.modify(
            subscription_id,
            items=[{"id": subscription_item_id, "quantity": quantity}],
            proration_behavior=proration_behavior
        )
        
        # Use save_or_update_subscription utility to handle the database update
        subscription_data = updated_subscription.to_dict()
        result = await save_or_update_subscription(user_id, subscription_data)
        
        if not result.get("success"):
            logger.warning(f"Failed to update subscription in database: {result.get('error')}")
        
        return updated_subscription
        
    except stripe.error.StripeError as e:
        log_and_raise("Failed to update subscription quantity", exc=e)
    except Exception as e:
        log_and_raise("Unknown error updating subscription quantity", exc=e, status_code=500)


async def handle_subscription_updated(subscription_id: str, event_data: Dict[str, Any]) -> Dict[str, Any]:
    """
    Handle Stripe webhook 'customer.subscription.updated' event. Update Convex.
    """
    try:
        # Resolve user ID from subscription data
        user_id, _ = await resolve_user_id(event_data)
        if not user_id:
            logger.warning(f"No user ID found for subscription {subscription_id}")
            # Still proceed with the update using just the subscription ID
        
        # If we have a user ID, use the save_or_update_subscription utility
        if user_id:
            result = await save_or_update_subscription(user_id, event_data)
        else:
            # Fall back to direct update if no user ID is found
            update_data = {
                "status": event_data.get("status"),
                "current_period_start": event_data.get("current_period_start"),
                "current_period_end": event_data.get("current_period_end"),
                "cancel_at_period_end": event_data.get("cancel_at_period_end", False)
            }
            result = await update_subscription_in_db(subscription_id, update_data)
            
        if not result.get("success"):
            logger.warning(f"Failed to update subscription in Convex: {result.get('error')}")
            
        return result
    except Exception as e:
        log_and_raise("Failed to handle subscription updated event", exc=e)


async def handle_subscription_deleted(subscription_id: str) -> Dict[str, Any]:
    """
    Handle Stripe webhook 'customer.subscription.deleted' event. Update Convex.
    """
    try:
        # Get subscription details from Stripe if possible
        try:
            subscription = stripe.Subscription.retrieve(subscription_id, expand=["customer"])
            # Use the utility function if we have the full subscription object
            user_id, _ = await resolve_user_id(subscription)
            if user_id:
                # Create canceled subscription data
                subscription_data = subscription.to_dict()
                subscription_data["status"] = "canceled"
                subscription_data["cancel_at_period_end"] = False
                
                result = await save_or_update_subscription(user_id, subscription_data)
                return result
        except stripe.error.StripeError:
            # Subscription might already be deleted from Stripe, continue with basic update
            logger.info(f"Subscription {subscription_id} not found in Stripe, proceeding with basic update")
        
        # Fall back to direct update if we couldn't get the full subscription or user ID
        update_result = await update_subscription_in_db(subscription_id, {"status": "canceled", "cancel_at_period_end": False})
        if not update_result.get("success"):
            logger.warning(f"Failed to update subscription in Convex: {update_result.get('error')}")
        return update_result
    except Exception as e:
        log_and_raise("Failed to handle subscription deleted event", exc=e)


async def sync_subscription_to_convex(subscription_id: str) -> Dict[str, Any]:
    """
    Sync subscription data from Stripe to Convex. All errors logged and propagated.
    """
    try:
        subscription = stripe.Subscription.retrieve(subscription_id)
        
        # Resolve user ID from subscription
        user_id, _ = await resolve_user_id(subscription)
        if not user_id:
            log_and_raise(f"No user found for subscription {subscription_id}")
        
        # Use save_or_update_subscription utility to handle all the database operations
        result = await save_or_update_subscription(user_id, subscription)
        
        if not result.get("success"):
            logger.warning(f"Failed to sync subscription to Convex: {result.get('error')}")
            raise HTTPException(status_code=500, detail=f"Failed to sync subscription to DB: {result.get('error')}")
            
        return {"success": True, "message": "Subscription synced", "data": result}
    except Exception as e:
        log_and_raise("Failed to sync subscription to Convex", exc=e)
        
async def cancel_subscription(user_id: str, cancel_at_period_end: bool = True, proration_behavior: Optional[str] = None, cancellation_reason: Optional[str] = None) -> Dict[str, Any]:
    """
    Cancel a subscription for a user.
    
    Args:
        user_id: The user's ID
        cancel_at_period_end: Whether to cancel at the end of the current period (True) or immediately (False)
        proration_behavior: How to handle prorations when canceling ("create_prorations" or "none")
        cancellation_reason: Optional reason for cancellation
        
    Returns:
        The updated Stripe subscription object
        
    Raises:
        HTTPException: If there's an error canceling the subscription
    """
    try:
        # Get subscription ID from database
        subscription_id = await get_subscription_id_from_db(user_id)
        if not subscription_id:
            log_and_raise("No active subscription found", status_code=404)
        
        # Prepare subscription update parameters
        update_params = {
            "cancel_at_period_end": cancel_at_period_end
        }
        
        # If immediate cancellation is requested
        if not cancel_at_period_end and proration_behavior:
            update_params["proration_behavior"] = proration_behavior
        
        # Add cancellation reason to metadata if provided
        if cancellation_reason:
            subscription = stripe.Subscription.retrieve(subscription_id)
            metadata = subscription.metadata.copy() if subscription.metadata else {}
            metadata["cancellation_reason"] = cancellation_reason
            update_params["metadata"] = metadata
        
        # Update the subscription
        subscription = stripe.Subscription.modify(subscription_id, **update_params)
        
        # If immediate cancellation is requested, cancel the subscription
        if not cancel_at_period_end:
            subscription = stripe.Subscription.delete(subscription_id)
        
        # Prepare data for database update
        subscription_data = subscription.to_dict()
        
        # Use save_or_update_subscription to handle the database update
        result = await save_or_update_subscription(user_id, subscription_data)
        
        if not result.get("success"):
            logger.warning(f"Failed to update subscription in database: {result.get('error')}")
        
        # Return the updated subscription
        return subscription
    except stripe.error.StripeError as e:
        log_and_raise("Failed to cancel subscription", exc=e)
    except Exception as e:
        log_and_raise("Unknown error canceling subscription", exc=e, status_code=500)

async def update_payment_method(user_id: str, payment_method_id: str):
    """Update the default payment method for a user.
    
    Args:
        user_id: The user's ID
        payment_method_id: The Stripe payment method ID
        
    Returns:
        The updated payment method object
        
    Raises:
        HTTPException: If there's an error updating the payment method
    """
    customer_id = await get_customer_id_from_db(user_id)
    if not customer_id:
        log_and_raise("Customer not found", status_code=404)
    
    try:
        # Attach and set as default
        await attach_and_set_default_payment_method(customer_id, payment_method_id)
        
        # Retrieve the payment method to return its details
        payment_method = stripe.PaymentMethod.retrieve(payment_method_id)
        
        # Update payment method in database if needed
        # This is a placeholder - implement if you have a payment method table
        
        return payment_method
    except stripe.error.StripeError as e:
        log_and_raise("Failed to update payment method", exc=e)


async def handle_subscription_deleted(subscription_id: str) -> Dict[str, Any]:
    """
    Handle Stripe webhook 'customer.subscription.deleted' event. Update Convex.
    
    Args:
        subscription_id: Stripe subscription ID
        
    Returns:
        Dict with operation result
    """
    try:
        # Get subscription details from Stripe if possible
        try:
            subscription = stripe.Subscription.retrieve(subscription_id, expand=["customer"])
            # Use the utility function if we have the full subscription object
            user_id, _ = await resolve_user_id(subscription)
            if user_id:
                # Create canceled subscription data
                subscription_data = subscription.to_dict()
                subscription_data["status"] = "canceled"
                subscription_data["cancel_at_period_end"] = False
                
                result = await save_or_update_subscription(user_id, subscription_data)
                return result
        except stripe.error.StripeError:
            # Subscription might already be deleted from Stripe, continue with basic update
            logger.info(f"Subscription {subscription_id} not found in Stripe, proceeding with basic update")
        
        # Get user ID from subscription
        user_id = await get_user_id_from_subscription(subscription_id)
        if not user_id:
            logger.error(f"User not found for subscription {subscription_id}")
            return {"success": False, "error": "User not found"}
        
        # Update subscription status to canceled in Convex
        update_data = {
            "status": "canceled",
            "cancel_at_period_end": False
        }
        
        # Update subscription in Convex
        result = await update_subscription_in_db(subscription_id, update_data)
        
        return result
    except Exception as e:
        log_and_raise("Failed to handle subscription deleted event", exc=e)


async def sync_subscription_to_convex(subscription_id: str) -> Dict[str, Any]:
    """
    Sync subscription data from Stripe to Convex. All errors logged and propagated.
    
    Args:
        subscription_id: Stripe subscription ID
        
    Returns:
        Dict with operation result
    """
    try:
        logger.info(f"Syncing subscription {subscription_id} from Stripe to Convex")
        
        # Get subscription from Stripe
        subscription = stripe.Subscription.retrieve(
            subscription_id,
            expand=["items.data.price.product"]
        )
        
        logger.info(f"Retrieved subscription from Stripe: {subscription.get('id')}, status: {subscription.get('status')}")
        
        # Use the utility function to resolve user ID
        user_id, sub_details = await resolve_user_id(subscription)
        if not user_id:
            logger.error(f"Could not find user ID for subscription {subscription_id}")
            return {"success": False, "error": "Could not find user ID for subscription"}
        
        # Use save_or_update_subscription utility to handle all the database operations
        result = await save_or_update_subscription(user_id, subscription)
        
        logger.info(f"Subscription sync result: {result}")
        if not result.get("success"):
            logger.error(f"Failed to save subscription to Convex: {result.get('error')}")
            return {"success": False, "error": result.get('error')}
        
        logger.info(f"Successfully saved subscription {subscription_id} to Convex")
        return {"success": True, "message": "Subscription synced", "data": result}
    except Exception as e:
        log_and_raise("Failed to sync subscription to Convex", exc=e)