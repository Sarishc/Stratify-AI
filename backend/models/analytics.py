"""
Analytics model definitions
"""

from sqlalchemy import Column, Integer, String, DateTime, Boolean, Text, JSON, Float, ForeignKey
from sqlalchemy.sql import func
from db.base import Base

class AnalyticsEvent(Base):
    """Analytics event model"""
    __tablename__ = "analytics_events"
    
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True, index=True)
    event_type = Column(String(100), nullable=False, index=True)
    event_name = Column(String(100), nullable=False, index=True)
    properties = Column(JSON, default=dict)
    session_id = Column(String(255), nullable=True, index=True)
    ip_address = Column(String(45), nullable=True)
    user_agent = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

class SystemMetrics(Base):
    """System metrics model"""
    __tablename__ = "system_metrics"
    
    id = Column(Integer, primary_key=True, index=True)
    metric_name = Column(String(100), nullable=False, index=True)
    metric_value = Column(Float, nullable=False)
    metric_unit = Column(String(50), nullable=True)
    tags = Column(JSON, default=dict)
    timestamp = Column(DateTime(timezone=True), server_default=func.now())

class DocumentMetrics(Base):
    """Document processing metrics model"""
    __tablename__ = "document_metrics"
    
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True, index=True)
    date = Column(DateTime(timezone=True), nullable=False, index=True)
    documents_processed = Column(Integer, default=0)
    documents_successful = Column(Integer, default=0)
    documents_failed = Column(Integer, default=0)
    total_processing_time = Column(Float, default=0.0)  # in seconds
    average_confidence = Column(Float, default=0.0)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
