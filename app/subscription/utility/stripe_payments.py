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
from app.subscription.utility.stripe_customers import get_or_create_customer
from app.config import FRONTEND_URL

logger = logging.getLogger("stripe_payments")

def create_checkout_session(user_id: str, email: str, name: str, plan_id: str, success_url: str, cancel_url: str):
    """
    Create a Stripe Checkout Session for subscription payment (embedded UI).

    Args:
        user_id: The user's ID
        email: The user's email
        name: The user's name
        plan_id: The plan ID (e.g., 'basic', 'pro') or price ID
        success_url: URL to redirect to on successful payment
        cancel_url: URL to redirect to if payment is cancelled

    Returns:
        dict: Contains the Checkout Session client_secret and session ID

    Raises:
        HTTPException: If there's an error creating the Checkout Session
    """
    try:
        # Get or create customer ID
        customer_id = get_customer_id_from_db(user_id)
        if not customer_id:
            get_or_create_customer(user_id, email, name)
            logger.warning(f"No Stripe customer ID found in DB for user {user_id}. Need to create a customer first.")
            log_and_raise(f"No Stripe customer found. Please create a customer for user {user_id} first using the /subscription/customer endpoint.", status_code=400)


        # Determine if plan_id is actually a price_id
        price_id = None
        if plan_id.startswith("price_"):
            price_id = plan_id
        else:
            log_and_raise(f"Invalid plan ID: {plan_id}. Not found in PRICE_CONFIG.", status_code=400)

        logger.info(f"Attempting to create Stripe Checkout Session for user_id: {user_id}, customer_id: {customer_id}, price_id: {price_id}")
        logger.debug(f"Checkout session parameters: customer='{customer_id}', price='{price_id}', success_url='{success_url}', cancel_url='{cancel_url}'")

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
        
        # Process the completed checkout session
        # This might involve updating the user's subscription status in your database
        logger.info(f"Checkout session completed for user {user_id}")
        return {"success": True, "message": "Checkout session processed"}
    
    elif event_type == "invoice.paid":
        invoice = event["data"]["object"]
        customer_id = invoice.get("customer")
        
        if not customer_id:
            logger.warning("No customer ID found in invoice")
            return {"success": False, "error": "No customer ID found"}
        
        # Process the paid invoice
        # This might involve extending the user's subscription period
        logger.info(f"Invoice paid for customer {customer_id}")
        return {"success": True, "message": "Invoice payment processed"}
    
    elif event_type == "invoice.payment_failed":
        invoice = event["data"]["object"]
        customer_id = invoice.get("customer")
        
        if not customer_id:
            logger.warning("No customer ID found in failed invoice")
            return {"success": False, "error": "No customer ID found"}
        
        # Handle the failed payment
        # This might involve notifying the user or updating subscription status
        logger.info(f"Invoice payment failed for customer {customer_id}")
        return {"success": True, "message": "Invoice payment failure handled"}
    
    return {"success": True, "message": f"Event {event_type} received but not processed"}
