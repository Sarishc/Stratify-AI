"""
Document templates router
"""

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from typing import List, Optional
import structlog

from db.session import get_db
from models.user import User
from models.document import DocumentTemplate
from schemas.document import DocumentTemplateResponse, DocumentTemplateCreate
from routers.auth import get_current_user
from utils.logger import LoggerMixin

logger = structlog.get_logger()
router = APIRouter()

@router.get("/", response_model=List[DocumentTemplateResponse])
async def get_templates(
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
    document_type: Optional[str] = None,
    is_public: Optional[bool] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get document templates"""
    query = db.query(DocumentTemplate)
    
    if document_type:
        query = query.filter(DocumentTemplate.document_type == document_type)
    
    if is_public is not None:
        query = query.filter(DocumentTemplate.is_public == is_public)
    
    templates = query.offset(skip).limit(limit).all()
    
    return templates

@router.get("/{template_id}", response_model=DocumentTemplateResponse)
async def get_template(
    template_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get specific template"""
    template = db.query(DocumentTemplate).filter(
        DocumentTemplate.id == template_id
    ).first()
    
    if not template:
        raise HTTPException(
            status_code=404,
            detail="Template not found"
        )
    
    return template

@router.post("/", response_model=DocumentTemplateResponse)
async def create_template(
    template: DocumentTemplateCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Create a new template"""
    logger.info("Template creation request", 
               user_id=current_user.id,
               template_name=template.name)
    
    db_template = DocumentTemplate(
        name=template.name,
        description=template.description,
        document_type=template.document_type,
        schema_definition=template.schema_definition,
        sample_documents=template.sample_documents or [],
        is_public=template.is_public,
        created_by=current_user.id
    )
    
    db.add(db_template)
    db.commit()
    db.refresh(db_template)
    
    logger.info("Template created", 
               template_id=db_template.id,
               user_id=current_user.id)
    
    return db_template

@router.put("/{template_id}", response_model=DocumentTemplateResponse)
async def update_template(
    template_id: int,
    template: DocumentTemplateCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Update a template"""
    db_template = db.query(DocumentTemplate).filter(
        DocumentTemplate.id == template_id,
        DocumentTemplate.created_by == current_user.id
    ).first()
    
    if not db_template:
        raise HTTPException(
            status_code=404,
            detail="Template not found or access denied"
        )
    
    db_template.name = template.name
    db_template.description = template.description
    db_template.document_type = template.document_type
    db_template.schema_definition = template.schema_definition
    db_template.sample_documents = template.sample_documents or []
    db_template.is_public = template.is_public
    
    db.commit()
    db.refresh(db_template)
    
    logger.info("Template updated", 
               template_id=template_id,
               user_id=current_user.id)
    
    return db_template

@router.delete("/{template_id}")
async def delete_template(
    template_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Delete a template"""
    template = db.query(DocumentTemplate).filter(
        DocumentTemplate.id == template_id,
        DocumentTemplate.created_by == current_user.id
    ).first()
    
    if not template:
        raise HTTPException(
            status_code=404,
            detail="Template not found or access denied"
        )
    
    db.delete(template)
    db.commit()
    
    logger.info("Template deleted", 
               template_id=template_id,
               user_id=current_user.id)
    
    return {"message": "Template deleted successfully"}

@router.post("/{template_id}/download")
async def download_template(
    template_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Download a template (increment download count)"""
    template = db.query(DocumentTemplate).filter(
        DocumentTemplate.id == template_id
    ).first()
    
    if not template:
        raise HTTPException(
            status_code=404,
            detail="Template not found"
        )
    
    template.downloads_count += 1
    db.commit()
    
    logger.info("Template downloaded", 
               template_id=template_id,
               user_id=current_user.id)
    
    return {"message": "Template download recorded"}

@router.post("/{template_id}/rate")
async def rate_template(
    template_id: int,
    rating: float,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Rate a template"""
    if not 0.0 <= rating <= 5.0:
        raise HTTPException(
            status_code=400,
            detail="Rating must be between 0.0 and 5.0"
        )
    
    template = db.query(DocumentTemplate).filter(
        DocumentTemplate.id == template_id
    ).first()
    
    if not template:
        raise HTTPException(
            status_code=404,
            detail="Template not found"
        )
    
    # Simple average rating calculation
    # In a real app, you'd have a separate ratings table
    template.rating = (template.rating + rating) / 2
    db.commit()
    
    logger.info("Template rated", 
               template_id=template_id,
               user_id=current_user.id,
               rating=rating)
    
    return {"message": "Template rated successfully"}

@router.get("/marketplace/popular")
async def get_popular_templates(
    limit: int = Query(10, ge=1, le=50),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get popular templates from marketplace"""
    templates = db.query(DocumentTemplate).filter(
        DocumentTemplate.is_public == True
    ).order_by(
        DocumentTemplate.downloads_count.desc()
    ).limit(limit).all()
    
    return templates

@router.get("/types/available")
async def get_available_template_types():
    """Get available template types"""
    types = [
        {
            "type": "invoice",
            "name": "Invoice",
            "description": "Extract data from invoices",
            "icon": "receipt"
        },
        {
            "type": "contract",
            "name": "Contract",
            "description": "Extract data from contracts",
            "icon": "description"
        },
        {
            "type": "statement",
            "name": "Bank Statement",
            "description": "Extract data from bank statements",
            "icon": "account_balance"
        },
        {
            "type": "receipt",
            "name": "Receipt",
            "description": "Extract data from receipts",
            "icon": "local_grocery_store"
        },
        {
            "type": "w2",
            "name": "W-2 Form",
            "description": "Extract data from W-2 forms",
            "icon": "assignment"
        }
    ]
    
    return {"types": types}
