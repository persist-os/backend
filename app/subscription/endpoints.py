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
    cancel_subscription,
    report_usage,
    get_subscription_from_db,
    convex_get_usage_summary,
    get_last_reported_overage,
    get_price_info,
    create_customer, create_subscription, get_subscription_status,
    update_payment_method, create_checkout_session, create_customer_portal_session, handle_webhook_event, 
    get_usage_summary, check_rate_limit, list_plans
)

# Import Convex utilities
from app.convex_toolkit.api.stripe_convex import sync_subscription_to_convex

# Import rate limiter with Stripe integration
from app.rate_limiter import create_stripe_rate_limiter
import redis.asyncio as redis

# Initialize logger
logger = logging.getLogger(__name__)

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
            # Default to free tier limits (50 requests per hour)
            _rate_limiter = await create_stripe_rate_limiter(
                requests_per_window=50,  # Default free tier limit
                window_minutes=60,         # 1 hour window
                stripe_event_name="api_requests",  # Match the Stripe meter name
                report_to_stripe=True      # Enable Stripe reporting
            )
    
    return _rate_limiter

async def get_user_specific_rate_limiter(user_id: str):
    """Get a rate limiter configured for a specific user's plan."""
    try:
        # Get user's subscription status
        subscription_data = await get_subscription_from_db(user_id)
        
        if not subscription_data:
            # No subscription - use free tier limits
            requests_per_window = 50
        else:
            # Get plan info from price config
            plan_id = subscription_data.get("planId") or subscription_data.get("plan")
            interval = subscription_data.get("interval") or "monthly"
            
            if plan_id and interval:
                if plan_id.startswith("monthly_"):
                    plan_key = plan_id.replace("monthly_", "")
                    interval_key = "monthly"
                elif plan_id.startswith("yearly_"):
                    plan_key = plan_id.replace("yearly_", "")
                    interval_key = "yearly"
                else:
                    plan_key = plan_id
                    interval_key = interval
                
                try:
                    from app.subscription.utility.price_config import get_price_info
                    plan_info = get_price_info(plan_key, interval_key)
                    requests_per_window = plan_info["included_requests"]
                except ValueError:
                    # If plan not found in config, use default free tier
                    requests_per_window = 50
            else:
                requests_per_window = 50  # Default free tier limit
        
        # Create rate limiter with user-specific limits
        return await create_stripe_rate_limiter(
            requests_per_window=requests_per_window,
            window_minutes=60,  # 1 hour window
            stripe_event_name="api_requests",
            report_to_stripe=True
        )
    except Exception as e:
        logger.error(f"Error creating user-specific rate limiter for user {user_id}: {str(e)}")
        # Fall back to default rate limiter
        return await get_rate_limiter()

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

@router.post("/customer", response_model=SubscriptionResponse, status_code=status.HTTP_201_CREATED)
async def create_customer_route(req: CreateCustomerRequest, response: Response, request: Request):
    request.state.is_public = True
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
async def list_plans_route(response: Response, request: Request):
    request.state.is_public = True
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


@router.get("/usage-debug", response_model=SubscriptionResponse, status_code=status.HTTP_200_OK)
async def usage_debug(user_id: str, meter_name: str = "api_requests"):
    """Return computed usage and overage details without reporting to Stripe.

    Helpful for verifying whether pressing the Force Usage Billing button should
    create a positive overage delta.
    """
    try:
        sub = await get_subscription_from_db(user_id)
        if not sub:
            return {"success": False, "error": "No subscription found for this user"}

        raw_plan = (sub.get("planId") or sub.get("plan") or "").lower().strip()
        raw_interval = (sub.get("interval") or "").lower().strip()

        # Normalize interval text first
        if raw_interval in ("month", "monthly"):
            interval_key = "monthly"
        elif raw_interval in ("year", "yearly", "annual", "annually"):
            interval_key = "yearly"
        else:
            interval_key = raw_interval or None

        # Derive plan/interval from composite plan ids like 'monthly_pro' or 'pro_monthly'
        plan_key = None
        if raw_plan:
            tokens = [t for t in raw_plan.replace("-", "_").split("_") if t]
            if len(tokens) >= 2:
                # Try forms: interval_plan or plan_interval
                if tokens[0] in ("monthly", "month", "year", "yearly", "annual", "annually"):
                    # interval_plan
                    plan_key = tokens[-1]
                    if interval_key is None:
                        interval_key = "monthly" if tokens[0] in ("month", "monthly") else "yearly"
                elif tokens[-1] in ("monthly", "month", "year", "yearly", "annual", "annually"):
                    # plan_interval
                    plan_key = tokens[0]
                    if interval_key is None:
                        interval_key = "monthly" if tokens[-1] in ("month", "monthly") else "yearly"
        
        # Fallbacks if still missing
        plan_key = plan_key or raw_plan or None
        interval_key = interval_key or "monthly"
        price_info = get_price_info(plan_key, interval_key)
        included_requests = int(price_info.get("included_requests", 0))

        try:
            usage_summary = await convex_get_usage_summary(user_id, None)
            usage_total = int(usage_summary.get("total", 0) if usage_summary else 0)
        except Exception as e:
            logger.error(f"usage-debug: convex usage error: {e}")
            usage_total = 0

        last_reported = await get_last_reported_overage(user_id, meter_name, None)
        overage = max(usage_total - included_requests, 0)
        last_reported = int(last_reported or 0)
        delta = max(overage - last_reported, 0)

        return {
            "success": True,
            "data": {
                "plan": plan_key,
                "interval": interval_key,
                "included_requests": included_requests,
                "usage_total": usage_total,
                "last_reported_overage": last_reported,
                "overage": overage,
                "delta": delta,
            },
        }
    except Exception as e:
        logger.error(f"usage-debug failure: {e}")
        return {"success": False, "error": "Failed to compute usage debug info"}

@router.post("", response_model=SubscriptionResponse, status_code=status.HTTP_201_CREATED)
async def create_subscription_route(req: CreateSubscriptionRequest, response: Response, request: Request):
    request.state.is_public = True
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
async def cancel_subscription_route(req: CancelSubscriptionRequest, response: Response, request: Request):
    request.state.is_public = True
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
async def update_payment_method_route(req: UpdatePaymentMethodRequest, response: Response, request: Request):
    request.state.is_public = True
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

@router.get("/status", response_model=SubscriptionStatus, status_code=status.HTTP_200_OK)
async def get_current_user_status_route(response: Response, request: Request):
    """Get subscription status for the current authenticated user
    
    This endpoint retrieves the current subscription status for the authenticated user,
    including plan type, quotas, and billing information.
    
    Returns:
        SubscriptionStatus with subscription details
    """
    # Get user_id from request state (set by auth middleware)
    user_id = getattr(request.state, "user_id", None)
    if not user_id:
        response.status_code = status.HTTP_401_UNAUTHORIZED
        return {
            "success": False,
            "error": "User not authenticated",
            "is_subscribed": False,
            "plan_type": "none",
            "current_period_end": None
        }
    
    # Call the existing status route logic
    return await get_status_route(user_id, response, request)

@router.get("/status/{user_id}", response_model=SubscriptionStatus, status_code=status.HTTP_200_OK)
async def get_status_route(user_id: str, response: Response, request: Request):
    request.state.is_public = True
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
        logger.info(f"Full subscription status response for user {user_id}: {status_data}")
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
async def create_checkout_session_route(req: CreateCheckoutSessionRequest, response: Response, request: Request):
    request.state.is_public = True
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
            return_url=req.return_url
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
async def create_portal_session_route(req: CreatePortalSessionRequest, response: Response, request: Request):
    request.state.is_public = True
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

@router.post("/sync-subscription/{subscription_id}", response_model=Dict[str, Any], status_code=status.HTTP_200_OK)
async def sync_subscription_route(subscription_id: str, response: Response, request: Request):
    request.state.is_public = True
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
    request.state.is_public = True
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
        
        # Extract request metadata for tracking
        client_ip = request.client.host if request.client else None
        user_agent = request.headers.get("user-agent")
        
        # Track webhook event processing with automatic status updates
        from app.convex_toolkit.api.webhook_events import track_webhook_processing
        
        async def handle_event_wrapper(event_data):
            return await handle_webhook_event(event)
        
        result = await track_webhook_processing(
            event=event,
            handler_func=handle_event_wrapper,
            ip_address=client_ip,
            user_agent=user_agent,
        )
        
        # Log the result of handling the webhook
        if result.get("success"):
            logger.info(f"Successfully processed webhook: {event.get('type')}")
        else:
            logger.warning(f"Webhook processing returned error: {result.get('error', 'Unknown error')}")
        
        return result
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

@router.post("/report-usage", response_model=SubscriptionResponse, status_code=status.HTTP_200_OK)
async def report_usage_route(req: ReportUsageRequest, response: Response, request: Request):
    request.state.is_public = True
    """Report usage for a user's subscription.

    Even if included requests remain, this endpoint logs usage and, if overage exists,
    reports the delta to Stripe metered billing. The service layer determines whether
    an overage delta should be sent to Stripe based on Convex usage and included requests.
    """
    try:
        # If force=true, bypass overage logic and directly send a Stripe meter event
        if getattr(req, "force", False):
            import requests
            import time
            # Resolve Stripe customer id
            sub = await get_subscription_from_db(req.user_id)
            stripe_customer_id = None
            if isinstance(sub, dict):
                stripe_customer_id = sub.get("stripe_customer_id") or sub.get("stripeCustomerId")
            elif isinstance(sub, str):
                stripe_customer_id = sub
            if not stripe_customer_id:
                response.status_code = status.HTTP_400_BAD_REQUEST
                return {"success": False, "error": "No Stripe customer ID for user"}

            event_name = req.meter_name or "api_requests"
            event_timestamp = getattr(req, "timestamp", None) or int(time.time())

            stripe_api_key = os.getenv("STRIPE_API_KEY")
            if not stripe_api_key:
                response.status_code = status.HTTP_500_INTERNAL_SERVER_ERROR
                return {"success": False, "error": "STRIPE_API_KEY not configured"}

            headers = {"Authorization": f"Bearer {stripe_api_key}"}
            data = {
                "event_name": event_name,
                "timestamp": event_timestamp,
                "payload[stripe_customer_id]": stripe_customer_id,
                "payload[value]": req.quantity or 1,
            }
            r = requests.post("https://api.stripe.com/v1/billing/meter_events", headers=headers, data=data)
            try:
                r.raise_for_status()
            except requests.HTTPError as e:
                logger.error(f"Stripe API error (force usage): {e} | {r.status_code} | {r.text}")
                response.status_code = status.HTTP_502_BAD_GATEWAY
                return {"success": False, "error": f"Stripe error: {e}", "stripe_status": r.status_code, "stripe_body": r.text}
            meter_event = r.json()
            return {
                "success": True,
                "message": f"Forced usage event sent to Stripe: {event_name} x{data['payload[value]']}",
                "data": {
                    "usage_record_id": meter_event.get("id"),
                    "quantity": data["payload[value]"],
                    "stripe_customer_id": stripe_customer_id,
                    "meter_name": event_name,
                    "forced": True,
                },
            }

        # Default path: use service which calculates overage delta and conditionally reports
        limiter = await get_user_specific_rate_limiter(req.user_id)
        result = await report_usage(
            user_id=req.user_id,
            quantity=req.quantity or 1,
            meter_name=req.meter_name or "api_requests",
            timestamp=getattr(req, "timestamp", None),
            rate_limiter=limiter,
            route=str(request.url.path),
        )

        return {
            "success": True,
            "message": result.get("message", "Usage reported"),
            "data": result,
        }
    except HTTPException as e:
        response.status_code = e.status_code
        return {"success": False, "error": e.detail}
    except Exception as e:
        logger.error(f"Unexpected error reporting usage: {str(e)}")
        response.status_code = status.HTTP_500_INTERNAL_SERVER_ERROR
        return {"success": False, "error": "Internal server error"}

@router.post("/free-tier", response_model=SubscriptionResponse, status_code=status.HTTP_201_CREATED)
async def create_free_tier_subscription_route(req: CreateCustomerRequest, response: Response, request: Request):
    request.state.is_public = True
    """Create a free tier subscription for a user
    
    This endpoint creates a Stripe customer and subscription for the free tier plan.
    The subscription will have $0 billing but will still create the necessary Stripe infrastructure.
    """
    try:
        # Create or get customer
        customer = await create_customer(req.user_id, req.email, req.name)
        
        # Create a free tier subscription using Stripe's API
        import stripe
        stripe.api_key = os.getenv("STRIPE_API_KEY")
        
        if not stripe.api_key:
            raise HTTPException(status_code=500, detail="Stripe API key not configured")
        
        # Get the free tier price ID from config
        from app.subscription.utility.price_config import get_price_info
        try:
            free_plan_info = get_price_info("free", "monthly")
            price_id = free_plan_info.get("flat_price_id")
        except ValueError:
            # If free plan not found in config, create a $0 price
            price_id = None
        
        if not price_id:
            # Create a $0 price for the free tier
            try:
                price = stripe.Price.create(
                    unit_amount=0,
                    currency='usd',
                    recurring={'interval': 'month'},
                    product=os.getenv("STRIPE_FREE_TIER_PRODUCT_ID", "prod_SuXmmezMW8Wb86"),
                    metadata={'plan_type': 'free', 'included_requests': '50'}
                )
                price_id = price.id
            except Exception as e:
                logger.error(f"Failed to create free tier price: {str(e)}")
                raise HTTPException(status_code=500, detail="Failed to create free tier pricing")
        
        # Create the subscription
        subscription = stripe.Subscription.create(
            customer=customer["customer_id"],
            items=[{'price': price_id}],
            metadata={
                'user_id': req.user_id,
                'plan_type': 'free',
                'included_requests': '50'
            },
            payment_behavior='default_incomplete',
            payment_settings={'save_default_payment_method': 'on_subscription'},
            expand=['latest_invoice.payment_intent'],
        )
        
        # Save subscription data to Convex (same as other plans)
        try:
            logger.info(f"About to import save_subscription_to_db function")
            from app.convex_toolkit.api.stripe_convex import save_subscription_to_db
            logger.info(f"Successfully imported save_subscription_to_db function")
            
            # Debug logging to see what we're passing
            logger.info(f"Debug: subscription object keys: {list(subscription.keys()) if hasattr(subscription, 'keys') else 'No keys method'}")
            logger.info(f"Debug: subscription type: {type(subscription)}")
            
            # Get period fields from subscription items (they're nested there)
            current_period_start = None
            current_period_end = None
            
            if hasattr(subscription, 'items') and callable(subscription.items):
                # items is a method, call it to get the data
                items_data = subscription.items()
                if items_data and hasattr(items_data, 'data') and len(items_data.data) > 0:
                    # Get the first subscription item
                    first_item = items_data.data[0]
                    current_period_start = getattr(first_item, 'current_period_start', None)
                    current_period_end = getattr(first_item, 'current_period_end', None)
                    logger.info(f"Debug: Found period fields in subscription item: start={current_period_start}, end={current_period_end}")
                else:
                    logger.warning("No subscription items data found")
            else:
                logger.warning("No subscription items method found")
            
            # Fallback: use created timestamp as period start if we still don't have it
            if not current_period_start:
                current_period_start = getattr(subscription, 'created', None)
                logger.info(f"Debug: Using fallback created timestamp: {current_period_start}")
            
            # Fallback: calculate period end (30 days from start) if we still don't have it
            if not current_period_end and current_period_start:
                current_period_end = current_period_start + (30 * 24 * 60 * 60)  # 30 days in seconds
                logger.info(f"Debug: Calculated fallback period end: {current_period_end}")
            
            # Safely access other Stripe subscription fields
            subscription_status = getattr(subscription, 'status', None)
            cancel_at_period_end = getattr(subscription, 'cancel_at_period_end', False)
            
            logger.info(f"Debug: current_period_start = {current_period_start}")
            logger.info(f"Debug: current_period_end = {current_period_end}")
            logger.info(f"Debug: status = {subscription_status}")
            logger.info(f"Debug: cancel_at_period_end = {cancel_at_period_end}")
            
            # Validate required fields
            if not current_period_start or not current_period_end:
                logger.error(f"Missing required period fields: start={current_period_start}, end={current_period_end}")
                raise ValueError("Stripe subscription missing required period fields")
            
            logger.info(f"About to call save_subscription_to_db with user_id={req.user_id}")
            # Save subscription data to Convex database
            result = await save_subscription_to_db(
                user_id=req.user_id,
                stripe_subscription_id=subscription.id,
                stripe_customer_id=customer["customer_id"],
                status=subscription_status,
                current_period_start=current_period_start,
                current_period_end=current_period_end,
                cancel_at_period_end=cancel_at_period_end,
                plan_id="monthly_free",  # Use normalized format
                interval="month",
                price_id=price_id,
                included_requests=50,
                used_requests=0,
                subscription_item_id=None
            )
            logger.info(f"save_subscription_to_db returned: {result}")
            
            if result.get("success"):
                logger.info(f"Subscription data saved to Convex for user {req.user_id}")
            else:
                logger.warning(f"Failed to save subscription data to Convex: {result.get('error')}")
                
        except Exception as e:
            logger.error(f"Error saving subscription data to Convex: {str(e)}")
            logger.error(f"Exception type: {type(e).__name__}")
            import traceback
            logger.error(f"Full traceback: {traceback.format_exc()}")
            
            # Check if it's a user not found error
            if "User not found in database" in str(e):
                logger.error(f"User {req.user_id} not found in Convex. This usually means the user record hasn't been synced yet.")
                # Don't fail the entire request, but log the issue
                # The subscription was created in Stripe, so the user can still access the app
                # The subscription data will be synced when the user record appears in Convex
            else:
                logger.error(f"Unexpected error saving subscription data to Convex")
            
            # Don't fail the entire request if Convex update fails
        
        # Subscription is already active by default, no need to modify status
        logger.info(f"Free tier subscription created for user {req.user_id}: {subscription.id}")
        
        return {
            "success": True,
            "message": "Free tier subscription created successfully",
            "data": {
                "customer_id": customer["customer_id"],
                "subscription_id": subscription.id,
                "plan_type": "free",
                "included_requests": 50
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
        logger.error(f"Unexpected error creating free tier subscription: {str(e)}")
        response.status_code = status.HTTP_500_INTERNAL_SERVER_ERROR
        return {
            "success": False,
            "error": "Internal server error"
        }