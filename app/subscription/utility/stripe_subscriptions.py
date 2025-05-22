"""
Subscription CRUD, plan/interval validation, and usage logic for Stripe.
"""
# Import stripe_init first to ensure API key is set
from app.subscription.utility import stripe_init
import stripe
from fastapi import HTTPException
from datetime import datetime
from app.subscription.utility.stripe_utils import validate_plan_and_interval, log_and_raise
from app.subscription.utility.stripe_customers import attach_and_set_default_payment_method
import asyncio
from app.convex_toolkit.api.stripe_convex import (
    get_customer_id_from_db, get_subscription_id_from_db, save_subscription_to_db,
    update_subscription_in_db, get_subscription_from_db, get_subscription_item_id, get_user_id_from_subscription
)
import asyncio
import logging
from typing import Dict, Any, Optional

logger = logging.getLogger("stripe_subscriptions")

async def create_subscription(user_id: str, payment_method_id: str, price_id: str, metadata: dict = None):
    """Create a subscription for a user with the specified price and payment method.
    
    Args:
        user_id: The user's ID
        payment_method_id: The Stripe payment method ID
        price_id: The Stripe price ID
        metadata: Optional metadata to attach to the subscription
        
    Returns:
        The created Stripe subscription object
        
    Raises:
        HTTPException: If there's an error creating the subscription
    """
    customer_id = await get_customer_id_from_db(user_id)
    if not customer_id:
        log_and_raise("Customer not found", status_code=404)
    
    # Attach payment method to customer and set as default
    await attach_and_set_default_payment_method(customer_id, payment_method_id)
    
    # Prepare subscription parameters
    subscription_params = {
        "customer": customer_id,
        "items": [{"price": price_id}],
        "payment_behavior": "default_incomplete",
        "expand": ["latest_invoice.payment_intent", "items.data"],
        "metadata": metadata or {"user_id": user_id}
    }
    
    try:
        # Create the subscription
        subscription = stripe.Subscription.create(**subscription_params)
        
        # Extract plan and interval from metadata or try to infer
        plan_id = metadata.get("plan_id") if metadata else None
        interval = metadata.get("interval") if metadata else None
        
        # Default included requests based on plan
        included_requests = metadata.get("included_requests") if metadata else None
        
        if not plan_id or not interval:
            # Try to infer from price
            price = stripe.Price.retrieve(price_id)
            product = stripe.Product.retrieve(price.product)
            
            # Map Stripe product IDs to plan IDs
            product_to_plan = {
                "prod_SK69e1FboMpPN6": "basic",  # HeyContent Basic
                "prod_SK69CRqOckPpNm": "pro"     # HeyContent Pro
            }
            
            plan_id = product_to_plan.get(product.id) or product.metadata.get("plan_id") or "basic"
            interval = price.recurring.interval if price.recurring else "month"
            
            # Set default included requests based on plan
            if included_requests is None:
                if plan_id == "basic":
                    included_requests = 100
                elif plan_id == "pro":
                    included_requests = 500
                else:
                    included_requests = 100
        
        # Get subscription item ID for metered billing if available
        subscription_item_id = None
        if subscription.items and subscription.items.data:
            subscription_item_id = subscription.items.data[0].id
        
        logger.info(f"Creating subscription with plan_id={plan_id}, interval={interval}")
        
        # Save subscription to database with all required parameters
        save_result = await save_subscription_to_db(
            user_id=user_id,
            stripe_subscription_id=subscription.id,
            stripe_customer_id=customer_id,
            status=subscription.status,
            current_period_start=subscription.current_period_start,
            current_period_end=subscription.current_period_end,
            cancel_at_period_end=subscription.cancel_at_period_end,
            plan_id=plan_id,
            interval=interval,
            price_id=price_id,
            included_requests=included_requests,
            used_requests=0,
            subscription_item_id=subscription_item_id
        )
        
        logger.info(f"Subscription save result: {save_result}")
        
        # Return the subscription object
        return subscription
    except stripe.error.StripeError as e:
        log_and_raise("Failed to create subscription", exc=e)

async def cancel_subscription(user_id: str, cancel_at_period_end: bool = True, proration_behavior: str = None, cancellation_reason: str = None):
    """Cancel a subscription for a user.
    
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
    subscription_id = await get_subscription_id_from_db(user_id)
    if not subscription_id:
        log_and_raise("No active subscription found", status_code=404)
    
    try:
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
            logger.warning(f"Failed to update subscription in Convex: {result.get('error')}")
        
        # Return the updated subscription
        return subscription
    except stripe.error.StripeError as e:
        log_and_raise("Failed to cancel subscription", exc=e)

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

async def update_quantity(user_id: str, quantity: int, proration_behavior: str = "create_prorations"):
    """Update the quantity for a user's subscription.
    
    Args:
        user_id: The user's ID
        quantity: The new quantity for the subscription
        proration_behavior: How to handle prorations ("create_prorations" or "none")
        
    Returns:
        The updated Stripe subscription object
        
    Raises:
        HTTPException: If there's an error updating the quantity
    """
    # Validate quantity
    if quantity < 1:
        log_and_raise("Quantity must be at least 1", status_code=400)
    
    # Get subscription ID from database
    subscription_id = await get_subscription_id_from_db(user_id)
    if not subscription_id:
        log_and_raise("No active subscription found", status_code=404)
    
    try:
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
        
        # Update subscription in database
        result = await update_subscription_in_db(subscription_id, {
            "quantity": quantity,
            "current_period_end": updated_subscription.current_period_end,
            "status": updated_subscription.status
        })
        
        if not result.get("success"):
            logger.warning(f"Failed to update subscription in database: {result.get('error')}")
        
        # Return the updated subscription
        return updated_subscription
    except stripe.error.StripeError as e:
        log_and_raise("Failed to update subscription quantity", exc=e)


async def handle_subscription_updated(subscription_id: str, event_data: Dict[str, Any]) -> Dict[str, Any]:
    """Handle subscription updated event from Stripe webhook
    
    Args:
        subscription_id: Stripe subscription ID
        event_data: Subscription data from Stripe event
        
    Returns:
        Dict with operation result
    """
    try:
        logger.info(f"Handling subscription updated event for {subscription_id}")
        
        # Get user ID from subscription
        user_id = await get_user_id_from_subscription(subscription_id)
        if not user_id:
            logger.error(f"User not found for subscription {subscription_id}")
            return {"success": False, "error": "User not found"}
        
        # Extract relevant data from the event
        subscription = event_data.get('object', {})
        if not subscription:
            return {"success": False, "error": "No subscription data in event"}
        
        # Get price ID and product details
        price_id = None
        plan_id = None
        interval = "month"  # Default
        subscription_item_id = None
        
        if subscription.get('items', {}).get('data'):
            item = subscription['items']['data'][0]
            price_id = item.get('price', {}).get('id')
            subscription_item_id = item.get('id')
            
            # Try to get product details
            if price_id:
                try:
                    price = stripe.Price.retrieve(price_id)
                    product = stripe.Product.retrieve(price.product)
                    
                    # Map Stripe product IDs to plan IDs
                    product_to_plan = {
                        "prod_SK69e1FboMpPN6": "basic",  # HeyContent Basic
                        "prod_SK69CRqOckPpNm": "pro"     # HeyContent Pro
                    }
                    
                    plan_id = product_to_plan.get(product.id) or product.metadata.get("plan_id") or "basic"
                    interval = price.recurring.interval if price.recurring else "month"
                except Exception as e:
                    logger.error(f"Error retrieving price/product details: {e}")
        
        # Determine included_requests based on plan
        included_requests = None
        if plan_id == "basic":
            included_requests = 100
        elif plan_id == "pro":
            included_requests = 500
        else:
            included_requests = 100
        
        # Prepare data for Convex update
        update_data = {
            "status": subscription.get('status'),
            "current_period_end": subscription.get('current_period_end'),
            "cancel_at_period_end": subscription.get('cancel_at_period_end', False),
            "priceId": price_id,
            "includedRequests": included_requests
        }
        
        # Add plan_id and interval if available
        if plan_id:
            update_data["plan_id"] = plan_id
        if interval:
            update_data["interval"] = interval
        if subscription_item_id:
            update_data["subscriptionItemId"] = subscription_item_id
        
        # Update subscription in Convex
        logger.info(f"Updating subscription in Convex with data: {update_data}")
        result = await update_subscription_in_db(subscription_id, update_data)
        
        return result
    except Exception as e:
        logger.error(f"Error handling subscription updated event: {e}")
        return {"success": False, "error": str(e)}


async def handle_subscription_deleted(subscription_id: str) -> Dict[str, Any]:
    """Handle subscription deleted event from Stripe webhook
    
    Args:
        subscription_id: Stripe subscription ID
        
    Returns:
        Dict with operation result
    """
    try:
        logger.info(f"Handling subscription deleted event for {subscription_id}")
        
        # Get user ID from subscription
        user_id = await get_user_id_from_subscription(subscription_id)
        if not user_id:
            logger.error(f"User not found for subscription {subscription_id}")
            return {"success": False, "error": "User not found"}
        
        # Update subscription status to canceled in Convex
        update_data = {
            "status": "canceled",
            "cancel_at_period_end": True
        }
        
        # Update subscription in Convex
        result = await update_subscription_in_db(subscription_id, update_data)
        
        return result
    except Exception as e:
        logger.error(f"Error handling subscription deleted event: {e}")
        return {"success": False, "error": str(e)}


async def sync_subscription_to_convex(subscription_id: str) -> Dict[str, Any]:
    """Sync subscription data from Stripe to Convex
    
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
        
        # Create event data structure similar to webhook
        event_data = {
            "object": subscription
        }
        
        # Use the webhook handler to process the data
        result = await handle_subscription_updated(subscription_id, event_data)
        
        return result
    except Exception as e:
        logger.error(f"Error syncing subscription to Convex: {e}")
        return {"success": False, "error": str(e)}