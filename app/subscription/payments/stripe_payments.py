"""
Payment-related functionality for Stripe integrations.
This module handles checkout sessions, and payment methods.
"""
import asyncio
from typing import Any, Coroutine
# Import stripe_init first to ensure API key is set
from app.subscription.utility import stripe_init
import stripe
from fastapi import HTTPException
from datetime import datetime
import logging
from app.subscription.utility.stripe_utils import log_and_raise
from app.subscription.utility.price_config import PRICE_CONFIG
from app.convex_toolkit.api.stripe_convex import get_customer_id_from_db
from app.subscription.customers.stripe_customers import get_or_create_customer
from app.config import FRONTEND_URL

logger = logging.getLogger("stripe_payments")

async def create_checkout_session(user_id: str, email: str, name: str, plan_id: str):
    # NOTE: This function is async. You must await it wherever it is called.
    """
    Create a Stripe Checkout Session for subscription payment (embedded UI).

    Args:
        user_id: The user's ID
        email: The user's email
        name: The user's name
        plan_id: The plan ID (e.g., 'monthly_basic', 'monthly_pro', 'yearly_basic', 'yearly_pro') or price ID

    Returns:
        dict: Contains the Checkout Session client_secret and session ID

    Raises:
        HTTPException: If there's an error creating the Checkout Session
    """
    try:
        # Get or create customer ID
        customer_id = await get_customer_id_from_db(user_id)
        if not customer_id:
            logger.warning(f"No Stripe customer ID found in DB for user {user_id}. Creating new Stripe customer.")
            customer_id = await get_or_create_customer(user_id, email, name)
            if not customer_id:
                logger.error(f"Failed to create Stripe customer for user {user_id}.")
                log_and_raise(f"Failed to create Stripe customer for user {user_id}.", status_code=400)

        # Determine price IDs based on plan_id
        price_id = None
        is_metered = False
        flat_price_id = None
        metered_price_id = None
        original_plan_id = plan_id
        
        # Handle direct price ID (legacy support)
        if plan_id.startswith("price_"):
            # Check if this is a metered price
            try:
                # Run blocking Stripe call in a thread
                price = await asyncio.to_thread(stripe.Price.retrieve, plan_id)
                is_metered = hasattr(price, 'recurring') and price.recurring.usage_type == 'metered'
                
                # If it's a metered price, we need to find the corresponding flat fee price
                if is_metered:
                    logger.warning(f"Direct metered price ID provided: {plan_id}. Attempting to find corresponding flat fee price.")
                    
                    # Try to find the plan in our config by metered_price_id
                    found = False
                    for tier, tier_data in PRICE_CONFIG.items():
                        for interval, interval_data in tier_data.items():
                            if interval_data.get("metered_price_id") == plan_id:
                                flat_price_id = interval_data.get("flat_price_id")
                                price_id = flat_price_id
                                is_metered = False
                                logger.info(f"Found corresponding flat fee price {flat_price_id} for metered price {plan_id}")
                                found = True
                                break
                        if found:
                            break
                    
                    if not found:
                        logger.error(f"Could not find corresponding flat fee price for metered price {plan_id}")
                        log_and_raise(f"Cannot create checkout with metered price {plan_id}. Please use a flat fee price or a plan ID.", status_code=400)
                else:
                    # Not a metered price, use it directly
                    price_id = plan_id
                    flat_price_id = plan_id
                    logger.info(f"Using direct flat fee price ID: {plan_id}")
            except Exception as e:
                logger.error(f"Error retrieving price {plan_id}: {str(e)}")
                log_and_raise(f"Invalid price ID: {plan_id}. Error: {str(e)}", status_code=400)
        else:
            # Parse the plan ID to get the tier and interval
            # Expected format: "monthly_basic", "yearly_pro", etc.
            parts = plan_id.split("_")
            if len(parts) != 2:
                log_and_raise(f"Invalid plan ID format: {plan_id}. Expected format: 'interval_tier' (e.g., 'monthly_basic')", status_code=400)
                
            interval, tier = parts
            
            # Swap if in reverse order
            if interval in ["basic", "pro"] and tier in ["monthly", "yearly"]:
                interval, tier = tier, interval
                
            try:
                plan_info = PRICE_CONFIG[tier][interval]
                flat_price_id = plan_info["flat_price_id"]
                metered_price_id = plan_info["metered_price_id"]
                # Always use the flat price for checkout
                price_id = flat_price_id
                is_metered = False
                logger.info(f"Found plan info for {tier}/{interval}: flat_price_id={flat_price_id}, metered_price_id={metered_price_id}")
            except (KeyError, ValueError) as e:
                log_and_raise(f"Invalid plan ID: {plan_id}. Error: {str(e)}", status_code=400)

        logger.info(f"Attempting to create Stripe Checkout Session for user_id: {user_id}, customer_id: {customer_id}, price_id: {price_id}")
        
        # Prepare line items
        line_items = [{
            "price": price_id
        }]
        
        # Only add quantity for non-metered prices
        if not is_metered:
            line_items[0]["quantity"] = 1
        
        redirect_url = f"{FRONTEND_URL.rstrip('/')}/settings"
        
        # Create embedded Checkout Session
        # Note: We only include the flat fee in the checkout session
        # The metered component will be added to the subscription after checkout
        checkout_session = await asyncio.to_thread(
            stripe.checkout.Session.create,
            customer=customer_id,
            payment_method_types=["card"],
            line_items=line_items,
            mode="subscription",
            client_reference_id=user_id,
            metadata={
                "user_id": user_id,
                "plan_id": original_plan_id,  # Store the original plan ID
                "flat_price_id": flat_price_id,
                "metered_price_id": metered_price_id
            },
            ui_mode="embedded",
            return_url=redirect_url
        )

        logger.info(f"Created embedded Checkout Session for user {user_id}, plan {plan_id}")
        return {
            "client_secret": checkout_session.client_secret,
            "session_id": checkout_session.id
        }

    except stripe.error.StripeError as e:
        logger.error(f"Stripe API error occurred while creating embedded Checkout Session for user_id: {user_id}, price_id: {flat_price_id}.")
        logger.error(f"Stripe error type: {type(e).__name__}")
        logger.error(f"Stripe error message: {str(e)}")
        if hasattr(e, 'code') and e.code:
            logger.error(f"Stripe error code: {e.code}")
        if hasattr(e, 'param') and e.param:
            logger.error(f"Stripe error param: {e.param}")
        if hasattr(e, 'http_status') and e.http_status:
            logger.error(f"Stripe HTTP status: {e.http_status}")
        log_and_raise("Failed to create embedded Checkout Session due to Stripe API error", exc=e, status_code=getattr(e, 'http_status', 422))
    except Exception as e:
        logger.error(f"An unexpected error occurred in create_checkout_session for user_id: {user_id}: {str(e)}")
        log_and_raise("Error creating embedded Checkout Session", exc=e)


async def report_usage_to_stripe(subscription_id: str, usage_quantity: int):
    """
    Report usage for a metered subscription component.
    
    This should be called when a user exceeds their included request quota.
    
    Args:
        subscription_id: The Stripe subscription ID
        usage_quantity: The number of requests to report (only the excess beyond the included quota)
        
    Returns:
        dict: Result of the operation
        
    Raises:
        Exception: If there's an error reporting usage
    """
    try:
        if not subscription_id or not usage_quantity or usage_quantity <= 0:
            logger.warning(f"Invalid parameters for reporting usage: subscription_id={subscription_id}, usage_quantity={usage_quantity}")
            return {"success": False, "error": "Invalid parameters for reporting usage"}
            
        # Retrieve the subscription to get the metered subscription item ID
        subscription = await asyncio.to_thread(stripe.Subscription.retrieve, subscription_id)
        
        # Find the metered subscription item
        metered_item_id = None
        for item in subscription.items.data:
            # Check if this is a metered price
            if hasattr(item.price, 'recurring') and item.price.recurring.usage_type == 'metered':
                metered_item_id = item.id
                break
                
        if not metered_item_id:
            logger.warning(f"No metered subscription item found for subscription {subscription_id}")
            return {"success": False, "error": "No metered subscription item found"}
            
        # Report the usage
        import time
        usage_record = await asyncio.to_thread(
            stripe.SubscriptionItem.create_usage_record,
            metered_item_id,
            quantity=usage_quantity,
            timestamp=int(time.time()),
            action='increment'  # Add to the existing usage
        )
        
        logger.info(f"Successfully reported {usage_quantity} usage units for subscription {subscription_id}")
        return {"success": True, "usage_record": usage_record.id}
        
    except stripe.error.StripeError as e:
        logger.error(f"Stripe API error occurred while reporting usage for subscription {subscription_id}")
        logger.error(f"Stripe error type: {type(e).__name__}")
        logger.error(f"Stripe error message: {str(e)}")
        if hasattr(e, 'code') and e.code:
            logger.error(f"Stripe error code: {e.code}")
        if hasattr(e, 'http_status') and e.http_status:
            logger.error(f"Stripe HTTP status: {e.http_status}")
        raise
    except Exception as e:
        logger.error(f"An unexpected error occurred in report_usage_to_stripe for subscription {subscription_id}: {str(e)}")
        raise


async def handle_payment_webhook(event):
    """Handle payment-related webhook events from Stripe.
    
    Args:
        event: The Stripe webhook event
        
    Returns:
        dict: Result of the operation
    """
    event_type = event["type"]
    
    if event_type == "checkout.session.completed":
        session = event["data"]["object"]
        user_id = session.get("client_reference_id")
        
        if not user_id:
            logger.warning("No user ID found in checkout session")
            return {"success": False, "error": "No user ID found"}
        
        # Get subscription ID from the session
        subscription_id = session.get("subscription")
        if not subscription_id:
            logger.warning(f"No subscription ID found in checkout session for user {user_id}")
            return {"success": False, "error": "No subscription ID found in checkout session"}
        
        # Get metered price ID from metadata if available
        metered_price_id = session.get("metadata", {}).get("metered_price_id")
        
        # Add metered price component to the subscription if available
        if metered_price_id and metered_price_id.startswith("price_"):
            try:
                logger.info(f"Adding metered price component {metered_price_id} to subscription {subscription_id}")
                
                # Get the subscription to check existing items
                subscription = stripe.Subscription.retrieve(subscription_id)
                
                # Check if metered component already exists
                metered_item_exists = False
                for item in subscription.items.data:
                    if item.price.id == metered_price_id:
                        metered_item_exists = True
                        break
                
                # Only add if it doesn't exist
                if not metered_item_exists:
                    # Update the subscription to add the metered component
                    stripe.Subscription.modify(
                        subscription_id,
                        items=[
                            # Keep existing items
                            *[{"id": item.id} for item in subscription.items.data],
                            # Add metered component
                            {"price": metered_price_id}
                        ],
                        proration_behavior="none"
                    )
                    logger.info(f"Successfully added metered component to subscription {subscription_id}")
                else:
                    logger.info(f"Metered component already exists in subscription {subscription_id}")
            except Exception as e:
                logger.error(f"Error adding metered component to subscription: {str(e)}")
                # Continue with sync even if adding metered component fails
        
        # Import the sync function here to avoid circular imports
        from app.subscription.stripe_subscriptions import sync_subscription_to_convex
        
        try:
            # Sync the subscription data from Stripe to Convex
            logger.info(f"Syncing subscription {subscription_id} to Convex after checkout completion")
            result = await sync_subscription_to_convex(subscription_id)
            
            if result.get("success"):
                logger.info(f"Successfully synced subscription {subscription_id} to Convex")
                return {"success": True, "message": "Checkout session processed and subscription synced", "data": result}
            else:
                logger.error(f"Failed to sync subscription: {result.get('error')}")
                return {"success": False, "error": f"Failed to sync subscription: {result.get('error')}"}
        except Exception as e:
            logger.error(f"Error syncing subscription after checkout: {str(e)}")
            return {"success": False, "error": f"Error syncing subscription: {str(e)}"}
    
    elif event_type == "invoice.paid":
        invoice = event["data"]["object"]
        customer_id = invoice.get("customer")
        subscription_id = invoice.get("subscription")
        
        if not customer_id:
            logger.warning("No customer ID found in invoice")
            return {"success": False, "error": "No customer ID found"}
        
        if subscription_id:
            # Import the sync function here to avoid circular imports
            from app.subscription.stripe_subscriptions import sync_subscription_to_convex
            
            try:
                # Sync the subscription data from Stripe to Convex
                logger.info(f"Syncing subscription {subscription_id} to Convex after invoice payment")
                result = await sync_subscription_to_convex(subscription_id)
                
                if result.get("success"):
                    logger.info(f"Successfully synced subscription {subscription_id} to Convex")
                    return {"success": True, "message": "Invoice payment processed and subscription synced", "data": result}
                else:
                    logger.error(f"Failed to sync subscription: {result.get('error')}")
                    return {"success": False, "error": f"Failed to sync subscription: {result.get('error')}"}
            except Exception as e:
                logger.error(f"Error syncing subscription after invoice payment: {str(e)}")
                return {"success": False, "error": f"Error syncing subscription: {str(e)}"}
        else:
            logger.info(f"Invoice paid for customer {customer_id}, but no subscription ID found")
            return {"success": True, "message": "Invoice payment processed (no subscription ID)"}
    
    elif event_type == "invoice.payment_failed":
        invoice = event["data"]["object"]
        customer_id = invoice.get("customer")
        subscription_id = invoice.get("subscription")
        
        if not customer_id:
            logger.warning("No customer ID found in failed invoice")
            return {"success": False, "error": "No customer ID found"}
        
        if subscription_id:
            # Import the sync function here to avoid circular imports
            from app.subscription.stripe_subscriptions import sync_subscription_to_convex
            
            try:
                # Sync the subscription data from Stripe to Convex to update its status
                logger.info(f"Syncing subscription {subscription_id} to Convex after payment failure")
                result = await sync_subscription_to_convex(subscription_id)
                
                if result.get("success"):
                    logger.info(f"Successfully synced subscription {subscription_id} to Convex with failed payment status")
                    return {"success": True, "message": "Invoice payment failure handled and subscription synced", "data": result}
                else:
                    logger.error(f"Failed to sync subscription after payment failure: {result.get('error')}")
                    return {"success": False, "error": f"Failed to sync subscription: {result.get('error')}"}
            except Exception as e:
                logger.error(f"Error syncing subscription after payment failure: {str(e)}")
                return {"success": False, "error": f"Error syncing subscription: {str(e)}"}
        else:
            logger.info(f"Invoice payment failed for customer {customer_id}, but no subscription ID found")
            return {"success": True, "message": "Invoice payment failure handled (no subscription ID)"}
    
    # Handle checkout.session.async_payment_succeeded
    elif event_type == "checkout.session.async_payment_succeeded":
        session = event["data"]["object"]
        user_id = session.get("client_reference_id")
        subscription_id = session.get("subscription")
        
        if not user_id:
            logger.warning("No user ID found in async payment success")
            return {"success": False, "error": "No user ID found"}
        
        if subscription_id:
            # Import the sync function here to avoid circular imports
            from app.subscription.stripe_subscriptions import sync_subscription_to_convex
            
            try:
                # Sync the subscription data from Stripe to Convex
                logger.info(f"Syncing subscription {subscription_id} to Convex after async payment success")
                result = await sync_subscription_to_convex(subscription_id)
                
                if result.get("success"):
                    logger.info(f"Successfully synced subscription {subscription_id} to Convex")
                    return {"success": True, "message": "Async payment succeeded and subscription synced", "data": result}
                else:
                    logger.error(f"Failed to sync subscription: {result.get('error')}")
                    return {"success": False, "error": f"Failed to sync subscription: {result.get('error')}"}
            except Exception as e:
                logger.error(f"Error syncing subscription after async payment: {str(e)}")
                return {"success": False, "error": f"Error syncing subscription: {str(e)}"}
        else:
            logger.info(f"Async payment succeeded for user {user_id}, but no subscription ID found")
            return {"success": True, "message": "Async payment succeeded (no subscription ID)"}
    
    # Handle checkout.session.async_payment_failed
    elif event_type == "checkout.session.async_payment_failed":
        session = event["data"]["object"]
        user_id = session.get("client_reference_id")
        
        if not user_id:
            logger.warning("No user ID found in async payment failure")
            return {"success": False, "error": "No user ID found"}
        
        logger.info(f"Async payment failed for user {user_id}")
        return {"success": True, "message": "Async payment failure handled"}
    
    # Handle payment_intent.succeeded
    elif event_type == "payment_intent.succeeded":
        payment_intent = event["data"]["object"]
        customer_id = payment_intent.get("customer")
        
        if not customer_id:
            logger.warning("No customer ID found in payment intent")
            return {"success": False, "error": "No customer ID found"}
        
        logger.info(f"Payment intent succeeded for customer {customer_id}")
        return {"success": True, "message": "Payment intent succeeded"}
    
    return {"success": True, "message": f"Event {event_type} received but not processed"}
