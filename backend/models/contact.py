from sqlalchemy import Column, Integer, String, DateTime, Text, Boolean
from sqlalchemy.sql import func
from .base import Base

class Contact(Base):
    __tablename__ = "contacts"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False)
    email = Column(String, nullable=False, index=True)
    company = Column(String)
    phone = Column(String)
    message = Column(Text)
    source = Column(String, default="website")  # website, demo, contact_form
    status = Column(String, default="new")  # new, contacted, qualified, converted
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
    
    # Follow-up tracking
    last_contacted = Column(DateTime(timezone=True))
    notes = Column(Text)
    is_qualified = Column(Boolean, default=False)
    
    def __repr__(self):
        return f"<Contact(id={self.id}, name='{self.name}', email='{self.email}')>"
