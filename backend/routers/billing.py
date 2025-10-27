from fastapi import APIRouter, HTTPException, Depends, Request
from sqlalchemy.orm import Session
import stripe
import os
from typing import Dict, Any

from services.db import get_db
from services.billing_service import BillingService
from schemas.billing import SubscriptionCreate, CustomerResponse, SubscriptionResponse
from utils.logger import get_logger
from utils.security import get_current_user

router = APIRouter()
logger = get_logger(__name__)
billing_service = BillingService()

# Initialize Stripe
stripe.api_key = os.getenv("STRIPE_SECRET_KEY")

@router.post("/billing/create-customer", response_model=CustomerResponse)
async def create_customer(
    email: str,
    name: str,
    user_id: int = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Create a Stripe customer for billing
    """
    try:
        customer = await billing_service.create_customer(
            email=email,
            name=name,
            user_id=user_id
        )
        
        logger.info(f"Stripe customer created for user {user_id}")
        
        return CustomerResponse(
            id=customer.id,
            email=customer.email,
            name=customer.name,
            created=customer.created
        )
        
    except Exception as e:
        logger.error(f"Failed to create customer: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to create customer: {str(e)}")

@router.post("/billing/create-subscription", response_model=SubscriptionResponse)
async def create_subscription(
    subscription_data: SubscriptionCreate,
    user_id: int = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Create a subscription for a user
    """
    try:
        subscription = await billing_service.create_subscription(
            user_id=user_id,
            plan_id=subscription_data.plan_id,
            customer_id=subscription_data.stripe_customer_id
        )
        
        logger.info(f"Subscription created for user {user_id}: {subscription.id}")
        
        return SubscriptionResponse(
            id=subscription.id,
            customer_id=subscription.customer,
            status=subscription.status,
            current_period_start=subscription.current_period_start,
            current_period_end=subscription.current_period_end,
            plan=subscription.plan,
            created=subscription.created
        )
        
    except Exception as e:
        logger.error(f"Failed to create subscription: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to create subscription: {str(e)}")

@router.post("/billing/webhook")
async def stripe_webhook(request: Request):
    """
    Handle Stripe webhook events
    """
    try:
        payload = await request.body()
        sig_header = request.headers.get('stripe-signature')
        webhook_secret = os.getenv("STRIPE_WEBHOOK_SECRET")
        
        # Verify webhook signature
        event = stripe.Webhook.construct_event(
            payload, sig_header, webhook_secret
        )
        
        # Handle the event
        await billing_service.handle_webhook_event(event)
        
        logger.info(f"Stripe webhook processed: {event['type']}")
        
        return {"status": "success"}
        
    except stripe.error.SignatureVerificationError:
        logger.error("Invalid Stripe webhook signature")
        raise HTTPException(status_code=400, detail="Invalid signature")
    except Exception as e:
        logger.error(f"Webhook processing failed: {e}")
        raise HTTPException(status_code=500, detail="Webhook processing failed")

@router.get("/billing/plans")
async def get_billing_plans():
    """
    Get available billing plans
    """
    try:
        plans = await billing_service.get_available_plans()
        return {"plans": plans}
        
    except Exception as e:
        logger.error(f"Failed to get billing plans: {e}")
        raise HTTPException(status_code=500, detail="Failed to get billing plans")

@router.get("/billing/subscription/{user_id}")
async def get_user_subscription(
    user_id: int = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Get user's current subscription
    """
    try:
        subscription = await billing_service.get_user_subscription(user_id)
        
        if not subscription:
            return {"subscription": None}
        
        return {
            "subscription": {
                "id": subscription.id,
                "status": subscription.status,
                "current_period_start": subscription.current_period_start,
                "current_period_end": subscription.current_period_end,
                "plan": subscription.plan
            }
        }
        
    except Exception as e:
        logger.error(f"Failed to get subscription: {e}")
        raise HTTPException(status_code=500, detail="Failed to get subscription")

@router.post("/billing/cancel-subscription")
async def cancel_subscription(
    user_id: int = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Cancel user's subscription
    """
    try:
        result = await billing_service.cancel_subscription(user_id)
        
        logger.info(f"Subscription cancelled for user {user_id}")
        
        return {"message": "Subscription cancelled successfully", "cancelled_at": result}
        
    except Exception as e:
        logger.error(f"Failed to cancel subscription: {e}")
        raise HTTPException(status_code=500, detail="Failed to cancel subscription")