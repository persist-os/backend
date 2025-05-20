from fastapi import APIRouter, HTTPException, Request, Depends
from app.models.subscription import (
    CreateCustomerRequest, CreatePlanRequest, CreateSubscriptionRequest,
    CancelSubscriptionRequest, UpdatePaymentMethodRequest, UpdateQuantityRequest
)
from app.utility.stripe_client import (
    create_customer, create_plan, create_subscription, cancel_subscription,
    update_payment_method, update_quantity, get_subscription_status
)

router = APIRouter(prefix="/subscription", tags=["Subscription"])

@router.post("/customer")
async def create_customer_route(req: CreateCustomerRequest):
    return await create_customer(req)

@router.post("/plan")
async def create_plan_route(req: CreatePlanRequest):
    return await create_plan(req)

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
    return await update_quantity(req)

@router.get("/status/{user_id}")
async def get_status_route(user_id: str):
    return await get_subscription_status(user_id)

@router.post("/webhook")
async def stripe_webhook_route(request: Request):
    # Will parse and handle Stripe webhook events
    ...