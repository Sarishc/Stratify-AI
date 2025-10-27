"""
Document extraction service
"""

import os
import asyncio
from typing import Dict, Any, List
import structlog
from datetime import datetime
import json

from utils.logger import LoggerMixin
from utils.redactor import redact_document_data
from ml.pipeline import DocumentProcessor
from ml.schema_infer import SchemaInferencer

logger = structlog.get_logger()

class ExtractionService(LoggerMixin):
    """Service for document extraction"""
    
    def __init__(self):
        self.document_processor = DocumentProcessor()
        self.schema_inferencer = SchemaInferencer()
    
    async def process_document(
        self,
        document_id: int,
        file_path: str,
        file_type: str,
        schema_name: str,
        user_id: int,
        enable_redaction: bool = True
    ) -> Dict[str, Any]:
        """Process a document for extraction"""
        
        self.logger.info("Starting document processing", 
                        document_id=document_id,
                        file_type=file_type,
                        schema_name=schema_name)
        
        try:
            # Step 1: Load and preprocess document
            document_data = await self._load_document(file_path, file_type)
            
            # Step 2: Run OCR and layout analysis
            ocr_result = await self._run_ocr(document_data)
            
            # Step 3: Extract structured data using VLM
            extraction_result = await self._extract_structured_data(
                ocr_result, schema_name
            )
            
            # Step 4: Apply PII redaction if enabled
            if enable_redaction:
                extraction_result['extracted_data'] = redact_document_data(
                    extraction_result['extracted_data']
                )
            
            # Step 5: Calculate confidence scores
            confidence_scores = self._calculate_confidence_scores(
                extraction_result['extracted_data']
            )
            
            # Step 6: Generate bounding boxes for visual highlighting
            bounding_boxes = self._generate_bounding_boxes(
                extraction_result['extracted_data'],
                ocr_result
            )
            
            result = {
                'extracted_data': extraction_result['extracted_data'],
                'confidence_scores': confidence_scores,
                'bounding_boxes': bounding_boxes,
                'overall_confidence': extraction_result['confidence'],
                'processed_at': datetime.utcnow().isoformat(),
                'processing_metadata': {
                    'file_type': file_type,
                    'schema_name': schema_name,
                    'redaction_enabled': enable_redaction
                }
            }
            
            self.logger.info("Document processing completed", 
                            document_id=document_id,
                            overall_confidence=result['overall_confidence'])
            
            return result
            
        except Exception as e:
            self.logger.error("Document processing failed", 
                             document_id=document_id,
                             error=str(e))
            raise
    
    async def _load_document(self, file_path: str, file_type: str) -> Dict[str, Any]:
        """Load document based on file type"""
        
        if file_type == 'pdf':
            return await self._load_pdf(file_path)
        elif file_type == 'image':
            return await self._load_image(file_path)
        elif file_type in ['docx', 'xlsx']:
            return await self._load_office_document(file_path, file_type)
        else:
            raise ValueError(f"Unsupported file type: {file_type}")
    
    async def _load_pdf(self, file_path: str) -> Dict[str, Any]:
        """Load PDF document"""
        # This would use pdf2image or similar to convert PDF to images
        # For now, return mock data
        return {
            'type': 'pdf',
            'pages': [{'page_number': 1, 'image_path': file_path}],
            'metadata': {'page_count': 1}
        }
    
    async def _load_image(self, file_path: str) -> Dict[str, Any]:
        """Load image document"""
        return {
            'type': 'image',
            'image_path': file_path,
            'metadata': {'format': 'image'}
        }
    
    async def _load_office_document(self, file_path: str, file_type: str) -> Dict[str, Any]:
        """Load Office document (DOCX, XLSX)"""
        return {
            'type': file_type,
            'file_path': file_path,
            'metadata': {'format': file_type}
        }
    
    async def _run_ocr(self, document_data: Dict[str, Any]) -> Dict[str, Any]:
        """Run OCR on document"""
        
        # This would use pytesseract or similar OCR engine
        # For now, return mock OCR result
        mock_ocr_result = {
            'text': "INVOICE\nVendor: ABC Company\nAmount: $1,234.56\nDate: 2024-01-01",
            'confidence': 0.95,
            'bounding_boxes': [
                {'text': 'INVOICE', 'bbox': [100, 50, 200, 80], 'confidence': 0.98},
                {'text': 'Vendor: ABC Company', 'bbox': [100, 100, 300, 130], 'confidence': 0.92},
                {'text': 'Amount: $1,234.56', 'bbox': [100, 150, 250, 180], 'confidence': 0.96},
                {'text': 'Date: 2024-01-01', 'bbox': [100, 200, 250, 230], 'confidence': 0.94}
            ]
        }
        
        return mock_ocr_result
    
    async def _extract_structured_data(
        self, 
        ocr_result: Dict[str, Any], 
        schema_name: str
    ) -> Dict[str, Any]:
        """Extract structured data using VLM and LLM"""
        
        # This would use the ML pipeline to extract structured data
        # For now, return mock extraction result
        mock_extraction = {
            'extracted_data': {
                'document_type': 'invoice',
                'vendor': 'ABC Company',
                'amount': 1234.56,
                'date': '2024-01-01',
                'invoice_number': 'INV-001',
                'line_items': [
                    {'description': 'Service Fee', 'amount': 1234.56}
                ]
            },
            'confidence': 0.92
        }
        
        return mock_extraction
    
    def _calculate_confidence_scores(self, extracted_data: Dict[str, Any]) -> Dict[str, float]:
        """Calculate confidence scores for extracted fields"""
        
        # Simple confidence calculation based on field presence and type
        confidence_scores = {}
        
        for field, value in extracted_data.items():
            if value is None or value == '':
                confidence_scores[field] = 0.0
            elif isinstance(value, (int, float)) and value > 0:
                confidence_scores[field] = 0.9
            elif isinstance(value, str) and len(value) > 2:
                confidence_scores[field] = 0.8
            else:
                confidence_scores[field] = 0.5
        
        return confidence_scores
    
    def _generate_bounding_boxes(
        self, 
        extracted_data: Dict[str, Any], 
        ocr_result: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Generate bounding boxes for visual highlighting"""
        
        # Map extracted fields to OCR bounding boxes
        bounding_boxes = {}
        
        for field, value in extracted_data.items():
            if isinstance(value, str):
                # Find matching text in OCR result
                for bbox in ocr_result.get('bounding_boxes', []):
                    if value.lower() in bbox['text'].lower():
                        bounding_boxes[field] = bbox['bbox']
                        break
        
        return bounding_boxes
    
    async def batch_process_documents(
        self, 
        document_ids: List[int], 
        schema_name: str,
        user_id: int
    ) -> List[Dict[str, Any]]:
        """Process multiple documents in batch"""
        
        self.logger.info("Starting batch processing", 
                        document_count=len(document_ids),
                        schema_name=schema_name)
        
        results = []
        
        for document_id in document_ids:
            try:
                # This would get document info from database
                # For now, use mock data
                result = await self.process_document(
                    document_id=document_id,
                    file_path=f"uploads/document_{document_id}.pdf",
                    file_type="pdf",
                    schema_name=schema_name,
                    user_id=user_id
                )
                results.append(result)
                
            except Exception as e:
                self.logger.error("Batch processing failed for document", 
                                 document_id=document_id,
                                 error=str(e))
                results.append({
                    'document_id': document_id,
                    'error': str(e),
                    'success': False
                })
        
        self.logger.info("Batch processing completed", 
                        successful=len([r for r in results if r.get('success', True)]),
                        failed=len([r for r in results if not r.get('success', True)]))
        
        return results
