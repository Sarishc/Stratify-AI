from pydantic import BaseModel, EmailStr
from typing import Optional
from datetime import datetime

class UserBase(BaseModel):
    email: EmailStr
    full_name: str
    company: Optional[str] = None
    role: Optional[str] = None

class UserCreate(UserBase):
    supabase_id: Optional[str] = None

class UserUpdate(BaseModel):
    full_name: Optional[str] = None
    company: Optional[str] = None
    role: Optional[str] = None
    is_active: Optional[bool] = None

class UserResponse(UserBase):
    id: int
    is_active: bool
    is_verified: bool
    created_at: datetime
    updated_at: Optional[datetime] = None
    last_login: Optional[datetime] = None
    supabase_id: Optional[str] = None

    class Config:
        from_attributes = True