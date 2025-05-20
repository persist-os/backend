from pydantic import BaseModel, EmailStr
from typing import List, Optional, Dict, Any
from datetime import datetime

class CreateCustomerRequest(BaseModel):
    user_id: str
    email: EmailStr

class SubscriptionRequest(BaseModel):
    user_id: str
    payment_method_id: str
    plan_id: str  # "basic" or "premium"

class CancelSubscriptionRequest(BaseModel):
    user_id: str

class UpdatePaymentMethodRequest(BaseModel):
    user_id: str
    payment_method_id: str

class SubscriptionStatus(BaseModel):
    user_id: str
    status: str  # "active", "canceled", "past_due", etc.
    plan_type: str  # "free", "basic", "premium" 
    current_period_end: Optional[datetime] = None
    cancel_at_period_end: bool = False
    quotas: Dict[str, Dict[str, Any]]  # Quotas for different endpoints