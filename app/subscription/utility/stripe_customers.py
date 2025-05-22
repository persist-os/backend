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

def get_or_create_customer(user_id: str, email: str, name: str = None):
    """
    Get existing Stripe customer or create a new one for the user (sync version).
    """
    existing_customer_id = get_customer_id_from_db(user_id)
    if existing_customer_id:
        logger.info(f"Customer already exists for user {user_id}")
        return existing_customer_id
    try:
        customer_data = {
            "email": email,
            "metadata": {"user_id": user_id}
        }
        if name:
            customer_data["name"] = name
        customer = stripe.Customer.create(**customer_data)
        result = save_customer(user_id, customer.id)
        if not result.get("success"):
            logger.warning(f"Failed to save customer to Convex: {result.get('error')}")
        logger.info(f"Created Stripe customer for user {user_id}")
        return customer.id
    except stripe.error.StripeError as e:
        logger.error(f"Failed to create Stripe customer: {str(e)}")
        raise HTTPException(status_code=400, detail=str(e))

async def async_get_or_create_customer(user_id: str, email: str, name: str = None):
    """
    Async version of get_or_create_customer for use in async flows.
    This runs sync DB and Stripe operations in a thread pool.
    """
    loop = asyncio.get_event_loop()
    # Run the synchronous get_customer_id_from_db in executor
    existing_customer_id = await loop.run_in_executor(None, lambda: get_customer_id_from_db(user_id))
    if existing_customer_id:
        logger.info(f"Customer already exists for user {user_id}")
        return existing_customer_id
    # Run the synchronous Stripe customer creation and save in executor
    def create_and_save():
        customer_data = {
            "email": email,
            "metadata": {"user_id": user_id}
        }
        if name:
            customer_data["name"] = name
        customer = stripe.Customer.create(**customer_data)
        result = save_customer(user_id, customer.id)
        if not result.get("success"):
            logger.warning(f"Failed to save customer to Convex: {result.get('error')}")
        logger.info(f"Created Stripe customer for user {user_id}")
        return customer.id
    try:
        customer_id = await loop.run_in_executor(None, create_and_save)
        return customer_id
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
