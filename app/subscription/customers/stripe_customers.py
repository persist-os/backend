"""
Stripe customer management: create, lookup, attach payment method, etc.
"""
# Import stripe_init first to ensure API key is set
from app.subscription.utility import stripe_init
import stripe
from fastapi import HTTPException
from app.convex_toolkit.api.stripe_convex import get_customer_id_from_db, save_customer
import logging

logger = logging.getLogger("stripe_customers")

import asyncio

async def get_or_create_customer(user_id: str, email: str, name: str = None):
    """
    Get existing Stripe customer or create a new one for the user.
    Returns the Stripe customer ID as a string.
    """
    # Check if customer already exists in Convex
    existing_customer_id = await get_customer_id_from_db(user_id)
    if existing_customer_id:
        logger.info(f"Customer already exists for user {user_id}: {existing_customer_id}")
        return existing_customer_id
    
    # Create new Stripe customer
    try:
        customer_data = {
            "email": email,
            "metadata": {"user_id": user_id}
        }
        if name:
            customer_data["name"] = name
        
        customer = stripe.Customer.create(**customer_data)
        
        # Save customer ID to Convex
        result = await save_customer(user_id, customer.id)
        if not result.get("success"):
            logger.warning(f"Failed to save customer to Convex: {result.get('error')}")
            
        logger.info(f"Created Stripe customer for user {user_id}: {customer.id}")
        return customer.id
    except stripe.error.StripeError as e:
        logger.error(f"Failed to create Stripe customer: {str(e)}")
        raise HTTPException(status_code=400, detail=str(e))

async def attach_and_set_default_payment_method(customer_id: str, payment_method_id: str):
    """
    Attach a payment method to a customer and set as default.
    """
    try:
        stripe.PaymentMethod.attach(payment_method_id, customer=customer_id)
        stripe.Customer.modify(
            customer_id,
            invoice_settings={"default_payment_method": payment_method_id}
        )
    except stripe.error.StripeError as e:
        logger.error(f"Failed to attach/set payment method: {str(e)}")
        raise HTTPException(status_code=400, detail=str(e))
