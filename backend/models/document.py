from sqlalchemy import Column, Integer, String, DateTime, ForeignKey, JSON, Text, Boolean, Float
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from .base import Base

class Document(Base):
    __tablename__ = "documents"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    filename = Column(String, index=True, nullable=False)
    original_filename = Column(String, nullable=False)
    file_type = Column(String, nullable=False)  # pdf, image, csv, etc.
    file_size = Column(Integer)  # in bytes
    storage_url = Column(String, nullable=False)  # Supabase storage URL
    status = Column(String, default="uploaded")  # uploaded, processing, processed, failed
    upload_timestamp = Column(DateTime(timezone=True), server_default=func.now())
    processing_timestamp = Column(DateTime(timezone=True), onupdate=func.now())
    
    # AI Processing Results
    extracted_text = Column(Text)
    structured_data = Column(JSON)  # Parsed structured data
    confidence_score = Column(Float)  # AI confidence score (0-1)
    processing_metadata = Column(JSON, default=dict)
    
    # File integrity
    checksum = Column(String)  # For integrity checks
    is_deleted = Column(Boolean, default=False)
    
    # Relationships
    user = relationship("User", back_populates="documents")
    
    def __repr__(self):
        return f"<Document(id={self.id}, filename='{self.filename}', status='{self.status}')>"