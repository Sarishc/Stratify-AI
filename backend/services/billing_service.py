import os
import stripe
from typing import Dict, Any, Optional
from sqlalchemy.orm import Session
from services.db import SessionLocal
from utils.logger import get_logger

logger = get_logger(__name__)

# Initialize Stripe
stripe.api_key = os.getenv("STRIPE_SECRET_KEY")

class BillingService:
    def __init__(self):
        self.stripe = stripe
    
    async def create_customer(self, email: str, name: str, user_id: int) -> stripe.Customer:
        """Create a Stripe customer"""
        try:
            customer = self.stripe.Customer.create(
                email=email,
                name=name,
                metadata={"user_id": str(user_id)}
            )
            
            logger.info(f"Stripe customer created: {customer.id} for user {user_id}")
            return customer
            
        except Exception as e:
            logger.error(f"Failed to create Stripe customer: {e}")
            raise e
    
    async def create_subscription(self, user_id: int, plan_id: str, customer_id: str) -> stripe.Subscription:
        """Create a subscription for a user"""
        try:
            # Get pricing for the plan
            price_id = self._get_price_id_for_plan(plan_id)
            
            subscription = self.stripe.Subscription.create(
                customer=customer_id,
                items=[{"price": price_id}],
                payment_behavior="default_incomplete",
                payment_settings={"save_default_payment_method": "on_subscription"},
                expand=["latest_invoice.payment_intent"]
            )
            
            logger.info(f"Subscription created: {subscription.id} for user {user_id}")
            return subscription
            
        except Exception as e:
            logger.error(f"Failed to create subscription: {e}")
            raise e
    
    async def get_available_plans(self) -> list[Dict[str, Any]]:
        """Get available billing plans"""
        try:
            # Define plans (in production, these would come from Stripe)
            plans = [
                {
                    "id": "starter",
                    "name": "Starter",
                    "price": 99,
                    "currency": "usd",
                    "interval": "month",
                    "features": [
                        "1,000 documents/month",
                        "Basic AI extraction",
                        "Email support",
                        "Standard templates"
                    ]
                },
                {
                    "id": "professional",
                    "name": "Professional", 
                    "price": 299,
                    "currency": "usd",
                    "interval": "month",
                    "features": [
                        "10,000 documents/month",
                        "Advanced AI extraction",
                        "Priority support",
                        "Custom templates",
                        "API access"
                    ]
                },
                {
                    "id": "enterprise",
                    "name": "Enterprise",
                    "price": 999,
                    "currency": "usd", 
                    "interval": "month",
                    "features": [
                        "Unlimited documents",
                        "Premium AI models",
                        "24/7 dedicated support",
                        "Custom integrations",
                        "SLA guarantees"
                    ]
                }
            ]
            
            return plans
            
        except Exception as e:
            logger.error(f"Failed to get billing plans: {e}")
            return []
    
    async def get_user_subscription(self, user_id: int) -> Optional[stripe.Subscription]:
        """Get user's current subscription"""
        try:
            db = SessionLocal()
            
            # In production, you'd store the customer_id in the user record
            # For now, we'll search by metadata
            customers = self.stripe.Customer.list(limit=100)
            
            for customer in customers:
                if customer.metadata.get("user_id") == str(user_id):
                    subscriptions = self.stripe.Subscription.list(
                        customer=customer.id,
                        status="active"
                    )
                    if subscriptions.data:
                        return subscriptions.data[0]
            
            return None
            
        except Exception as e:
            logger.error(f"Failed to get user subscription: {e}")
            return None
        finally:
            db.close()
    
    async def cancel_subscription(self, user_id: int) -> str:
        """Cancel user's subscription"""
        try:
            subscription = await self.get_user_subscription(user_id)
            
            if not subscription:
                raise Exception("No active subscription found")
            
            cancelled_subscription = self.stripe.Subscription.modify(
                subscription.id,
                cancel_at_period_end=True
            )
            
            logger.info(f"Subscription {subscription.id} cancelled for user {user_id}")
            return cancelled_subscription.current_period_end
            
        except Exception as e:
            logger.error(f"Failed to cancel subscription: {e}")
            raise e
    
    async def handle_webhook_event(self, event: stripe.Event):
        """Handle Stripe webhook events"""
        try:
            event_type = event["type"]
            
            if event_type == "customer.subscription.created":
                await self._handle_subscription_created(event)
            elif event_type == "customer.subscription.updated":
                await self._handle_subscription_updated(event)
            elif event_type == "customer.subscription.deleted":
                await self._handle_subscription_deleted(event)
            elif event_type == "invoice.payment_succeeded":
                await self._handle_payment_succeeded(event)
            elif event_type == "invoice.payment_failed":
                await self._handle_payment_failed(event)
            else:
                logger.info(f"Unhandled webhook event: {event_type}")
                
        except Exception as e:
            logger.error(f"Webhook event handling failed: {e}")
            raise e
    
    async def _handle_subscription_created(self, event: stripe.Event):
        """Handle subscription created event"""
        subscription = event["data"]["object"]
        user_id = subscription["metadata"].get("user_id")
        
        logger.info(f"Subscription created for user {user_id}: {subscription['id']}")
    
    async def _handle_subscription_updated(self, event: stripe.Event):
        """Handle subscription updated event"""
        subscription = event["data"]["object"]
        user_id = subscription["metadata"].get("user_id")
        
        logger.info(f"Subscription updated for user {user_id}: {subscription['id']}")
    
    async def _handle_subscription_deleted(self, event: stripe.Event):
        """Handle subscription deleted event"""
        subscription = event["data"]["object"]
        user_id = subscription["metadata"].get("user_id")
        
        logger.info(f"Subscription deleted for user {user_id}: {subscription['id']}")
    
    async def _handle_payment_succeeded(self, event: stripe.Event):
        """Handle successful payment event"""
        invoice = event["data"]["object"]
        customer_id = invoice["customer"]
        
        logger.info(f"Payment succeeded for customer {customer_id}")
    
    async def _handle_payment_failed(self, event: stripe.Event):
        """Handle failed payment event"""
        invoice = event["data"]["object"]
        customer_id = invoice["customer"]
        
        logger.error(f"Payment failed for customer {customer_id}")
    
    def _get_price_id_for_plan(self, plan_id: str) -> str:
        """Get Stripe price ID for a plan"""
        # In production, these would be actual Stripe price IDs
        price_mapping = {
            "starter": "price_starter_monthly",
            "professional": "price_professional_monthly", 
            "enterprise": "price_enterprise_monthly"
        }
        
        return price_mapping.get(plan_id, "price_starter_monthly")