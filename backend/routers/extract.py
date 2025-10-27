"""
Document extraction router
"""

from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks
from sqlalchemy.orm import Session
from typing import List, Dict, Any
import structlog

from db.session import get_db
from models.user import User
from models.document import Document, Extraction
from schemas.document import ExtractionResponse, ExtractionCreate
from routers.auth import get_current_user
from services.extraction_service import ExtractionService
from utils.logger import LoggerMixin

logger = structlog.get_logger()
router = APIRouter()

@router.post("/{document_id}", response_model=ExtractionResponse)
async def extract_document(
    document_id: int,
    schema_name: str,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Extract data from a document"""
    logger.info("Document extraction request", 
               document_id=document_id,
               user_id=current_user.id,
               schema_name=schema_name)
    
    # Get document
    document = db.query(Document).filter(
        Document.id == document_id,
        Document.user_id == current_user.id
    ).first()
    
    if not document:
        raise HTTPException(
            status_code=404,
            detail="Document not found"
        )
    
    if document.status != "uploaded":
        raise HTTPException(
            status_code=400,
            detail="Document is not ready for extraction"
        )
    
    # Update document status
    document.processing_status = "in_progress"
    db.commit()
    
    # Initialize extraction service
    extraction_service = ExtractionService()
    
    try:
        # Process document
        result = await extraction_service.process_document(
            document_id=document_id,
            file_path=document.file_path,
            file_type=document.file_type,
            schema_name=schema_name,
            user_id=current_user.id
        )
        
        # Create extraction record
        extraction = Extraction(
            document_id=document_id,
            user_id=current_user.id,
            schema_name=schema_name,
            extracted_data=result['extracted_data'],
            confidence_scores=result['confidence_scores'],
            bounding_boxes=result['bounding_boxes']
        )
        
        db.add(extraction)
        
        # Update document status
        document.status = "completed"
        document.processing_status = "completed"
        document.confidence_score = result['overall_confidence']
        document.processed_at = result['processed_at']
        
        db.commit()
        db.refresh(extraction)
        
        logger.info("Document extraction completed", 
                   document_id=document_id,
                   extraction_id=extraction.id,
                   confidence=result['overall_confidence'])
        
        return extraction
        
    except Exception as e:
        logger.error("Document extraction failed", 
                    document_id=document_id,
                    error=str(e))
        
        # Update document status
        document.status = "failed"
        document.processing_status = "failed"
        document.error_message = str(e)
        db.commit()
        
        raise HTTPException(
            status_code=500,
            detail=f"Extraction failed: {str(e)}"
        )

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

@router.get("/extractions/{extraction_id}", response_model=ExtractionResponse)
async def get_extraction(
    extraction_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get specific extraction"""
    extraction = db.query(Extraction).filter(
        Extraction.id == extraction_id,
        Extraction.user_id == current_user.id
    ).first()
    
    if not extraction:
        raise HTTPException(
            status_code=404,
            detail="Extraction not found"
        )
    
    return extraction

@router.put("/extractions/{extraction_id}", response_model=ExtractionResponse)
async def update_extraction(
    extraction_id: int,
    extraction_data: Dict[str, Any],
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Update extraction data"""
    extraction = db.query(Extraction).filter(
        Extraction.id == extraction_id,
        Extraction.user_id == current_user.id
    ).first()
    
    if not extraction:
        raise HTTPException(
            status_code=404,
            detail="Extraction not found"
        )
    
    # Update extraction data
    extraction.extracted_data = extraction_data
    extraction.version += 1
    
    db.commit()
    db.refresh(extraction)
    
    logger.info("Extraction updated", 
               extraction_id=extraction_id,
               user_id=current_user.id)
    
    return extraction

@router.post("/extractions/{extraction_id}/approve")
async def approve_extraction(
    extraction_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Approve an extraction"""
    extraction = db.query(Extraction).filter(
        Extraction.id == extraction_id,
        Extraction.user_id == current_user.id
    ).first()
    
    if not extraction:
        raise HTTPException(
            status_code=404,
            detail="Extraction not found"
        )
    
    extraction.is_approved = True
    extraction.is_rejected = False
    extraction.reviewed_by = current_user.id
    
    db.commit()
    
    logger.info("Extraction approved", 
               extraction_id=extraction_id,
               user_id=current_user.id)
    
    return {"message": "Extraction approved successfully"}

@router.post("/extractions/{extraction_id}/reject")
async def reject_extraction(
    extraction_id: int,
    notes: str = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Reject an extraction"""
    extraction = db.query(Extraction).filter(
        Extraction.id == extraction_id,
        Extraction.user_id == current_user.id
    ).first()
    
    if not extraction:
        raise HTTPException(
            status_code=404,
            detail="Extraction not found"
        )
    
    extraction.is_approved = False
    extraction.is_rejected = True
    extraction.reviewed_by = current_user.id
    extraction.review_notes = notes
    
    db.commit()
    
    logger.info("Extraction rejected", 
               extraction_id=extraction_id,
               user_id=current_user.id)
    
    return {"message": "Extraction rejected successfully"}

@router.get("/schemas/available")
async def get_available_schemas():
    """Get available extraction schemas"""
    schemas = [
        {
            "name": "invoice",
            "display_name": "Invoice",
            "description": "Extract data from invoices",
            "fields": ["vendor", "amount", "date", "invoice_number", "line_items"]
        },
        {
            "name": "contract",
            "display_name": "Contract",
            "description": "Extract data from contracts",
            "fields": ["parties", "effective_date", "expiration_date", "terms", "amount"]
        },
        {
            "name": "statement",
            "display_name": "Bank Statement",
            "description": "Extract data from bank statements",
            "fields": ["account_number", "statement_date", "transactions", "balance"]
        },
        {
            "name": "receipt",
            "display_name": "Receipt",
            "description": "Extract data from receipts",
            "fields": ["merchant", "amount", "date", "items", "tax"]
        }
    ]
    
    return {"schemas": schemas}
