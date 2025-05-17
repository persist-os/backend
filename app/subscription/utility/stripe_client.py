import stripe
import logging
import time
import json
from datetime import datetime
from typing import Dict, Any, Optional, List, Union
from fastapi import HTTPException, Request
from app.config import STRIPE_API_KEY, SUBSCRIPTION_TIERS
from app.subscription.utility.subscription_models import UpdatePaymentMethodRequest
from app.convex_toolkit.api.stripe_convex import (
    save_customer, get_customer_id_from_db, save_subscription_to_db,
    update_subscription_in_db, get_user_id_from_subscription,
    get_subscription_id_from_db, get_subscription_from_db,
    get_subscription_item_id
)

# Initialize Stripe
stripe.api_key = STRIPE_API_KEY
logger = logging.getLogger(__name__)

# Stripe product and price IDs
STRIPE_PRODUCTS = {
    "basic": "prod_SK69e1FboMpPN6",  # HeyContent Basic
    "pro": "prod_SK69CRqOckPpNm"    # HeyContent Pro
}

STRIPE_PRICES = {
    "basic": "price_1RPSD8HUK9gLy34mXfLOgdgB",  # Basic plan price ($15)
    "pro": "price_1RPSDCHUK9gLy34mNjjBT53L"     # Pro plan price ($25)
}

async def create_customer(user_id: str, email: str):
    """Create a Stripe customer for a user"""
    try:
        # Check if customer already exists in Convex
        existing_customer_id = await get_customer_id_from_db(user_id)
        if existing_customer_id:
            logger.info(f"Customer already exists for user {user_id}")
            return existing_customer_id
        
        # Create customer in Stripe
        customer = stripe.Customer.create(
            email=email,
            metadata={"user_id": user_id}
        )
        
        # Save customer ID to Convex
        result = await save_customer(user_id, customer.id)
        if not result.get("success"):
            logger.warning(f"Failed to save customer to Convex: {result.get('error')}")
        
        logger.info(f"Created Stripe customer for user {user_id}")
        return customer.id
    except stripe.error.StripeError as e:
        logger.error(f"Failed to create Stripe customer: {str(e)}")
        raise HTTPException(status_code=400, detail=str(e))

async def create_subscription(user_id: str, payment_method_id: str, plan_id: str):
    """Create a subscription for a customer"""
    try:
        # Get the customer ID from Convex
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
        price_id = STRIPE_PRICES.get(plan_id.lower())
        if not price_id:
            raise HTTPException(status_code=400, detail=f"Invalid plan ID: {plan_id}")
        
        # Create the subscription
        subscription = stripe.Subscription.create(
            customer=customer_id,
            items=[{"price": price_id}],
            payment_behavior="default_incomplete",
            expand=["latest_invoice.payment_intent"],
            metadata={"user_id": user_id}
        )
        
        # Save subscription details to Convex
        await save_subscription_to_db(
            user_id=user_id,
            stripe_subscription_id=subscription.id,
            stripe_customer_id=customer_id,
            status=subscription.status,
            current_period_start=subscription.current_period_start,
            current_period_end=subscription.current_period_end,
            cancel_at_period_end=subscription.cancel_at_period_end,
            plan_id=plan_id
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
        # Get subscription ID from Convex
        subscription_id = await get_subscription_id_from_db(user_id)
        if not subscription_id:
            raise HTTPException(status_code=404, detail="No active subscription found")
            
        # Cancel at period end
        subscription = stripe.Subscription.modify(
            subscription_id,
            cancel_at_period_end=True
        )
        
        # Update subscription in Convex
        result = await update_subscription_in_db(subscription_id, {
            "cancel_at_period_end": True,
            "status": subscription.status,
            "current_period_end": subscription.current_period_end
        })
        
        if not result.get("success"):
            logger.warning(f"Failed to update subscription in Convex: {result.get('error')}")
        
        return {
            "success": True, 
            "message": "Subscription will be canceled at the end of the billing period",
            "current_period_end": datetime.fromtimestamp(subscription.current_period_end).isoformat()
        }
        
    except stripe.error.StripeError as e:
        logger.error(f"Failed to cancel subscription: {str(e)}")
        raise HTTPException(status_code=400, detail=str(e))

async def update_payment_method(req: UpdatePaymentMethodRequest):
    """Update the payment method for a subscription"""
    try:
        # Get customer ID from Convex
        customer_id = await get_customer_id_from_db(req.user_id)
        if not customer_id:
            raise HTTPException(status_code=404, detail="Customer not found")
            
        # Get subscription ID
        subscription_id = await get_subscription_id_from_db(req.user_id)
        if not subscription_id:
            raise HTTPException(status_code=404, detail="No active subscription found")
        
        # Attach payment method to customer
        stripe.PaymentMethod.attach(req.payment_method_id, customer=customer_id)
        
        # Set as default payment method
        stripe.Customer.modify(
            customer_id,
            invoice_settings={"default_payment_method": req.payment_method_id}
        )
        
        logger.info(f"Updated payment method for user {req.user_id}")
        
        return {
            "success": True,
            "message": "Payment method updated successfully"
        }
        
    except stripe.error.StripeError as e:
        logger.error(f"Failed to update payment method: {str(e)}")
        raise HTTPException(status_code=400, detail=str(e))

async def update_quantity(user_id: str, quantity: int):
    """Update subscription quantity"""
    try:
        # Get subscription ID from Convex
        subscription_id = await get_subscription_id_from_db(user_id)
        if not subscription_id:
            raise HTTPException(status_code=404, detail="No active subscription found")
        
        # Get subscription to find subscription item ID
        subscription = stripe.Subscription.retrieve(subscription_id)
        if not subscription.items.data or len(subscription.items.data) == 0:
            raise HTTPException(status_code=400, detail="No subscription items found")
        
        # Get the first subscription item (assuming single-item subscription)
        subscription_item_id = subscription.items.data[0].id
        
        # Update subscription quantity
        updated_subscription = stripe.Subscription.modify(
            subscription_id,
            items=[{
                "id": subscription_item_id,
                "quantity": quantity
            }],
            proration_behavior="create_prorations"
        )
        
        # Update in Convex
        result = await update_subscription_in_db(subscription_id, {
            "quantity": quantity,
            "current_period_end": updated_subscription.current_period_end
        })
        
        if not result.get("success"):
            logger.warning(f"Failed to update subscription in Convex: {result.get('error')}")
        
        logger.info(f"Updated subscription quantity for user {user_id} to {quantity}")
        
        return {
            "success": True,
            "message": f"Subscription quantity updated to {quantity}",
            "data": {
                "subscription_id": subscription_id,
                "quantity": quantity,
                "current_period_end": datetime.fromtimestamp(updated_subscription.current_period_end).isoformat()
            }
        }
        
    except stripe.error.StripeError as e:
        logger.error(f"Failed to update subscription quantity: {str(e)}")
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
        # Get subscription data from Convex
        subscription_data = await get_subscription_from_db(user_id)
        
        # Default to free tier if no subscription
        tier = "free"
        status = "inactive"
        current_period_end = None
        cancel_at_period_end = False
        
        if subscription_data:
            # If there's a subscription in Convex, get fresh data from Stripe
            stripe_subscription_id = subscription_data.get("stripeSubscriptionId")
            
            if stripe_subscription_id:
                try:
                    # Get the latest data from Stripe
                    subscription = stripe.Subscription.retrieve(stripe_subscription_id)
                    
                    status = subscription.status
                    if status == "active":
                        # Get the plan ID from subscription data
                        tier = subscription_data.get("planId", "free")
                        if isinstance(tier, dict) and tier.get("_id"):
                            # If it's a reference to a plan object, get the plan ID
                            tier = get_plan_id_from_price(subscription.items.data[0].price.id)
                        
                        current_period_end = datetime.fromtimestamp(subscription.current_period_end)
                        cancel_at_period_end = subscription.cancel_at_period_end
                        
                        # Update subscription in Convex if needed
                        if (subscription.current_period_end != subscription_data.get("currentPeriodEnd") or 
                            subscription.cancel_at_period_end != subscription_data.get("cancelAtPeriodEnd") or
                            status != subscription_data.get("status")):
                            
                            await update_subscription_in_db(stripe_subscription_id, {
                                "status": status,
                                "current_period_end": subscription.current_period_end,
                                "cancel_at_period_end": subscription.cancel_at_period_end
                            })
                except stripe.error.StripeError as e:
                    logger.error(f"Error retrieving subscription from Stripe: {str(e)}")
                    # Use the data from Convex as fallback
                    status = subscription_data.get("status", "inactive")
                    tier = subscription_data.get("planId", "free")
                    if isinstance(tier, dict) and tier.get("_id"):
                        tier = tier.get("name", "free").lower()
                    current_period_end = subscription_data.get("currentPeriodEnd")
                    if current_period_end:
                        current_period_end = datetime.fromtimestamp(current_period_end)
                    cancel_at_period_end = subscription_data.get("cancelAtPeriodEnd", False)
        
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

async def create_payment_link(user_id: str, price_id: str, success_url: str, cancel_url: str) -> Dict[str, Any]:
    """Create a Stripe Checkout payment link for a subscription"""
    try:
        # Validate the price ID
        if not price_id or price_id not in STRIPE_PRICES.values():
            # Check if it's a plan ID instead of a price ID
            if price_id in STRIPE_PRICES:
                price_id = STRIPE_PRICES[price_id]
            else:
                logger.error(f"Invalid price ID: {price_id}")
                raise HTTPException(status_code=400, detail="Invalid price ID")
        
        # Get or create customer
        customer_id = await get_customer_id_from_db(user_id)
        
        # Create a Checkout Session
        checkout_session = stripe.checkout.Session.create(
            success_url=success_url,
            cancel_url=cancel_url,
            mode="subscription",
            line_items=[{
                "price": price_id,
                "quantity": 1,
            }],
            client_reference_id=user_id,
            customer=customer_id,  # Use existing customer if available
            metadata={
                "user_id": user_id
            }
        )
        
        logger.info(f"Created payment link for user {user_id}, price {price_id}")
        return {"url": checkout_session.url}
        
    except stripe.error.StripeError as e:
        logger.error(f"Failed to create payment link: {str(e)}")
        raise HTTPException(status_code=400, detail=str(e))

async def handle_webhook_event(payload: bytes, signature_header: str) -> Dict[str, Any]:
    """Handle Stripe webhook events"""
    try:
        # Verify webhook signature
        webhook_secret = STRIPE_API_KEY  # In production, use a dedicated webhook signing secret
        event = stripe.Webhook.construct_event(
            payload, signature_header, webhook_secret
        )
        
        event_data = event.data.object
        event_type = event.type
        
        logger.info(f"Processing Stripe webhook event: {event_type}")
        
        # Handle different event types
        if event_type == "checkout.session.completed":
            # A checkout was completed successfully
            customer_id = event_data.customer
            subscription_id = event_data.subscription
            user_id = event_data.client_reference_id or event_data.metadata.get("user_id")
            
            if not user_id:
                logger.error("No user_id found in checkout session")
                return {"status": "error", "message": "No user_id found"}
                
            # Retrieve the subscription to get details
            subscription = stripe.Subscription.retrieve(subscription_id)
            
            # Get the plan ID from the price
            price_id = subscription.items.data[0].price.id
            plan_id = get_plan_id_from_price(price_id)
            
            # Create or update the subscription in Convex
            result = await save_subscription_to_db(
                user_id=user_id,
                stripe_subscription_id=subscription_id,
                stripe_customer_id=customer_id,
                status=subscription.status,
                current_period_start=subscription.current_period_start,
                current_period_end=subscription.current_period_end,
                cancel_at_period_end=subscription.cancel_at_period_end,
                plan_id=plan_id
            )
            
            if not result.get("success"):
                logger.warning(f"Failed to save subscription to Convex: {result.get('error')}")
            
            logger.info(f"Checkout completed for user {user_id}, subscription {subscription_id}, plan {plan_id}")
            
        elif event_type == "customer.subscription.updated":
            # A subscription was updated
            subscription_id = event_data.id
            customer_id = event_data.customer
            status = event_data.status
            
            # Find the user_id from Convex using the subscription_id
            user_id = await get_user_id_from_subscription(subscription_id)
            if not user_id:
                logger.error(f"No user found for subscription {subscription_id}")
                return {"status": "error", "message": "No user found for subscription"}
                
            # Update the subscription in Convex
            result = await update_subscription_in_db(
                subscription_id=subscription_id,
                data={
                    "status": status,
                    "current_period_start": event_data.current_period_start,
                    "current_period_end": event_data.current_period_end,
                    "cancel_at_period_end": event_data.cancel_at_period_end
                }
            )
            
            if not result.get("success"):
                logger.warning(f"Failed to update subscription in Convex: {result.get('error')}")
            
            logger.info(f"Subscription updated for user {user_id}, new status: {status}")
            
        elif event_type == "customer.subscription.deleted":
            # A subscription was canceled or expired
            subscription_id = event_data.id
            
            # Find the user_id from Convex using the subscription_id
            user_id = await get_user_id_from_subscription(subscription_id)
            if not user_id:
                logger.error(f"No user found for subscription {subscription_id}")
                return {"status": "error", "message": "No user found for subscription"}
                
            # Mark the subscription as canceled in Convex
            result = await update_subscription_in_db(
                subscription_id=subscription_id,
                data={
                    "status": "canceled",
                    "cancel_at_period_end": False
                }
            )
            
            if not result.get("success"):
                logger.warning(f"Failed to update subscription in Convex: {result.get('error')}")
            
            logger.info(f"Subscription canceled for user {user_id}")
            
        elif event_type == "invoice.payment_succeeded":
            # An invoice was paid successfully
            invoice = event_data
            customer_id = invoice.customer
            subscription_id = invoice.subscription
            
            if subscription_id:
                # Find the user_id from Convex using the subscription_id
                user_id = await get_user_id_from_subscription(subscription_id)
                if not user_id:
                    logger.error(f"No user found for subscription {subscription_id}")
                    return {"status": "error", "message": "No user found for subscription"}
                
                # Update the subscription in Convex
                result = await update_subscription_in_db(
                    subscription_id=subscription_id,
                    data={
                        "status": "active",  # Payment succeeded, so subscription is active
                        "last_payment_date": int(time.time())
                    }
                )
                
                if not result.get("success"):
                    logger.warning(f"Failed to update subscription in Convex: {result.get('error')}")
                
                logger.info(f"Payment succeeded for user {user_id}, subscription {subscription_id}")
            
        elif event_type == "invoice.payment_failed":
            # An invoice payment failed
            invoice = event_data
            customer_id = invoice.customer
            subscription_id = invoice.subscription
            
            if subscription_id:
                # Find the user_id from Convex using the subscription_id
                user_id = await get_user_id_from_subscription(subscription_id)
                if not user_id:
                    logger.error(f"No user found for subscription {subscription_id}")
                    return {"status": "error", "message": "No user found for subscription"}
                
                # Update the subscription in Convex
                result = await update_subscription_in_db(
                    subscription_id=subscription_id,
                    data={
                        "status": "past_due"  # Payment failed, so subscription is past due
                    }
                )
                
                if not result.get("success"):
                    logger.warning(f"Failed to update subscription in Convex: {result.get('error')}")
                
                logger.info(f"Payment failed for user {user_id}, subscription {subscription_id}")
        
        return {"status": "success"}
        
    except stripe.error.SignatureVerificationError as e:
        logger.error(f"Invalid webhook signature: {str(e)}")
        raise HTTPException(status_code=400, detail="Invalid signature")
        
    except Exception as e:
        logger.error(f"Error processing webhook: {str(e)}")
        raise HTTPException(status_code=400, detail=str(e))

# Helper functions
def get_plan_id_from_price(price_id: str) -> str:
    """Get the plan ID from a price ID"""
    for plan_id, stripe_price_id in STRIPE_PRICES.items():
        if stripe_price_id == price_id:
            return plan_id
    return "free"  # Default to free if not found