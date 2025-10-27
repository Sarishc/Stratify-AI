from sqlalchemy import Column, Integer, String, DateTime, ForeignKey, Text, JSON
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from .base import Base

class QueryLog(Base):
    __tablename__ = "query_logs"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    query = Column(Text, nullable=False)
    response = Column(Text, nullable=False)
    query_timestamp = Column(DateTime(timezone=True), server_default=func.now())
    
    # Query metadata
    processing_time_ms = Column(Integer)  # Response time in milliseconds
    tokens_used = Column(Integer)  # AI tokens consumed
    model_used = Column(String)  # GPT-4, Claude, etc.
    confidence_score = Column(String)  # AI confidence in response
    
    # Context used for query
    documents_used = Column(JSON)  # List of document IDs used
    context_length = Column(Integer)  # Total context length
    
    # Relationships
    user = relationship("User", back_populates="query_logs")
    
    def __repr__(self):
        return f"<QueryLog(id={self.id}, user_id={self.user_id}, query='{self.query[:50]}...')>"
