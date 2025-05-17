from pydantic import BaseModel, Field
from typing import Optional, List, Union, Literal, Dict, Any
from datetime import datetime


class CreateCustomerRequest(BaseModel):
    """Request model for creating a Stripe customer"""
    user_id: str = Field(..., description="User ID in the system")
    email: str = Field(..., description="User email for Stripe customer")


class CreatePlanRequest(BaseModel):
    """Request model for creating a subscription plan"""
    name: str = Field(..., description="Name of the plan")
    price: float = Field(..., description="Price of the plan")
    interval: Literal["month", "year"] = Field(..., description="Billing interval")
    features: List[str] = Field(default=[], description="List of features included in the plan")
    stripe_price_id: Optional[str] = Field(None, description="Stripe price ID if already created")
    stripe_product_id: Optional[str] = Field(None, description="Stripe product ID if already created")
    is_active: bool = Field(True, description="Whether the plan is active")
    is_per_seat: bool = Field(False, description="Whether the plan is priced per seat")


class CreateSubscriptionRequest(BaseModel):
    """Request model for creating a subscription"""
    user_id: str = Field(..., description="User ID in the system")
    plan_id: str = Field(..., description="Plan ID to subscribe to")
    payment_method_id: str = Field(..., description="Stripe payment method ID")


class CancelSubscriptionRequest(BaseModel):
    """Request model for canceling a subscription"""
    user_id: str = Field(..., description="User ID in the system")


class UpdatePaymentMethodRequest(BaseModel):
    """Request model for updating a payment method"""
    user_id: str = Field(..., description="User ID in the system")
    payment_method_id: str = Field(..., description="New Stripe payment method ID")


class UpdateQuantityRequest(BaseModel):
    """Request model for updating subscription quantity"""
    user_id: str = Field(..., description="User ID in the system")
    quantity: int = Field(..., description="New quantity for the subscription")


class SubscriptionResponse(BaseModel):
    """Response model for subscription operations"""
    success: bool = Field(..., description="Whether the operation was successful")
    message: str = Field(..., description="Message describing the result")
    data: Optional[dict] = Field(None, description="Additional data related to the operation")


class SubscriptionStatus(BaseModel):
    """Response model for subscription status"""
    user_id: str = Field(..., description="User ID in the system")
    status: str = Field(..., description="Subscription status")
    plan_type: str = Field(..., description="Plan type (free, basic, premium, etc.)")
    current_period_end: Optional[datetime] = Field(None, description="End of current billing period (timestamp)")
    cancel_at_period_end: bool = Field(False, description="Whether subscription will cancel at period end")
    quotas: Dict[str, Dict[str, Any]] = Field(..., description="Usage quotas for the subscription")
