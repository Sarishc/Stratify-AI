from fastapi import APIRouter, HTTPException, Depends
from sqlalchemy.orm import Session
from typing import List
import time

from services.db import get_db
from services.ai_service import AIQueryService
from schemas.query import QueryRequest, QueryResponse, QueryLogResponse
from utils.logger import get_logger
from utils.security import get_current_user

router = APIRouter()
logger = get_logger(__name__)
ai_service = AIQueryService()

@router.post("/query", response_model=QueryResponse)
async def query_documents(
    request: QueryRequest,
    user_id: int = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Query documents using natural language
    """
    start_time = time.time()
    
    try:
        # Validate user owns the requested documents
        if request.context_documents:
            from models.document import Document
            user_docs = db.query(Document).filter(
                Document.user_id == user_id,
                Document.id.in_(request.context_documents),
                Document.is_deleted == False
            ).all()
            
            if len(user_docs) != len(request.context_documents):
                raise HTTPException(
                    status_code=400, 
                    detail="Some requested documents not found or not accessible"
                )
        
        # Get user's documents for context
        from models.document import Document
        if request.context_documents:
            documents = db.query(Document).filter(
                Document.user_id == user_id,
                Document.id.in_(request.context_documents),
                Document.is_deleted == False,
                Document.status == "processed"
            ).all()
        else:
            documents = db.query(Document).filter(
                Document.user_id == user_id,
                Document.is_deleted == False,
                Document.status == "processed"
            ).all()
        
        if not documents:
            raise HTTPException(
                status_code=400,
                detail="No processed documents found for querying"
            )
        
        # Build context from documents
        context = ai_service.build_context(documents)
        
        # Query AI service
        response = await ai_service.query_documents(
            query=request.query,
            context=context,
            user_id=user_id
        )
        
        processing_time_ms = int((time.time() - start_time) * 1000)
        
        # Save query log
        from models.query_log import QueryLog
        query_log = QueryLog(
            user_id=user_id,
            query=request.query,
            response=response["answer"],
            processing_time_ms=processing_time_ms,
            tokens_used=response.get("tokens_used"),
            model_used=response.get("model_used"),
            confidence_score=str(response.get("confidence_score", 0.0)),
            documents_used=[doc.id for doc in documents],
            context_length=len(context)
        )
        db.add(query_log)
        db.commit()
        
        logger.info(f"Query processed for user {user_id}: {request.query[:50]}...")
        
        return QueryResponse(
            answer=response["answer"],
            confidence_score=response.get("confidence_score"),
            sources_used=[doc.id for doc in documents],
            processing_time_ms=processing_time_ms,
            tokens_used=response.get("tokens_used"),
            model_used=response.get("model_used")
        )
        
    except Exception as e:
        logger.error(f"Query failed: {e}")
        raise HTTPException(status_code=500, detail=f"Query failed: {str(e)}")

@router.get("/query/history", response_model=List[QueryLogResponse])
async def get_query_history(
    user_id: int = Depends(get_current_user),
    db: Session = Depends(get_db),
    skip: int = 0,
    limit: int = 50
):
    """
    Get query history for the current user
    """
    from models.query_log import QueryLog
    
    query_logs = db.query(QueryLog).filter(
        QueryLog.user_id == user_id
    ).order_by(QueryLog.query_timestamp.desc()).offset(skip).limit(limit).all()
    
    return query_logs

@router.get("/query/suggestions")
async def get_query_suggestions(
    user_id: int = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Get suggested queries based on user's documents
    """
    from models.document import Document
    
    # Get user's processed documents
    documents = db.query(Document).filter(
        Document.user_id == user_id,
        Document.is_deleted == False,
        Document.status == "processed"
    ).all()
    
    if not documents:
        return {"suggestions": []}
    
    # Generate suggestions based on document types and content
    suggestions = [
        "What are the total expenses for this month?",
        "Show me all invoices over $10,000",
        "Summarize the financial performance",
        "What are the top revenue sources?",
        "Find all payments made to vendors",
        "What is the cash flow trend?",
        "Show me budget vs actual spending",
        "What are the outstanding receivables?"
    ]
    
    return {"suggestions": suggestions[:5]}