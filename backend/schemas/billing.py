from pydantic import BaseModel
from typing import Optional, Dict, Any
from datetime import datetime

class SubscriptionCreate(BaseModel):
    user_id: int
    plan_id: str
    stripe_customer_id: Optional[str] = None

class BillingWebhook(BaseModel):
    id: str
    type: str
    data: Dict[str, Any]
    created: int

class StripeEvent(BaseModel):
    id: str
    object: str
    type: str
    data: Dict[str, Any]
    created: int
    livemode: bool
    pending_webhooks: int
    request: Optional[Dict[str, Any]] = None

class CustomerResponse(BaseModel):
    id: str
    email: str
    name: Optional[str] = None
    created: int
    subscription: Optional[Dict[str, Any]] = None

class SubscriptionResponse(BaseModel):
    id: str
    customer_id: str
    status: str
    current_period_start: int
    current_period_end: int
    plan: Dict[str, Any]
    created: int