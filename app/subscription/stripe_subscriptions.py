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
    save_or_update_subscription,
    update_subscription_in_db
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


async def create_subscription(user_id: str, payment_method_id: str, flat_price_id: str, metered_price_id: str, metadata: Optional[dict] = None) -> Dict[str, Any]:
    """
    Create a Stripe subscription with both flat and metered price items, attach/set payment method, and persist to Convex.
    Args:
        user_id: User ID in the system
        payment_method_id: Stripe payment method ID
        flat_price_id: Stripe flat price ID for the subscription
        metered_price_id: Stripe metered price ID for overages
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

        # Prepare subscription parameters with both flat and metered items
        subscription_params = {
            "customer": customer_id,
            "items": [
                {"price": flat_price_id, "quantity": 1},
                {"price": metered_price_id}  # Do NOT include quantity for metered
            ],
            "payment_behavior": "default_incomplete",
            "expand": ["items.data"],
            "metadata": metadata or {"user_id": user_id}
        }

        # Create subscription in Stripe using executor to avoid blocking the event loop
        loop = asyncio.get_running_loop()
        subscription = await loop.run_in_executor(
            None,  # Use default ThreadPoolExecutor
            lambda: stripe.Subscription.create(**subscription_params)
        )
        # Save to database
        result = await save_or_update_subscription(user_id, subscription, flat_price_id, metered_price_id)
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
    Cancel a subscription for a user, ensuring both Stripe and Convex (DB) are updated and in sync.
    Handles all valid Stripe terminal statuses and robustly syncs the DB using save_or_update_subscription.
    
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

        # If immediate cancellation is requested, delete the subscription in Stripe directly
        if not cancel_at_period_end:
            loop = asyncio.get_running_loop()
            subscription = await loop.run_in_executor(
                None,
                lambda: stripe.Subscription.delete(subscription_id)
            )
        else:
            # Prepare subscription update parameters
            update_params = {
                "cancel_at_period_end": cancel_at_period_end
            }
            if proration_behavior:
                update_params["proration_behavior"] = proration_behavior

            # Add cancellation reason to metadata if provided
            if cancellation_reason:
                loop = asyncio.get_running_loop()
                subscription_obj = await loop.run_in_executor(
                    None,
                    lambda: stripe.Subscription.retrieve(subscription_id)
                )
                metadata = dict(subscription_obj.metadata) if subscription_obj.metadata else {}
                metadata["cancellation_reason"] = cancellation_reason
                update_params["metadata"] = metadata

            # Update the subscription in Stripe
            loop = asyncio.get_running_loop()
            subscription = await loop.run_in_executor(
                None,
                lambda: stripe.Subscription.modify(subscription_id, **update_params)
            )

        # Robustly sync the DB using save_or_update_subscription (ensures all fields are correct)
        user_id_for_db = user_id
        # Try to resolve user_id from subscription if possible (for safety)
        try:
            from app.subscription.utility.subscription_utils import resolve_user_id
            resolved_user_id, _ = await resolve_user_id(subscription)
            if resolved_user_id:
                user_id_for_db = resolved_user_id
        except Exception:
            pass
        from app.subscription.utility.subscription_utils import save_or_update_subscription
        db_result = await save_or_update_subscription(user_id_for_db, subscription)
        if not db_result.get("success"):
            logger.warning(f"Failed to update subscription in database: {db_result.get('error')}")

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
        
        # Retrieve the payment method asynchronously to avoid blocking the event loop
        loop = asyncio.get_running_loop()
        payment_method = await loop.run_in_executor(
            None,  # Use default ThreadPoolExecutor
            lambda: stripe.PaymentMethod.retrieve(payment_method_id)
        )
        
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

