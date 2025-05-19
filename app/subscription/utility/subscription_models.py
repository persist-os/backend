from pydantic import BaseModel, Field, EmailStr, validator, root_validator
from typing import Optional, List, Union, Literal, Dict, Any
from datetime import datetime
from enum import Enum
import re


class SubscriptionInterval(str, Enum):
    """Subscription billing intervals"""
    MONTHLY = "monthly"
    YEARLY = "yearly"


class SubscriptionPlanType(str, Enum):
    """Subscription plan types"""
    BASIC_MONTHLY = "basic_monthly"
    PRO_MONTHLY = "pro_monthly"
    BASIC_YEARLY = "basic_yearly"
    PRO_YEARLY = "pro_yearly"


class SubscriptionStatusType(str, Enum):
    """Subscription status types"""
    ACTIVE = "active"
    CANCELED = "canceled"
    PAST_DUE = "past_due"
    UNPAID = "unpaid"
    TRIALING = "trialing"
    INCOMPLETE = "incomplete"
    INCOMPLETE_EXPIRED = "incomplete_expired"
    


class CreateCustomerRequest(BaseModel):
    """Request model for creating a Stripe customer"""
    user_id: str = Field(..., description="User ID in the system")
    email: EmailStr = Field(..., description="User email for Stripe customer")
    name: Optional[str] = Field(None, description="Customer name")
    metadata: Optional[Dict[str, str]] = Field(None, description="Additional metadata for the customer")
    
    @validator('user_id')
    def validate_user_id(cls, v):
        if not v or not isinstance(v, str) or len(v) < 3:
            raise ValueError("user_id must be a valid string with at least 3 characters")
        return v


class CreatePlanRequest(BaseModel):
    """Request model for creating a subscription plan"""
    name: str = Field(..., description="Name of the plan")
    price: float = Field(..., description="Price of the plan in dollars")
    interval: SubscriptionInterval = Field(..., description="Billing interval (monthly or yearly)")
    features: List[str] = Field(default=[], description="List of features included in the plan")
    stripe_price_id: Optional[str] = Field(None, description="Stripe price ID if already created")
    stripe_product_id: Optional[str] = Field(None, description="Stripe product ID if already created")
    is_active: bool = Field(True, description="Whether the plan is active")
    is_metered: bool = Field(False, description="Whether the plan has usage-based billing")
    meter_name: Optional[str] = Field(None, description="Name of the meter for usage-based billing")
    usage_type: Optional[Literal["licensed", "metered"]] = Field(None, description="Type of usage pricing")
    usage_aggregation: Optional[Literal["sum", "max", "last_during_period", "last_ever"]] = Field(
        None, description="How usage is aggregated"
    )
    
    @validator('price')
    def validate_price(cls, v):
        if v < 0:
            raise ValueError("Price must be a positive number")
        return v
        
    @root_validator(skip_on_failure=True)
    def validate_metered_fields(cls, values):
        is_metered = values.get('is_metered')
        meter_name = values.get('meter_name')
        usage_type = values.get('usage_type')
        
        if is_metered and not meter_name:
            raise ValueError("meter_name is required for metered plans")
            
        if is_metered and not usage_type:
            values['usage_type'] = "metered"  # Default to metered if not specified
            
        return values


class CreateSubscriptionRequest(BaseModel):
    """Request model for creating a subscription"""
    user_id: str = Field(..., description="User ID in the system")
    plan_id: str = Field(..., description="Plan ID to subscribe to")
    payment_method_id: str = Field(..., description="Stripe payment method ID")
    interval: Optional[SubscriptionInterval] = Field(SubscriptionInterval.MONTHLY, description="Billing interval")
    trial_days: Optional[int] = Field(None, description="Number of trial days")
    coupon: Optional[str] = Field(None, description="Coupon code to apply")
    metadata: Optional[Dict[str, str]] = Field(None, description="Additional metadata for the subscription")
    
    @validator('trial_days')
    def validate_trial_days(cls, v):
        if v is not None and v < 0:
            raise ValueError("Trial days must be a positive number")
        return v


class CancelSubscriptionRequest(BaseModel):
    """Request model for canceling a subscription"""
    user_id: str = Field(..., description="User ID in the system")
    cancel_at_period_end: bool = Field(True, description="Whether to cancel at the end of the current period")
    proration_behavior: Optional[Literal["create_prorations", "none"]] = Field(
        "none", description="How to handle prorations when canceling"
    )
    cancellation_reason: Optional[str] = Field(None, description="Reason for cancellation")


class UpdatePaymentMethodRequest(BaseModel):
    """Request model for updating a payment method"""
    user_id: str = Field(..., description="User ID in the system")
    payment_method_id: str = Field(..., description="New Stripe payment method ID")


class UpdateQuantityRequest(BaseModel):
    """Request model for updating subscription quantity"""
    user_id: str = Field(..., description="User ID in the system")
    quantity: int = Field(..., description="New quantity for the subscription")
    
    @validator('quantity')
    def validate_quantity(cls, v):
        if v < 1:
            raise ValueError("Quantity must be at least 1")
        return v


class CreatePaymentLinkRequest(BaseModel):
    """Request model for creating a payment link"""
    user_id: str = Field(..., description="User ID in the system")
    price_id: str = Field(..., description="Stripe price ID")
    success_url: str = Field(..., description="URL to redirect on successful payment")
    cancel_url: str = Field(..., description="URL to redirect on canceled payment")
    
    @validator('price_id')
    def validate_price_id(cls, v):
        # Validate against known price IDs
        valid_price_ids = [
            # Current active price IDs
            "price_1RQBV6HUK9gLy34mb2C8iEEo",  # Basic Monthly
            "price_1RQBUHHUK9gLy34mIA9wgROw",  # Pro Monthly
            "price_1RQC9DHUK9gLy34mhxT9KX5v",  # Basic Yearly
            "price_1RQC8dHUK9gLy34meYG89caI",  # Pro Yearly
            # Legacy price IDs (kept for backward compatibility)
            "price_1RPSD8HUK9gLy34mXfLOgdgB",  # Basic plan (inactive)
            "price_1RPSDCHUK9gLy34mNjjBT53L"   # Pro plan (inactive)
        ]
        if v not in valid_price_ids:
            raise ValueError(f"Invalid price ID. Must be one of: {', '.join(valid_price_ids)}")
        return v


class ReportUsageRequest(BaseModel):
    """Request model for reporting usage"""
    user_id: str = Field(..., description="User ID in the system")
    quantity: int = Field(1, description="Quantity to report")
    timestamp: Optional[int] = Field(None, description="Timestamp for the usage event")
    meter_name: str = Field("api_requests", description="Name of the meter to report usage for")
    
    @validator('quantity')
    def validate_quantity(cls, v):
        if v < 1:
            raise ValueError("Quantity must be at least 1")
        return v


class UsageRecord(BaseModel):
    """Model for usage record data"""
    id: str = Field(..., description="Usage record ID")
    quantity: int = Field(..., description="Quantity used")
    timestamp: int = Field(..., description="Timestamp of the usage record")
    period_start: int = Field(..., description="Start of the period")
    period_end: int = Field(..., description="End of the period")


class UsageSummaryResponse(BaseModel):
    """Response model for usage summary"""
    success: bool = Field(..., description="Whether the operation was successful")
    subscription_id: Optional[str] = Field(None, description="Stripe subscription ID")
    subscription_item_id: Optional[str] = Field(None, description="Stripe subscription item ID")
    current_period_start: Optional[int] = Field(None, description="Start of current billing period")
    current_period_end: Optional[int] = Field(None, description="End of current billing period")
    total_usage: int = Field(0, description="Total usage in current period")
    plan_id: Optional[str] = Field(None, description="Plan ID")
    status: Optional[str] = Field(None, description="Subscription status")
    usage_records: List[UsageRecord] = Field([], description="List of usage records")
    error: Optional[str] = Field(None, description="Error message if any")


class RateLimitResponse(BaseModel):
    """Response model for rate limit information"""
    success: bool = Field(..., description="Whether the operation was successful")
    user_id: str = Field(..., description="User ID in the system")
    plan: str = Field(..., description="Plan type")
    rate_limit: Dict[str, Any] = Field(..., description="Rate limit information")


class SubscriptionResponse(BaseModel):
    """Response model for subscription operations"""
    success: bool = Field(..., description="Whether the operation was successful")
    message: Optional[str] = Field(None, description="Message describing the result")
    data: Optional[Dict[str, Any]] = Field(None, description="Additional data related to the operation")
    error: Optional[str] = Field(None, description="Error message if any")


class SubscriptionStatus(BaseModel):
    """Response model for subscription status"""
    user_id: str = Field(..., description="User ID in the system")
    status: SubscriptionStatusType = Field(..., description="Subscription status")
    plan_type: SubscriptionPlanType = Field(SubscriptionPlanType.BASIC_MONTHLY, description="Plan type (basic_monthly, pro_monthly, basic_yearly, pro_yearly)")
    current_period_end: Optional[datetime] = Field(None, description="End of current billing period")
    cancel_at_period_end: bool = Field(False, description="Whether subscription will cancel at period end")
    quotas: Dict[str, Dict[str, Any]] = Field(..., description="Usage quotas for the subscription")
    stripe_customer_id: Optional[str] = Field(None, description="Stripe customer ID")
    stripe_subscription_id: Optional[str] = Field(None, description="Stripe subscription ID")
