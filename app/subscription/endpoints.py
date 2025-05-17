from fastapi import APIRouter, HTTPException, Request, Depends
import logging
from app.subscription.utility.subscription_models import (
    CreateCustomerRequest, CreateSubscriptionRequest, CreatePlanRequest,
    CancelSubscriptionRequest, UpdatePaymentMethodRequest, UpdateQuantityRequest, SubscriptionStatus
)
from app.subscription.utility.stripe_client import (
    create_customer, create_subscription, cancel_subscription,
    update_payment_method, get_subscription_status, create_payment_link,
    handle_webhook_event, report_usage
)

# Initialize logger
logger = logging.getLogger(__name__)

router = APIRouter(prefix="/subscription", tags=["Subscription"])

@router.post("/customer")
async def create_customer_route(req: CreateCustomerRequest):
    return await create_customer(req)

@router.post("/plan")
async def create_plan_route(req: CreatePlanRequest):
    # TODO: Implement create_plan functionality
    # This endpoint is not fully implemented yet
    raise HTTPException(status_code=501, detail="Plan creation not implemented yet")

@router.post("")
async def create_subscription_route(req: CreateSubscriptionRequest):
    return await create_subscription(req)

@router.post("/cancel")
async def cancel_subscription_route(req: CancelSubscriptionRequest):
    return await cancel_subscription(req)

@router.post("/payment-method")
async def update_payment_method_route(req: UpdatePaymentMethodRequest):
    return await update_payment_method(req)

@router.post("/quantity")
async def update_quantity_route(req: UpdateQuantityRequest):
    try:
        # Call the stripe_client function to update the subscription quantity
        result = await update_quantity(req.user_id, req.quantity)
        return result
    except Exception as e:
        logger.error(f"Failed to update subscription quantity: {str(e)}")
        raise HTTPException(status_code=400, detail=str(e))

@router.get("/status/{user_id}")
async def get_status_route(user_id: str):
    return await get_subscription_status(user_id)

@router.post("/payment-link")
async def create_payment_link_route(request: Request):
    data = await request.json()
    user_id = data.get("user_id")
    price_id = data.get("price_id")
    success_url = data.get("success_url")
    cancel_url = data.get("cancel_url")
    
    if not all([user_id, price_id, success_url, cancel_url]):
        raise HTTPException(status_code=400, detail="Missing required parameters")
    
    logger.info(f"Creating payment link for user {user_id} with price {price_id}")
    
    # Use the stripe_client function to create a payment link
    result = await create_payment_link(user_id, price_id, success_url, cancel_url)
    return result

@router.post("/webhook")
async def stripe_webhook_route(request: Request):
    # Get the webhook payload and signature header
    payload = await request.body()
    sig_header = request.headers.get("stripe-signature")
    
    if not sig_header:
        raise HTTPException(status_code=400, detail="Missing Stripe signature header")
    
    logger.info("Received Stripe webhook event")
    
    # Use the stripe_client function to handle the webhook event
    result = await handle_webhook_event(payload, sig_header)
    return result