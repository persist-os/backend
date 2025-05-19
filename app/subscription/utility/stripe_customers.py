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

def get_or_create_customer(user_id: str, email: str, name: str = None):
    """
    Get existing Stripe customer or create a new one for the user.
    """
    # get_customer_id_from_db is NOT an async function, so don't use await
    existing_customer_id = get_customer_id_from_db(user_id)
    if existing_customer_id:
        logger.info(f"Customer already exists for user {user_id}")
        return existing_customer_id
    
    try:
        # Create customer with name if provided
        customer_data = {
            "email": email,
            "metadata": {"user_id": user_id}
        }
        
        if name:
            customer_data["name"] = name
        
        # stripe.Customer.create is synchronous, not async
        customer = stripe.Customer.create(**customer_data)
        
        # save_customer is NOT an async function, so don't use await
        result = save_customer(user_id, customer.id)
        
        if not result.get("success"):
            logger.warning(f"Failed to save customer to Convex: {result.get('error')}")
        
        logger.info(f"Created Stripe customer for user {user_id}")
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
