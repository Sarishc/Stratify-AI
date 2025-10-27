import os
import json
from typing import Dict, Any
from celery import Celery
from sqlalchemy.orm import Session
from services.db import SessionLocal
from services.storage import download_file_from_storage
from services.ai_service import AIQueryService
from utils.logger import get_logger

logger = get_logger(__name__)

# Celery configuration
CELERY_BROKER_URL = os.getenv("REDIS_URL", "redis://localhost:6379")
CELERY_RESULT_BACKEND = os.getenv("REDIS_URL", "redis://localhost:6379")

celery_app = Celery(
    "stratify_ai",
    broker=CELERY_BROKER_URL,
    backend=CELERY_RESULT_BACKEND
)

# Configure Celery
celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
)

ai_service = AIQueryService()

@celery_app.task(bind=True)
def process_document_task(self, document_id: int):
    """
    Background task to process uploaded documents
    """
    db = SessionLocal()
    try:
        from models.document import Document
        
        # Get document from database
        document = db.query(Document).filter(Document.id == document_id).first()
        if not document:
            logger.error(f"Document {document_id} not found")
            return {"status": "failed", "error": "Document not found"}
        
        # Update status to processing
        document.status = "processing"
        db.commit()
        
        logger.info(f"Starting processing for document {document_id}: {document.original_filename}")
        
        # Download file from storage
        file_path = download_file_from_storage(document.storage_url)
        
        # Process based on file type
        if document.file_type == "application/pdf":
            result = process_pdf_document(file_path, document)
        elif document.file_type.startswith("image/"):
            result = process_image_document(file_path, document)
        elif document.file_type == "text/csv":
            result = process_csv_document(file_path, document)
        else:
            result = process_generic_document(file_path, document)
        
        # Update document with results
        document.extracted_text = result.get("extracted_text", "")
        document.structured_data = result.get("structured_data", {})
        document.confidence_score = result.get("confidence_score", 0.0)
        document.processing_metadata = result.get("metadata", {})
        document.status = "processed"
        
        db.commit()
        
        logger.info(f"Document {document_id} processed successfully")
        
        return {
            "status": "success",
            "document_id": document_id,
            "extracted_text_length": len(result.get("extracted_text", "")),
            "confidence_score": result.get("confidence_score", 0.0)
        }
        
    except Exception as e:
        logger.error(f"Document processing failed for {document_id}: {e}")
        
        # Update document status to failed
        document.status = "failed"
        document.processing_metadata = {"error": str(e)}
        db.commit()
        
        return {"status": "failed", "error": str(e)}
        
    finally:
        db.close()

def process_pdf_document(file_path: str, document) -> Dict[str, Any]:
    """Process PDF documents using OCR and layout analysis"""
    try:
        import PyPDF2
        import pdf2image
        from PIL import Image
        import pytesseract
        
        # Extract text using PyPDF2
        with open(file_path, 'rb') as file:
            pdf_reader = PyPDF2.PdfReader(file)
            text_content = ""
            for page in pdf_reader.pages:
                text_content += page.extract_text() + "\n"
        
        # If text extraction is poor, use OCR on images
        if len(text_content.strip()) < 100:
            images = pdf2image.convert_from_path(file_path)
            ocr_text = ""
            for image in images:
                ocr_text += pytesseract.image_to_string(image) + "\n"
            text_content = ocr_text
        
        # Use AI to structure the data
        structured_data = extract_financial_data(text_content, "pdf")
        
        return {
            "extracted_text": text_content,
            "structured_data": structured_data,
            "confidence_score": 0.8 if len(text_content) > 100 else 0.5,
            "metadata": {
                "pages_processed": len(pdf_reader.pages),
                "extraction_method": "pdf_reader" if len(text_content) > 100 else "ocr"
            }
        }
        
    except Exception as e:
        logger.error(f"PDF processing failed: {e}")
        return {
            "extracted_text": "",
            "structured_data": {},
            "confidence_score": 0.0,
            "metadata": {"error": str(e)}
        }

def process_image_document(file_path: str, document) -> Dict[str, Any]:
    """Process image documents using OCR"""
    try:
        import pytesseract
        from PIL import Image
        
        # Open image and extract text
        image = Image.open(file_path)
        text_content = pytesseract.image_to_string(image)
        
        # Use AI to structure the data
        structured_data = extract_financial_data(text_content, "image")
        
        return {
            "extracted_text": text_content,
            "structured_data": structured_data,
            "confidence_score": 0.7 if len(text_content) > 50 else 0.3,
            "metadata": {
                "image_size": image.size,
                "extraction_method": "ocr"
            }
        }
        
    except Exception as e:
        logger.error(f"Image processing failed: {e}")
        return {
            "extracted_text": "",
            "structured_data": {},
            "confidence_score": 0.0,
            "metadata": {"error": str(e)}
        }

def process_csv_document(file_path: str, document) -> Dict[str, Any]:
    """Process CSV documents"""
    try:
        import pandas as pd
        
        # Read CSV file
        df = pd.read_csv(file_path)
        
        # Convert to structured format
        structured_data = {
            "type": "csv",
            "columns": df.columns.tolist(),
            "rows": len(df),
            "data": df.to_dict('records')
        }
        
        # Generate text summary
        text_content = f"CSV file with {len(df)} rows and {len(df.columns)} columns.\n"
        text_content += f"Columns: {', '.join(df.columns)}\n"
        text_content += f"Sample data:\n{df.head().to_string()}"
        
        return {
            "extracted_text": text_content,
            "structured_data": structured_data,
            "confidence_score": 0.9,
            "metadata": {
                "rows": len(df),
                "columns": len(df.columns),
                "extraction_method": "pandas"
            }
        }
        
    except Exception as e:
        logger.error(f"CSV processing failed: {e}")
        return {
            "extracted_text": "",
            "structured_data": {},
            "confidence_score": 0.0,
            "metadata": {"error": str(e)}
        }

def process_generic_document(file_path: str, document) -> Dict[str, Any]:
    """Process generic text documents"""
    try:
        with open(file_path, 'r', encoding='utf-8') as file:
            text_content = file.read()
        
        # Use AI to structure the data
        structured_data = extract_financial_data(text_content, "text")
        
        return {
            "extracted_text": text_content,
            "structured_data": structured_data,
            "confidence_score": 0.6,
            "metadata": {
                "extraction_method": "text_reader"
            }
        }
        
    except Exception as e:
        logger.error(f"Generic document processing failed: {e}")
        return {
            "extracted_text": "",
            "structured_data": {},
            "confidence_score": 0.0,
            "metadata": {"error": str(e)}
        }

def extract_financial_data(text: str, document_type: str) -> Dict[str, Any]:
    """Use AI to extract structured financial data from text"""
    try:
        # This is a simplified version - in production, you'd use more sophisticated AI models
        prompt = f"""Extract financial information from this {document_type} document and return as JSON.
        Look for: amounts, dates, vendor names, invoice numbers, account numbers, descriptions.
        
        Text: {text[:2000]}
        
        Return JSON with keys: amounts, dates, vendors, invoice_numbers, descriptions
        """
        
        # For now, return a basic structure
        # In production, this would call the AI service
        return {
            "type": document_type,
            "amounts": [],
            "dates": [],
            "vendors": [],
            "invoice_numbers": [],
            "descriptions": [],
            "raw_text": text[:500]  # Store first 500 chars for reference
        }
        
    except Exception as e:
        logger.error(f"Financial data extraction failed: {e}")
        return {"type": document_type, "error": str(e)}
