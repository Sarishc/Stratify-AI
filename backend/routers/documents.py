"""
Documents management router
"""

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from typing import List, Optional
import structlog

from db.session import get_db
from models.user import User
from models.document import Document, Extraction
from schemas.document import DocumentResponse, ExtractionResponse
from routers.auth import get_current_user
from utils.logger import LoggerMixin

logger = structlog.get_logger()
router = APIRouter()

@router.get("/", response_model=List[DocumentResponse])
async def get_documents(
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
    status: Optional[str] = None,
    file_type: Optional[str] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get user's documents with filtering"""
    query = db.query(Document).filter(Document.user_id == current_user.id)
    
    if status:
        query = query.filter(Document.status == status)
    
    if file_type:
        query = query.filter(Document.file_type == file_type)
    
    documents = query.offset(skip).limit(limit).all()
    
    return documents

@router.get("/{document_id}", response_model=DocumentResponse)
async def get_document(
    document_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get specific document"""
    document = db.query(Document).filter(
        Document.id == document_id,
        Document.user_id == current_user.id
    ).first()
    
    if not document:
        raise HTTPException(
            status_code=404,
            detail="Document not found"
        )
    
    return document

@router.get("/{document_id}/extractions", response_model=List[ExtractionResponse])
async def get_document_extractions(
    document_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get all extractions for a document"""
    # Verify document ownership
    document = db.query(Document).filter(
        Document.id == document_id,
        Document.user_id == current_user.id
    ).first()
    
    if not document:
        raise HTTPException(
            status_code=404,
            detail="Document not found"
        )
    
    extractions = db.query(Extraction).filter(
        Extraction.document_id == document_id
    ).all()
    
    return extractions

@router.delete("/{document_id}")
async def delete_document(
    document_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Delete a document"""
    document = db.query(Document).filter(
        Document.id == document_id,
        Document.user_id == current_user.id
    ).first()
    
    if not document:
        raise HTTPException(
            status_code=404,
            detail="Document not found"
        )
    
    # Delete associated extractions
    db.query(Extraction).filter(Extraction.document_id == document_id).delete()
    
    # Delete document
    db.delete(document)
    db.commit()
    
    logger.info("Document deleted", 
               document_id=document_id,
               user_id=current_user.id)
    
    return {"message": "Document deleted successfully"}

@router.get("/stats/summary")
async def get_document_stats(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get document processing statistics"""
    total_documents = db.query(Document).filter(
        Document.user_id == current_user.id
    ).count()
    
    completed_documents = db.query(Document).filter(
        Document.user_id == current_user.id,
        Document.status == "completed"
    ).count()
    
    failed_documents = db.query(Document).filter(
        Document.user_id == current_user.id,
        Document.status == "failed"
    ).count()
    
    processing_documents = db.query(Document).filter(
        Document.user_id == current_user.id,
        Document.processing_status == "in_progress"
    ).count()
    
    # Get file type distribution
    file_types = db.query(Document.file_type, db.func.count(Document.id)).filter(
        Document.user_id == current_user.id
    ).group_by(Document.file_type).all()
    
    return {
        "total_documents": total_documents,
        "completed_documents": completed_documents,
        "failed_documents": failed_documents,
        "processing_documents": processing_documents,
        "success_rate": (completed_documents / total_documents * 100) if total_documents > 0 else 0,
        "file_type_distribution": dict(file_types)
    }
