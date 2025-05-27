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

async def _stripe_customer_exists(customer_id: str) -> bool:
    """
    Check if a Stripe customer exists by ID.
    """
    try:
        stripe.Customer.retrieve(customer_id)
        return True
    except stripe.error.InvalidRequestError as e:
        if "No such customer" in str(e):
            return False
        raise
    except Exception as e:
        logger.error(f"Unexpected error checking Stripe customer existence: {str(e)}")
        raise

async def get_or_create_customer(user_id: str, email: str, name: str = None):
    """
    Get existing Stripe customer or create a new one for the user.
    Returns the Stripe customer ID as a string.
    """
    if not user_id:
        logger.error("Cannot get or create customer: user_id is empty")
        raise ValueError("User ID is required")
    if not email:
        logger.error("Cannot create customer: email is empty")
        raise ValueError("Email is required to create a customer")

    # Check if customer already exists in Convex
    existing_customer_id = await get_customer_id_from_db(user_id)
    if existing_customer_id:
        # Check if this customer exists in Stripe
        if await _stripe_customer_exists(existing_customer_id):
            logger.info(f"Customer already exists for user {user_id}: {existing_customer_id}")
            return existing_customer_id
        else:
            logger.warning(f"Customer ID {existing_customer_id} for user {user_id} not found in Stripe. Removing from Convex.")
            # Remove invalid customer from Convex
            await save_customer(user_id, None)

    # Also check if customer exists in Stripe by email
    try:
        customers = stripe.Customer.list(email=email, limit=1)
        if customers and customers.data:
            customer = customers.data[0]
            customer_metadata = getattr(customer, 'metadata', {})
            customer_user_id = customer_metadata.get('user_id')
            if customer_user_id and customer_user_id == user_id:
                logger.info(f"Found existing Stripe customer by email for user {user_id}: {customer.id}")
                result = await save_customer(user_id, customer.id)
                if not result.get("success"):
                    logger.warning(f"Failed to save customer to Convex: {result.get('error')}")
                return customer.id
            else:
                logger.warning(
                    f"Found existing Stripe customer with matching email but different user ID. "
                    f"Customer ID: {customer.id}, Expected user: {user_id}, Found user: {customer_user_id}"
                )
                # Continue to create a new customer if user_id doesn't match
    except Exception as e:
        logger.warning(f"Error checking for existing customer by email: {str(e)}")

    # Create new Stripe customer
    try:
        logger.info(f"Creating new Stripe customer for user {user_id} with email {email}")
        customer_data = {
            "email": email,
            "metadata": {"user_id": user_id}
        }
        if name:
            customer_data["name"] = name
        customer = stripe.Customer.create(**customer_data)
        logger.info(f"Saving customer ID {customer.id} to Convex for user {user_id}")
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
        # Use async version of the API calls
        await stripe.PaymentMethod.attach_async(payment_method_id, customer=customer_id)
        await stripe.Customer.modify_async(
            customer_id,
            invoice_settings={"default_payment_method": payment_method_id}
        )
    except stripe.error.StripeError as e:
        error_detail = str(e)
        status_code = getattr(e, 'http_status', 500)
        logger.error(f"Failed to attach/set payment method: {error_detail}")
        raise HTTPException(status_code=status_code, detail=error_detail)
