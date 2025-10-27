from pydantic import BaseModel, EmailStr
from typing import Optional
from datetime import datetime

class ContactBase(BaseModel):
    name: str
    email: EmailStr
    company: Optional[str] = None
    phone: Optional[str] = None
    message: Optional[str] = None
    source: Optional[str] = "website"

class ContactCreate(ContactBase):
    pass

class ContactUpdate(BaseModel):
    status: Optional[str] = None
    notes: Optional[str] = None
    is_qualified: Optional[bool] = None
    last_contacted: Optional[datetime] = None

class ContactResponse(ContactBase):
    id: int
    status: str
    created_at: datetime
    updated_at: Optional[datetime] = None
    last_contacted: Optional[datetime] = None
    notes: Optional[str] = None
    is_qualified: bool

    class Config:
        from_attributes = True
