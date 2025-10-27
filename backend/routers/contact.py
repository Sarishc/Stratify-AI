from fastapi import APIRouter, HTTPException, Depends, BackgroundTasks
from sqlalchemy.orm import Session
from datetime import datetime

from services.db import get_db
from services.email_service import EmailService
from schemas.contact import ContactCreate, ContactResponse
from utils.logger import get_logger

router = APIRouter()
logger = get_logger(__name__)
email_service = EmailService()

@router.post("/contact", response_model=dict)
async def contact_us(
    contact_data: ContactCreate,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db)
):
    """
    Handle contact form submissions and demo requests
    """
    try:
        # Save contact to database
        from models.contact import Contact
        contact = Contact(**contact_data.dict())
        db.add(contact)
        db.commit()
        db.refresh(contact)
        
        # Send email notification in background
        background_tasks.add_task(
            send_contact_notification,
            contact_data,
            contact.id
        )
        
        # Send confirmation email to user
        background_tasks.add_task(
            send_confirmation_email,
            contact_data
        )
        
        logger.info(f"Contact form submitted: {contact.id} - {contact_data.email}")
        
        return {
            "message": "Thank you! Our team will reach out shortly.",
            "contact_id": contact.id,
            "status": "received"
        }
        
    except Exception as e:
        logger.error(f"Contact form submission failed: {e}")
        raise HTTPException(status_code=500, detail="Failed to process contact form")

async def send_contact_notification(contact_data: ContactCreate, contact_id: int):
    """Send notification email to sales team"""
    try:
        subject = f"New Demo Request from {contact_data.name}"
        body = f"""
        New contact form submission:
        
        Name: {contact_data.name}
        Email: {contact_data.email}
        Company: {contact_data.company or 'Not provided'}
        Phone: {contact_data.phone or 'Not provided'}
        Source: {contact_data.source}
        
        Message:
        {contact_data.message or 'No message provided'}
        
        Contact ID: {contact_id}
        Timestamp: {datetime.now()}
        """
        
        await email_service.send_email(
            to="sales@stratify.ai",
            subject=subject,
            body=body
        )
        
        logger.info(f"Contact notification sent for contact {contact_id}")
        
    except Exception as e:
        logger.error(f"Failed to send contact notification: {e}")

async def send_confirmation_email(contact_data: ContactCreate):
    """Send confirmation email to user"""
    try:
        subject = "Thank you for your interest in Stratify AI"
        body = f"""
        Hi {contact_data.name},
        
        Thank you for reaching out to Stratify AI! We've received your demo request and our team will contact you within 24 hours.
        
        In the meantime, you can:
        - Explore our features at https://stratify.ai/features
        - Read our documentation at https://docs.stratify.ai
        - Follow us on social media for updates
        
        Best regards,
        The Stratify AI Team
        """
        
        await email_service.send_email(
            to=contact_data.email,
            subject=subject,
            body=body
        )
        
        logger.info(f"Confirmation email sent to {contact_data.email}")
        
    except Exception as e:
        logger.error(f"Failed to send confirmation email: {e}")

@router.get("/contacts", response_model=list[ContactResponse])
async def get_contacts(
    db: Session = Depends(get_db),
    skip: int = 0,
    limit: int = 100,
    status: str = None
):
    """
    Get all contacts (admin endpoint)
    """
    from models.contact import Contact
    
    query = db.query(Contact)
    
    if status:
        query = query.filter(Contact.status == status)
    
    contacts = query.order_by(Contact.created_at.desc()).offset(skip).limit(limit).all()
    
    return contacts

@router.put("/contacts/{contact_id}", response_model=ContactResponse)
async def update_contact(
    contact_id: int,
    contact_update: dict,
    db: Session = Depends(get_db)
):
    """
    Update contact status or notes (admin endpoint)
    """
    from models.contact import Contact
    
    contact = db.query(Contact).filter(Contact.id == contact_id).first()
    
    if not contact:
        raise HTTPException(status_code=404, detail="Contact not found")
    
    for field, value in contact_update.items():
        if hasattr(contact, field):
            setattr(contact, field, value)
    
    contact.updated_at = datetime.now()
    db.commit()
    db.refresh(contact)
    
    logger.info(f"Contact {contact_id} updated")
    
    return contact
