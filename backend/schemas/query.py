from pydantic import BaseModel
from typing import Optional, List
from datetime import datetime

class QueryRequest(BaseModel):
    query: str
    user_id: int
    context_documents: Optional[List[int]] = None  # Specific document IDs to query

class QueryResponse(BaseModel):
    answer: str
    confidence_score: Optional[float] = None
    sources_used: Optional[List[int]] = None  # Document IDs used
    processing_time_ms: Optional[int] = None
    tokens_used: Optional[int] = None
    model_used: Optional[str] = None

class QueryLogResponse(BaseModel):
    id: int
    user_id: int
    query: str
    response: str
    query_timestamp: datetime
    processing_time_ms: Optional[int] = None
    tokens_used: Optional[int] = None
    model_used: Optional[str] = None
    confidence_score: Optional[str] = None
    documents_used: Optional[List[int]] = None
    context_length: Optional[int] = None

    class Config:
        from_attributes = True
