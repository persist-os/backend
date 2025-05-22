from fastapi import APIRouter, HTTPException, Request, Depends, status, Response
import logging
import stripe
import os
import json
import asyncio
import atexit
from redis import asyncio as aioredis
from typing import Optional

# Global variables
_rate_limiter = None
_rate_limiter_lock = asyncio.Lock()
_redis_client: Optional[aioredis.Redis] = None
from typing import Optional, Dict, Any, List, Union
from datetime import datetime

# Import models
from app.subscription.models.subscription_models import (
    CreateCustomerRequest, CreateSubscriptionRequest, CreatePlanRequest,
    CancelSubscriptionRequest, UpdatePaymentMethodRequest, CreateCheckoutSessionRequest, 
    CreatePortalSessionRequest, ReportUsageRequest, UsageSummaryResponse, SubscriptionResponse, 
    SubscriptionStatus, RateLimitResponse
)

# Import service layer
from app.subscription.subscription_service import (
    create_customer, create_subscription, cancel_subscription,
    update_payment_method, get_subscription_status,
    create_checkout_session, create_customer_portal_session, handle_webhook_event, report_usage,
    get_usage_summary, check_rate_limit, list_plans
)

# Import rate limiter with Stripe integration
from app.rate_limiter import create_stripe_rate_limiter
import redis.asyncio as redis

# Initialize logger
logger = logging.getLogger(__name__)

# Import utility functions for sync operation
from app.subscription.stripe_subscriptions import sync_subscription_to_convex

# Initialize router
router = APIRouter(prefix="/subscription", tags=["Subscription"])

# Register cleanup function for test teardown
@atexit.register
def cleanup_on_exit():
    """Cleanup resources when the process exits."""
    if _redis_client:
        try:
            # Close Redis connection synchronously
            asyncio.run(cleanup_rate_limiter())
        except Exception as e:
            logger.error(f"Error cleaning up on exit: {str(e)}")

# Initialize rate limiter
_rate_limiter = None

async def get_rate_limiter():
    """Get or initialize the Stripe rate limiter in a thread-safe manner."""
    global _rate_limiter, _redis_client
    
    async with _rate_limiter_lock:
        if _rate_limiter is None:
            redis_url = os.getenv("REDIS_URL")
            if redis_url:
                _redis_client = aioredis.from_url(redis_url)
                redis_client = _redis_client
            else:
                redis_client = None
            
            _rate_limiter = await create_stripe_rate_limiter(
                requests_per_window=1000,  # Default limit, overridden per-user based on plan
                window_minutes=60,         # 1 hour window
                stripe_event_name="api_requests",  # Match the Stripe meter name
                report_to_stripe=True,     # Enable Stripe reporting
                redis_client=redis_client   # Redis client for distributed rate limiting
            )
    
    return _rate_limiter

async def cleanup_rate_limiter():
    """Cleanup Redis client connection when no longer needed."""
    global _redis_client
    if _redis_client:
        try:
            await _redis_client.close()
        except Exception as e:
            logger.error(f"Error closing Redis client: {str(e)}")
        finally:
            _redis_client = None

# Register cleanup function for application shutdown
@router.on_event("shutdown")
async def shutdown_cleanup():
    """Cleanup resources on application shutdown."""
    await cleanup_rate_limiter()

@router.post("/customer", response_model=SubscriptionResponse, status_code=status.HTTP_201_CREATED)
async def create_customer_route(req: CreateCustomerRequest, response: Response):
    """Create or retrieve a Stripe customer
    
    This endpoint creates a new customer in Stripe or retrieves an existing one.
    It is idempotent - if a customer with the given user_id already exists, it will
    return the existing customer information.
    """
    try:
        # Call service layer to create customer
        customer = await create_customer(req.user_id, req.email, req.name)
        
        return {
            "success": True, 
            "message": "Customer created or retrieved successfully",
            "data": {"customer_id": customer["customer_id"]}
        }
    except HTTPException as e:
        # Pass through HTTP exceptions from service layer
        response.status_code = e.status_code
        return {
            "success": False,
            "error": e.detail
        }
    except Exception as e:
        # Log unexpected errors
        logger.error(f"Unexpected error creating customer: {str(e)}")
        response.status_code = status.HTTP_500_INTERNAL_SERVER_ERROR
        return {
            "success": False,
            "error": "Internal server error"
        }

@router.get("/plans", response_model=Dict[str, Any], status_code=status.HTTP_200_OK)
async def list_plans_route(response: Response):
    """List available subscription plans
    
    This endpoint returns all available subscription plans with their details,
    including price IDs, amounts, and features.
    """
    try:
        # Call service layer to list plans
        plans = list_plans()
        return {"success": True, "data": plans}
    except HTTPException as e:
        # Pass through HTTP exceptions from service layer
        response.status_code = e.status_code
        return {"success": False, "error": e.detail}
    except Exception as e:
        # Log unexpected errors
        logger.error(f"Unexpected error listing plans: {str(e)}")
        response.status_code = status.HTTP_500_INTERNAL_SERVER_ERROR
        return {"success": False, "error": "Internal server error"}

@router.post("", response_model=SubscriptionResponse, status_code=status.HTTP_201_CREATED)
async def create_subscription_route(req: CreateSubscriptionRequest, response: Response):
    """Create a new subscription
    
    This endpoint creates a new subscription in Stripe for the specified user and plan.
    It supports both monthly and yearly billing intervals.
    """
    try:
        # Call service layer to create subscription
        subscription_data = await create_subscription(
            user_id=req.user_id,
            plan_id=req.plan_id,
            payment_method_id=req.payment_method_id,
            interval=req.interval or "monthly",
        
        )
        
        return {
            "success": True,
            "message": "Subscription created successfully",
            "data": subscription_data
        }
    except HTTPException as e:
        # Pass through HTTP exceptions from service layer
        response.status_code = e.status_code
        return {
            "success": False,
            "error": e.detail
        }
    except Exception as e:
        # Log unexpected errors
        logger.error(f"Unexpected error creating subscription: {str(e)}")
        response.status_code = status.HTTP_500_INTERNAL_SERVER_ERROR
        return {
            "success": False,
            "error": f"Internal server error: {str(e)}"
        }

@router.post("/cancel", response_model=SubscriptionResponse, status_code=status.HTTP_200_OK)
async def cancel_subscription_route(req: CancelSubscriptionRequest, response: Response):
    """Cancel an existing subscription
    
    This endpoint cancels a subscription for the specified user.
    It supports cancellation at period end or immediate cancellation.
    """
    try:
        # Call service layer to cancel subscription
        subscription_data = await cancel_subscription(
            user_id=req.user_id,
            cancel_at_period_end=req.cancel_at_period_end,
            proration_behavior=req.proration_behavior,
            cancellation_reason=req.cancellation_reason
        )
        
        return {
            "success": True,
            "message": "Subscription cancelled successfully",
            "data": subscription_data
        }
    except HTTPException as e:
        # Pass through HTTP exceptions from service layer
        response.status_code = e.status_code
        return {
            "success": False,
            "error": e.detail
        }
    except Exception as e:
        # Log unexpected errors
        logger.error(f"Unexpected error cancelling subscription: {str(e)}")
        response.status_code = status.HTTP_500_INTERNAL_SERVER_ERROR
        return {
            "success": False,
            "error": "Internal server error"
        }

@router.post("/payment-method", response_model=SubscriptionResponse, status_code=status.HTTP_200_OK)
async def update_payment_method_route(req: UpdatePaymentMethodRequest, response: Response):
    """Update the default payment method for a subscription
    
    This endpoint updates the default payment method for a user's subscription.
    """
    try:
        # Call service layer to update payment method
        payment_method_data = await update_payment_method(req.user_id, req.payment_method_id)
        
        return {
            "success": True,
            "message": "Payment method updated successfully",
            "data": payment_method_data
        }
    except HTTPException as e:
        # Pass through HTTP exceptions from service layer
        response.status_code = e.status_code
        return {
            "success": False,
            "error": e.detail
        }
    except Exception as e:
        # Log unexpected errors
        logger.error(f"Unexpected error updating payment method: {str(e)}")
        response.status_code = status.HTTP_500_INTERNAL_SERVER_ERROR
        return {
            "success": False,
            "error": f"Internal server error: {str(e)}"
        }

@router.get("/status/{user_id}", response_model=SubscriptionStatus, status_code=status.HTTP_200_OK)
async def get_status_route(user_id: str, response: Response):
    """Get subscription status for a user
    
    This endpoint retrieves the current subscription status for a user,
    including plan type, quotas, and billing information.
    
    Args:
        user_id: The user's ID
        
    Returns:
        SubscriptionStatus with subscription details
    """
    try:
        # Call service layer to get subscription status - now it's async so use await
        status_data = await get_subscription_status(user_id)
        
        # Map invalid status values to valid ones
        if status_data.get('status') == 'inactive':
            status_data['status'] = 'canceled'
            
        if status_data.get('plan_type') == 'basic_monthly':
            status_data['plan_type'] = 'monthly_basic'
        elif status_data.get('plan_type') == 'pro_monthly':
            status_data['plan_type'] = 'monthly_pro'
        elif status_data.get('plan_type') == 'basic_yearly':
            status_data['plan_type'] = 'yearly_basic'
        elif status_data.get('plan_type') == 'pro_yearly':
            status_data['plan_type'] = 'yearly_pro'
            
        logger.info(f"Mapped subscription status for user {user_id}: {status_data}")
        return status_data
    except HTTPException as e:
        # Pass through HTTP exceptions from service layer
        response.status_code = e.status_code
        return {
            "success": False,
            "error": e.detail,
            "is_subscribed": False,
            "plan_type": "none",
            "current_period_end": None
        }
    except Exception as e:
        # Log unexpected errors
        logger.error(f"Unexpected error getting subscription status: {str(e)}")
        response.status_code = status.HTTP_500_INTERNAL_SERVER_ERROR
        return {
            "success": False,
            "error": "Internal server error",
            "is_subscribed": False,
            "plan_type": "none",
            "current_period_end": None
        }

@router.post("/checkout-session", response_model=SubscriptionResponse, status_code=status.HTTP_200_OK)
async def create_checkout_session_route(req: CreateCheckoutSessionRequest, response: Response):
    """
    Create a Stripe Checkout Session for subscription payment (embedded UI).

    This endpoint creates an embedded Checkout Session for a user to subscribe to a plan.
    It returns a client_secret and session_id, which the client uses to mount the embedded Checkout UI.
    """
    logger.info(f"[CheckoutSession] Incoming request: user_id={req.user_id}, price_id={req.price_id}")
    try:
        # For compatibility, price_id is passed as plan_id to the service layer
        logger.info(f"[CheckoutSession] Calling create_checkout_session with user_id={req.user_id}, plan_id={req.price_id} (price_id)")
        session_data = await create_checkout_session(
            user_id=req.user_id,
            email=req.email,
            name=req.name,
            plan_id=req.price_id,  # price_id is used as plan_id for compatibility; see service logic
        )
        return {
            "success": True,
            "message": "Embedded Checkout Session created successfully",
            "data": session_data
        }
    except HTTPException as e:
        logger.warning(f"[CheckoutSession] HTTPException: {e.detail}")
        response.status_code = e.status_code
        return {
            "success": False,
            "error": e.detail
        }
    except Exception as e:
        logger.error(f"[CheckoutSession] Unexpected error: {str(e)}")
        response.status_code = status.HTTP_500_INTERNAL_SERVER_ERROR
        return {
            "success": False,
            "error": "Internal server error"
        }

@router.post("/portal-session", response_model=SubscriptionResponse, status_code=status.HTTP_200_OK)
async def create_portal_session_route(req: CreatePortalSessionRequest, response: Response):
    """Create a Stripe Customer Portal Session
    
    This endpoint creates a customer portal session for a user to manage their subscription.
    It returns a URL that the client can redirect to for the portal.
    """
    logger.info(f"[PortalSession] Incoming request: user_id={req.user_id}")
    try:
        # Call service layer to create portal session
        portal_session = await create_customer_portal_session(
            user_id=req.user_id,
            email=req.email if hasattr(req, 'email') else None,
            return_url=req.return_url
        )
        
        return {
            "success": True,
            "message": "Portal session created successfully",
            "data": portal_session
        }
    except HTTPException as e:
        logger.warning(f"[PortalSession] HTTPException: {e.detail}")
        response.status_code = e.status_code
        return {
            "success": False,
            "error": e.detail
        }
    except Exception as e:
        logger.error(f"[PortalSession] Unexpected error: {str(e)}")
        response.status_code = status.HTTP_500_INTERNAL_SERVER_ERROR
        return {
            "success": False,
            "error": "Internal server error"
        }

@router.post("/report-usage", response_model=SubscriptionResponse, status_code=status.HTTP_200_OK)
async def report_usage_route(req: ReportUsageRequest, response: Response):
    """Report usage for metered billing with rate limiting
    
    This endpoint reports usage for a user's subscription and checks rate limits.
    It integrates with Stripe's usage-based billing system.
    """
    try:
        # Get rate limiter
        rate_limiter = await get_rate_limiter()
        
        # Call service layer to report usage with rate limiting
        usage_data = await report_usage(
            user_id=req.user_id,
            quantity=req.quantity,
            meter_name=req.meter_name,
            timestamp=req.timestamp,
            rate_limiter=rate_limiter
        )
        
        # Check if rate limit was exceeded
        if not usage_data.get("success", True):
            response.status_code = status.HTTP_429_TOO_MANY_REQUESTS
            
        return {
            "success": usage_data.get("success", True),
            "message": usage_data.get("message", "Usage reported successfully"),
            "error": usage_data.get("error", None),
            "data": {
                "quantity": req.quantity,
                "remaining": usage_data.get("remaining", 0),
                "retry_after": usage_data.get("retry_after", None)
            }
        }
    except HTTPException as e:
        # Pass through HTTP exceptions from service layer
        response.status_code = e.status_code
        return {
            "success": False,
            "error": e.detail
        }
    except Exception as e:
        # Log unexpected errors
        logger.error(f"Unexpected error reporting usage: {str(e)}")
        response.status_code = status.HTTP_500_INTERNAL_SERVER_ERROR
        return {
            "success": False,
            "error": "Internal server error"
        }

@router.get("/usage/{user_id}", response_model=UsageSummaryResponse, status_code=status.HTTP_200_OK)
async def get_usage_route(user_id: str, response: Response, meter_name: str = "api_requests"):
    """Get usage summary for current billing period
    
    This endpoint retrieves the usage summary for a user's subscription,
    including total usage and usage records for the current billing period.
    """
    try:
        # Call service layer to get usage summary
        usage_data = await get_usage_summary(user_id, meter_name)
        return usage_data
    except HTTPException as e:
        # Pass through HTTP exceptions from service layer
        response.status_code = e.status_code
        return {
            "success": False,
            "error": e.detail,
            "total_usage": 0,
            "usage_records": []
        }
    except Exception as e:
        # Log unexpected errors
        logger.error(f"Unexpected error getting usage summary: {str(e)}")
        response.status_code = status.HTTP_500_INTERNAL_SERVER_ERROR
        return {
            "success": False,
            "error": "Internal server error",
            "total_usage": 0,
            "usage_records": []
        }

@router.get("/rate-limit/{user_id}", response_model=RateLimitResponse)
async def check_rate_limit_route(user_id: str, response: Response):
    """Check current rate limit status without consuming it
    
    This endpoint checks the current rate limit status for a user without
    consuming the rate limit. It is useful for clients to check if they
    can make a request before actually making it.
    """
    try:
        # Get rate limiter
        rate_limiter = await get_rate_limiter()
        
        # Call service layer to check rate limit
        rate_limit_data = await check_rate_limit(user_id, rate_limiter)
        
        return {
            "success": True,
            "rate_limit": rate_limit_data
        }
    except HTTPException as e:
        # Pass through HTTP exceptions from service layer
        response.status_code = e.status_code
        return {
            "success": False,
            "error": e.detail
        }
    except Exception as e:
        # Log unexpected errors
        logger.error(f"Unexpected error checking rate limit: {str(e)}")
        response.status_code = status.HTTP_500_INTERNAL_SERVER_ERROR
        return {
            "success": False,
            "error": "Internal server error"
        }

@router.post("/sync-subscription/{subscription_id}", response_model=Dict[str, Any], status_code=status.HTTP_200_OK)
async def sync_subscription_route(subscription_id: str, response: Response):
    """
    Manually sync a subscription from Stripe to Convex
    
    This endpoint manually triggers a sync of subscription data from Stripe to Convex.
    It's useful for debugging or ensuring data consistency after changes.
    
    Args:
        subscription_id: The Stripe subscription ID to sync
        
    Returns:
        Dict with operation result
    """
    try:
        logger.info(f"Manual sync requested for subscription {subscription_id}")
        
        # Call the sync function
        result = await sync_subscription_to_convex(subscription_id)
        
        if not result.get("success"):
            response.status_code = status.HTTP_400_BAD_REQUEST
            logger.error(f"Failed to sync subscription: {result.get('error')}")
        else:
            logger.info(f"Successfully synced subscription {subscription_id}")
            
        return result
    except Exception as e:
        logger.error(f"Error syncing subscription {subscription_id}: {str(e)}")
        response.status_code = status.HTTP_500_INTERNAL_SERVER_ERROR
        return {"success": False, "error": str(e)}

@router.post("/webhook")
async def stripe_webhook_route(request: Request, response: Response):
    """Handle Stripe webhook events
    
    This endpoint handles webhook events from Stripe, such as subscription updates,
    payment successes/failures, and other events.
    """
    try:
        # Check for the Stripe signature header first
        signature = request.headers.get("stripe-signature")
        if not signature:
            logger.error("Missing Stripe-Signature header")
            response.status_code = status.HTTP_400_BAD_REQUEST
            return {"success": False, "error": "Missing Stripe-Signature header"}
            
        logger.info(f"Received webhook request with signature: {signature[:10]}...")
        
        # Get the webhook secret from environment variables
        webhook_secret = os.getenv("STRIPE_WEBHOOK_SECRET")
        if not webhook_secret:
            logger.error("STRIPE_WEBHOOK_SECRET not set in environment variables")
            response.status_code = status.HTTP_500_INTERNAL_SERVER_ERROR
            return {"success": False, "error": "Webhook secret not configured"}
        
        # Get the raw request body and decode it to UTF-8
        try:
            payload_bytes = await request.body()
            logger.debug(f"Webhook payload size: {len(payload_bytes)} bytes")
            
            # Convert bytes to string for Stripe's construct_event
            payload_str = payload_bytes.decode('utf-8')
        except UnicodeDecodeError as e:
            logger.error(f"Failed to decode webhook payload: {str(e)}")
            response.status_code = status.HTTP_400_BAD_REQUEST
            return {"success": False, "error": "Invalid payload encoding"}
        
        # Verify the event with the decoded payload
        try:
            event = stripe.Webhook.construct_event(
                payload_str,  # Use the decoded string here
                signature,
                webhook_secret
            )
            logger.info(f"Webhook event verified: {event.get('type')} (ID: {event.get('id')})")
            # Log a redacted version of the event data to avoid logging sensitive information
            event_data = event.get('data', {}).get('object', {})
            redacted_data = {k: '[REDACTED]' if k in ['number', 'cvc', 'exp_month', 'exp_year'] else v 
                          for k, v in event_data.items()}
            logger.debug(f"Event data: {json.dumps(redacted_data, indent=2)}")
        except stripe.error.SignatureVerificationError as e:
            logger.error(f"Invalid signature in Stripe webhook: {str(e)}")
            response.status_code = status.HTTP_400_BAD_REQUEST
            return {"success": False, "error": "Invalid signature"}
        except Exception as e:
            logger.error(f"Error constructing webhook event: {str(e)}", exc_info=True)
            response.status_code = status.HTTP_400_BAD_REQUEST
            return {"success": False, "error": "Invalid webhook payload"}
        
        # Call service layer to handle the webhook event
        logger.info(f"Processing webhook event: {event.get('type')}")
        result = await handle_webhook_event(event)
        
        # Log the result of handling the webhook
        if result.get("success"):
            logger.info(f"Successfully processed webhook: {event.get('type')}")
            logger.debug(f"Webhook processing result: {json.dumps(result, indent=2)}")
        else:
            logger.error(f"Failed to process webhook: {result.get('error')}")
        
        return {"success": True, "message": f"Webhook processed: {event.get('type')}", "data": result}
    except HTTPException as e:
        # Pass through HTTP exceptions from service layer
        logger.error(f"HTTP exception in webhook handler: {e.detail} (status: {e.status_code})")
        response.status_code = e.status_code
        return {"success": False, "error": e.detail}
    except Exception as e:
        # Log unexpected errors
        logger.error(f"Unexpected error handling webhook: {str(e)}")
        response.status_code = status.HTTP_500_INTERNAL_SERVER_ERROR
        return {"success": False, "error": "Internal server error"}