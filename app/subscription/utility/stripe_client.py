import stripe
import logging
from fastapi import HTTPException
from app.config import STRIPE_API_KEY, STRIPE_PRICE_ID_BASIC, STRIPE_PRICE_ID_PREMIUM, SUBSCRIPTION_TIERS

# Initialize Stripe
stripe.api_key = STRIPE_API_KEY
logger = logging.getLogger(__name__)

async def create_customer(user_id: str, email: str):
    """Create a Stripe customer for a user"""
    try:
        customer = stripe.Customer.create(
            email=email,
            metadata={"user_id": user_id}
        )
        logger.info(f"Created Stripe customer for user {user_id}")
        return customer.id
    except stripe.error.StripeError as e:
        logger.error(f"Failed to create Stripe customer: {str(e)}")
        raise HTTPException(status_code=400, detail=str(e))

async def create_subscription(user_id: str, payment_method_id: str, plan_id: str):
    """Create a subscription for a customer"""
    try:
        # Get the customer ID (from your database or create)
        # For this example, assuming you store stripe_customer_id in your user database
        customer_id = await get_customer_id_from_db(user_id)
        if not customer_id:
            raise HTTPException(status_code=404, detail="Customer not found")
            
        # Attach payment method to customer
        stripe.PaymentMethod.attach(payment_method_id, customer=customer_id)
        
        # Set as default payment method
        stripe.Customer.modify(
            customer_id,
            invoice_settings={"default_payment_method": payment_method_id}
        )
        
        # Determine price ID based on plan
        price_id = STRIPE_PRICE_ID_BASIC if plan_id == "basic" else STRIPE_PRICE_ID_PREMIUM
        
        # Create the subscription
        subscription = stripe.Subscription.create(
            customer=customer_id,
            items=[{"price": price_id}],
            payment_behavior="default_incomplete",
            expand=["latest_invoice.payment_intent"],
            metadata={"user_id": user_id}
        )
        
        # Save subscription details to your database
        await save_subscription_to_db(
            user_id=user_id,
            stripe_subscription_id=subscription.id,
            plan_id=plan_id,
            status=subscription.status
        )
        
        return {
            "subscription_id": subscription.id,
            "client_secret": subscription.latest_invoice.payment_intent.client_secret,
            "status": subscription.status
        }
        
    except stripe.error.StripeError as e:
        logger.error(f"Failed to create subscription: {str(e)}")
        raise HTTPException(status_code=400, detail=str(e))

async def cancel_subscription(user_id: str):
    """Cancel a subscription"""
    try:
        # Get subscription ID from your database
        subscription_id = await get_subscription_id_from_db(user_id)
        if not subscription_id:
            raise HTTPException(status_code=404, detail="No active subscription found")
            
        # Cancel at period end
        stripe.Subscription.modify(
            subscription_id,
            cancel_at_period_end=True
        )
        
        # Update your database
        await update_subscription_in_db(subscription_id, {"cancel_at_period_end": True})
        
        return {"success": True, "message": "Subscription will be canceled at the end of the billing period"}
        
    except stripe.error.StripeError as e:
        logger.error(f"Failed to cancel subscription: {str(e)}")
        raise HTTPException(status_code=400, detail=str(e))

async def report_usage(user_id: str, meter_name: str, quantity: int = 1):
    """Report usage to Stripe for metered billing"""
    try:
        # Get subscription item ID from your database based on meter name
        subscription_item_id = await get_subscription_item_id(user_id, meter_name)
        if not subscription_item_id:
            # User doesn't have a metered subscription for this resource
            return
            
        # Report usage
        stripe.SubscriptionItem.create_usage_record(
            subscription_item_id,
            quantity=quantity,
            timestamp=int(time.time()),
            action='increment'
        )
        
        logger.info(f"Reported usage for user {user_id}: {quantity} units of {meter_name}")
        
    except stripe.error.StripeError as e:
        logger.error(f"Failed to report usage: {str(e)}")
        # Don't raise exception - we don't want API calls to fail just because usage reporting fails

async def get_subscription_status(user_id: str):
    """Get current subscription status and quotas for a user"""
    try:
        # Get from database first
        subscription_data = await get_subscription_from_db(user_id)
        
        # Default to free tier if no subscription
        tier = "free"
        status = "inactive"
        current_period_end = None
        cancel_at_period_end = False
        
        if subscription_data:
            # If there's an active subscription, get fresh data from Stripe
            subscription = stripe.Subscription.retrieve(subscription_data["stripe_subscription_id"])
            
            status = subscription.status
            if status == "active":
                tier = subscription_data["plan_id"]  # "basic" or "premium"
                current_period_end = datetime.fromtimestamp(subscription.current_period_end)
                cancel_at_period_end = subscription.cancel_at_period_end
        
        # Get quotas based on tier
        quotas = SUBSCRIPTION_TIERS.get(tier, SUBSCRIPTION_TIERS["free"])
        
        return {
            "user_id": user_id,
            "status": status,
            "plan_type": tier,
            "current_period_end": current_period_end,
            "cancel_at_period_end": cancel_at_period_end,
            "quotas": quotas
        }
        
    except Exception as e:
        logger.error(f"Error getting subscription status: {str(e)}")
        # If anything fails, return free tier as default
        return {
            "user_id": user_id,
            "status": "inactive",
            "plan_type": "free",
            "quotas": SUBSCRIPTION_TIERS["free"]
        }