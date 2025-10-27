import os
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from typing import Optional
from utils.logger import get_logger

logger = get_logger(__name__)

class EmailService:
    def __init__(self):
        self.smtp_server = os.getenv("SMTP_SERVER", "smtp.gmail.com")
        self.smtp_port = int(os.getenv("SMTP_PORT", "587"))
        self.smtp_user = os.getenv("SMTP_USER")
        self.smtp_pass = os.getenv("SMTP_PASS")
        self.email_from = os.getenv("EMAIL_FROM", "hello@stratify.ai")
    
    async def send_email(
        self, 
        to: str, 
        subject: str, 
        body: str, 
        is_html: bool = False
    ) -> bool:
        """Send an email"""
        try:
            if not self.smtp_user or not self.smtp_pass:
                logger.warning("SMTP credentials not configured, skipping email send")
                return False
            
            # Create message
            msg = MIMEMultipart()
            msg["From"] = self.email_from
            msg["To"] = to
            msg["Subject"] = subject
            
            # Add body
            if is_html:
                msg.attach(MIMEText(body, "html"))
            else:
                msg.attach(MIMEText(body, "plain"))
            
            # Send email
            with smtplib.SMTP(self.smtp_server, self.smtp_port) as server:
                server.starttls()
                server.login(self.smtp_user, self.smtp_pass)
                server.send_message(msg)
            
            logger.info(f"Email sent successfully to {to}")
            return True
            
        except Exception as e:
            logger.error(f"Failed to send email to {to}: {e}")
            return False
    
    async def send_welcome_email(self, user_email: str, user_name: str) -> bool:
        """Send welcome email to new user"""
        subject = "Welcome to Stratify AI!"
        body = f"""
        Hi {user_name},
        
        Welcome to Stratify AI! We're excited to help you transform your financial documents into structured, queryable insights.
        
        Here's what you can do next:
        1. Upload your first document
        2. Explore our AI-powered query features
        3. Set up integrations with your existing tools
        
        If you have any questions, don't hesitate to reach out to our support team.
        
        Best regards,
        The Stratify AI Team
        """
        
        return await self.send_email(user_email, subject, body)
    
    async def send_processing_complete_email(
        self, 
        user_email: str, 
        document_name: str, 
        document_id: int
    ) -> bool:
        """Send email when document processing is complete"""
        subject = f"Document Processing Complete: {document_name}"
        body = f"""
        Hi there,
        
        Your document "{document_name}" has been successfully processed and is ready for querying!
        
        You can now:
        - Ask questions about the document content
        - Extract specific financial data
        - Generate insights and summaries
        
        View your document: https://stratify.ai/dashboard/documents/{document_id}
        
        Best regards,
        The Stratify AI Team
        """
        
        return await self.send_email(user_email, subject, body)
    
    async def send_processing_failed_email(
        self, 
        user_email: str, 
        document_name: str, 
        error_message: str
    ) -> bool:
        """Send email when document processing fails"""
        subject = f"Document Processing Failed: {document_name}"
        body = f"""
        Hi there,
        
        We encountered an issue processing your document "{document_name}".
        
        Error: {error_message}
        
        Please try uploading the document again, or contact our support team if the issue persists.
        
        Best regards,
        The Stratify AI Team
        """
        
        return await self.send_email(user_email, subject, body)
    
    async def send_demo_scheduled_email(
        self, 
        contact_email: str, 
        contact_name: str,
        demo_time: str
    ) -> bool:
        """Send email confirming demo scheduling"""
        subject = "Demo Scheduled - Stratify AI"
        body = f"""
        Hi {contact_name},
        
        Thank you for scheduling a demo with Stratify AI!
        
        Demo Details:
        - Date & Time: {demo_time}
        - Duration: 30 minutes
        - Meeting Link: [Will be sent separately]
        
        We'll show you how Stratify AI can transform your financial document processing workflow.
        
        If you need to reschedule, please reply to this email.
        
        Best regards,
        The Stratify AI Team
        """
        
        return await self.send_email(contact_email, subject, body)
