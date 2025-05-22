"""
Payment-related functionality for Stripe integrations.
This module handles checkout sessions, and payment methods.
"""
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


        # Determine if plan_id is actually a price_id
        price_id = None
        if plan_id.startswith("price_"):
            price_id = plan_id
        else:
            log_and_raise(f"Invalid plan ID: {plan_id}. Not found in PRICE_CONFIG.", status_code=400)

        logger.info(f"Attempting to create Stripe Checkout Session for user_id: {user_id}, customer_id: {customer_id}, price_id: {price_id}")
        logger.debug(f"Checkout session parameters: customer='{customer_id}', price='{price_id}'")

        redirect_url = f"{FRONTEND_URL.rstrip('/')}/settings"
        # Create embedded Checkout Session
        checkout_session = stripe.checkout.Session.create(
            customer=customer_id,
            payment_method_types=["card"],
            line_items=[{
                "price": price_id,
            }],
            mode="subscription",
            client_reference_id=user_id,
            metadata={
                "user_id": user_id,
                "plan_id": plan_id
            },
            ui_mode="embedded",
            return_url=redirect_url
        )

        logger.info(f"Created embedded Checkout Session for user {user_id}, plan {plan_id}")
        logger.debug(f"Checkout Session client_secret: {checkout_session.client_secret}")
        return {
            "client_secret": checkout_session.client_secret,
            "session_id": checkout_session.id
        }

    except stripe.error.StripeError as e:
        logger.error(f"Stripe API error occurred while creating embedded Checkout Session for user_id: {user_id}, price_id: {price_id}.")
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
