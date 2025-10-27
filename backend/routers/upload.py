from fastapi import APIRouter, UploadFile, File, HTTPException, Depends, BackgroundTasks
from sqlalchemy.orm import Session
from typing import List
import uuid
import os
from datetime import datetime

from services.db import get_db
from services.storage import save_file_to_storage
from services.ingestion_service import process_document_task
from schemas.document import DocumentCreate, DocumentResponse
from utils.logger import get_logger
from utils.security import get_current_user

router = APIRouter()
logger = get_logger(__name__)

@router.post("/upload", response_model=dict)
async def upload_document(
    file: UploadFile = File(...),
    user_id: int = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Upload a document for processing
    Supports PDF, images, CSV, and other financial document formats
    """
    try:
        # Validate file type
        allowed_types = [
            "application/pdf",
            "image/jpeg", 
            "image/png",
            "text/csv",
            "application/vnd.ms-excel",
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        ]
        
        if file.content_type not in allowed_types:
            raise HTTPException(
                status_code=400, 
                detail=f"File type {file.content_type} not supported. Allowed types: {allowed_types}"
            )
        
        # Generate unique filename
        file_extension = os.path.splitext(file.filename)[1]
        unique_filename = f"{uuid.uuid4()}{file_extension}"
        
        # Save file to storage
        storage_url = await save_file_to_storage(file, unique_filename)
        
        # Create document record
        document_data = DocumentCreate(
            filename=unique_filename,
            original_filename=file.filename,
            file_type=file.content_type,
            file_size=file.size,
            user_id=user_id,
            storage_url=storage_url
        )
        
        # Save to database
        from models.document import Document
        db_document = Document(**document_data.dict())
        db.add(db_document)
        db.commit()
        db.refresh(db_document)
        
        # Queue background processing task
        task_id = process_document_task.delay(db_document.id)
        
        logger.info(f"Document uploaded successfully: {db_document.id} by user {user_id}")
        
        return {
            "message": "File uploaded successfully",
            "document_id": db_document.id,
            "task_id": str(task_id),
            "status": "processing"
        }
        
    except Exception as e:
        logger.error(f"Upload failed: {e}")
        raise HTTPException(status_code=500, detail=f"Upload failed: {str(e)}")

@router.get("/documents", response_model=List[DocumentResponse])
async def get_user_documents(
    user_id: int = Depends(get_current_user),
    db: Session = Depends(get_db),
    skip: int = 0,
    limit: int = 100
):
    """
    Get all documents for the current user
    """
    from models.document import Document
    
    documents = db.query(Document).filter(
        Document.user_id == user_id,
        Document.is_deleted == False
    ).offset(skip).limit(limit).all()
    
    return documents

@router.get("/documents/{document_id}", response_model=DocumentResponse)
async def get_document(
    document_id: int,
    user_id: int = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Get a specific document by ID
    """
    from models.document import Document
    
    document = db.query(Document).filter(
        Document.id == document_id,
        Document.user_id == user_id,
        Document.is_deleted == False
    ).first()
    
    if not document:
        raise HTTPException(status_code=404, detail="Document not found")
    
    return document

@router.delete("/documents/{document_id}")
async def delete_document(
    document_id: int,
    user_id: int = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Soft delete a document
    """
    from models.document import Document
    
    document = db.query(Document).filter(
        Document.id == document_id,
        Document.user_id == user_id
    ).first()
    
    if not document:
        raise HTTPException(status_code=404, detail="Document not found")
    
    document.is_deleted = True
    db.commit()
    
    logger.info(f"Document {document_id} deleted by user {user_id}")
    
    return {"message": "Document deleted successfully"}