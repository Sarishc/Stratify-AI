from pydantic import BaseModel
from typing import Optional, Dict, Any
from datetime import datetime

class DocumentBase(BaseModel):
    filename: str
    file_type: str
    file_size: Optional[int] = None

class DocumentCreate(DocumentBase):
    user_id: int
    storage_url: str
    checksum: Optional[str] = None

class DocumentUpdate(BaseModel):
    status: Optional[str] = None
    extracted_text: Optional[str] = None
    structured_data: Optional[Dict[str, Any]] = None
    confidence_score: Optional[float] = None
    processing_metadata: Optional[Dict[str, Any]] = None

class DocumentResponse(DocumentBase):
    id: int
    user_id: int
    original_filename: str
    storage_url: str
    status: str
    upload_timestamp: datetime
    processing_timestamp: Optional[datetime] = None
    extracted_text: Optional[str] = None
    structured_data: Optional[Dict[str, Any]] = None
    confidence_score: Optional[float] = None
    processing_metadata: Optional[Dict[str, Any]] = None
    checksum: Optional[str] = None
    is_deleted: bool

    class Config:
        from_attributes = True