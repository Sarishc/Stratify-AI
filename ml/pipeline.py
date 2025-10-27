"""
Document processing pipeline using LayoutLMv3 and LLMs
"""

import asyncio
from typing import Dict, Any, List, Tuple
import structlog
from datetime import datetime
import json
import os

from utils.logger import LoggerMixin
from transformers import LayoutLMv3Processor, LayoutLMv3ForTokenClassification
from PIL import Image
import torch
import pytesseract
from pdf2image import convert_from_path

logger = structlog.get_logger()

class DocumentProcessor(LoggerMixin):
    """Main document processing pipeline"""
    
    def __init__(self):
        self.processor = None
        self.model = None
        self.device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        self._load_models()
    
    def _load_models(self):
        """Load pre-trained models"""
        try:
            # Load LayoutLMv3 for document understanding
            self.processor = LayoutLMv3Processor.from_pretrained("microsoft/layoutlmv3-base")
            self.model = LayoutLMv3ForTokenClassification.from_pretrained("microsoft/layoutlmv3-base")
            self.model.to(self.device)
            
            self.logger.info("Models loaded successfully", device=str(self.device))
            
        except Exception as e:
            self.logger.error("Failed to load models", error=str(e))
            # Fallback to mock processing
            self.processor = None
            self.model = None
    
    async def process_document(
        self,
        file_path: str,
        file_type: str,
        schema_name: str
    ) -> Dict[str, Any]:
        """Process a document through the ML pipeline"""
        
        self.logger.info("Starting document processing", 
                        file_path=file_path,
                        file_type=file_type,
                        schema_name=schema_name)
        
        try:
            # Step 1: Convert document to images
            images = await self._convert_to_images(file_path, file_type)
            
            # Step 2: Run OCR on each page
            ocr_results = []
            for i, image in enumerate(images):
                ocr_result = await self._run_ocr(image, page_number=i)
                ocr_results.append(ocr_result)
            
            # Step 3: Run layout analysis
            layout_results = await self._analyze_layout(images, ocr_results)
            
            # Step 4: Extract structured data
            extracted_data = await self._extract_structured_data(
                ocr_results, layout_results, schema_name
            )
            
            # Step 5: Calculate confidence scores
            confidence_scores = self._calculate_confidence_scores(extracted_data)
            
            result = {
                'extracted_data': extracted_data,
                'confidence_scores': confidence_scores,
                'processing_metadata': {
                    'file_type': file_type,
                    'schema_name': schema_name,
                    'pages_processed': len(images),
                    'processing_time': datetime.utcnow().isoformat()
                }
            }
            
            self.logger.info("Document processing completed", 
                            confidence=confidence_scores.get('overall', 0.0))
            
            return result
            
        except Exception as e:
            self.logger.error("Document processing failed", 
                             file_path=file_path,
                             error=str(e))
            raise
    
    async def _convert_to_images(self, file_path: str, file_type: str) -> List[Image.Image]:
        """Convert document to images"""
        
        if file_type == 'pdf':
            # Convert PDF to images
            images = convert_from_path(file_path, dpi=300)
            return images
        elif file_type == 'image':
            # Load single image
            image = Image.open(file_path)
            return [image]
        else:
            raise ValueError(f"Unsupported file type: {file_type}")
    
    async def _run_ocr(self, image: Image.Image, page_number: int = 0) -> Dict[str, Any]:
        """Run OCR on an image"""
        
        try:
            # Use pytesseract for OCR
            ocr_data = pytesseract.image_to_data(
                image, 
                output_type=pytesseract.Output.DICT,
                config='--psm 6'
            )
            
            # Extract text and bounding boxes
            text_elements = []
            for i in range(len(ocr_data['text'])):
                if int(ocr_data['conf'][i]) > 30:  # Confidence threshold
                    text_elements.append({
                        'text': ocr_data['text'][i],
                        'confidence': int(ocr_data['conf'][i]) / 100.0,
                        'bbox': [
                            ocr_data['left'][i],
                            ocr_data['top'][i],
                            ocr_data['left'][i] + ocr_data['width'][i],
                            ocr_data['top'][i] + ocr_data['height'][i]
                        ]
                    })
            
            # Combine text elements into full text
            full_text = ' '.join([elem['text'] for elem in text_elements])
            
            return {
                'page_number': page_number,
                'full_text': full_text,
                'text_elements': text_elements,
                'confidence': sum([elem['confidence'] for elem in text_elements]) / len(text_elements) if text_elements else 0
            }
            
        except Exception as e:
            self.logger.error("OCR failed", page_number=page_number, error=str(e))
            return {
                'page_number': page_number,
                'full_text': '',
                'text_elements': [],
                'confidence': 0
            }
    
    async def _analyze_layout(self, images: List[Image.Image], ocr_results: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Analyze document layout using LayoutLMv3"""
        
        if not self.model or not self.processor:
            # Fallback to mock layout analysis
            return self._mock_layout_analysis(ocr_results)
        
        layout_results = []
        
        for i, (image, ocr_result) in enumerate(zip(images, ocr_results)):
            try:
                # Prepare inputs for LayoutLMv3
                inputs = self.processor(
                    image,
                    ocr_result['full_text'],
                    return_tensors="pt",
                    padding=True
                )
                
                # Move inputs to device
                inputs = {k: v.to(self.device) for k, v in inputs.items()}
                
                # Run inference
                with torch.no_grad():
                    outputs = self.model(**inputs)
                
                # Process outputs
                predictions = torch.nn.functional.softmax(outputs.logits, dim=-1)
                predicted_labels = torch.argmax(predictions, dim=-1)
                
                # Map predictions to layout elements
                layout_elements = self._process_layout_predictions(
                    ocr_result['text_elements'],
                    predicted_labels[0].cpu().numpy(),
                    predictions[0].cpu().numpy()
                )
                
                layout_results.append({
                    'page_number': i,
                    'layout_elements': layout_elements
                })
                
            except Exception as e:
                self.logger.error("Layout analysis failed", page_number=i, error=str(e))
                layout_results.append({
                    'page_number': i,
                    'layout_elements': []
                })
        
        return layout_results
    
    def _mock_layout_analysis(self, ocr_results: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Mock layout analysis for fallback"""
        
        layout_results = []
        
        for ocr_result in ocr_results:
            # Simple heuristic-based layout analysis
            layout_elements = []
            
            for element in ocr_result['text_elements']:
                text = element['text'].lower()
                bbox = element['bbox']
                
                # Classify elements based on text content
                if any(keyword in text for keyword in ['invoice', 'bill', 'receipt']):
                    element_type = 'title'
                elif any(keyword in text for keyword in ['amount', 'total', '$']):
                    element_type = 'amount'
                elif any(keyword in text for keyword in ['date', 'time']):
                    element_type = 'date'
                elif any(keyword in text for keyword in ['vendor', 'company', 'from']):
                    element_type = 'vendor'
                else:
                    element_type = 'text'
                
                layout_elements.append({
                    'text': element['text'],
                    'type': element_type,
                    'bbox': bbox,
                    'confidence': element['confidence']
                })
            
            layout_results.append({
                'page_number': ocr_result['page_number'],
                'layout_elements': layout_elements
            })
        
        return layout_results
    
    def _process_layout_predictions(
        self, 
        text_elements: List[Dict[str, Any]], 
        predicted_labels: List[int],
        predictions: List[List[float]]
    ) -> List[Dict[str, Any]]:
        """Process LayoutLMv3 predictions"""
        
        # Map label indices to element types
        label_map = {
            0: 'title',
            1: 'amount',
            2: 'date',
            3: 'vendor',
            4: 'text'
        }
        
        layout_elements = []
        
        for i, element in enumerate(text_elements):
            if i < len(predicted_labels):
                label = predicted_labels[i]
                confidence = predictions[i][label]
                
                layout_elements.append({
                    'text': element['text'],
                    'type': label_map.get(label, 'text'),
                    'bbox': element['bbox'],
                    'confidence': float(confidence)
                })
        
        return layout_elements
    
    async def _extract_structured_data(
        self,
        ocr_results: List[Dict[str, Any]],
        layout_results: List[Dict[str, Any]],
        schema_name: str
    ) -> Dict[str, Any]:
        """Extract structured data based on schema"""
        
        # Combine all text and layout information
        all_elements = []
        for layout_result in layout_results:
            all_elements.extend(layout_result['layout_elements'])
        
        # Extract data based on schema
        if schema_name == 'invoice':
            return self._extract_invoice_data(all_elements)
        elif schema_name == 'contract':
            return self._extract_contract_data(all_elements)
        elif schema_name == 'statement':
            return self._extract_statement_data(all_elements)
        else:
            return self._extract_generic_data(all_elements)
    
    def _extract_invoice_data(self, elements: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Extract invoice-specific data"""
        
        extracted = {
            'document_type': 'invoice',
            'vendor': '',
            'amount': 0.0,
            'date': '',
            'invoice_number': '',
            'line_items': []
        }
        
        for element in elements:
            text = element['text']
            element_type = element['type']
            
            if element_type == 'vendor' and not extracted['vendor']:
                extracted['vendor'] = text
            elif element_type == 'amount':
                # Extract numeric value
                import re
                amount_match = re.search(r'[\d,]+\.?\d*', text.replace('$', '').replace(',', ''))
                if amount_match:
                    extracted['amount'] = float(amount_match.group())
            elif element_type == 'date':
                extracted['date'] = text
            elif 'invoice' in text.lower() and 'number' in text.lower():
                # Extract invoice number
                import re
                number_match = re.search(r'[A-Z0-9-]+', text)
                if number_match:
                    extracted['invoice_number'] = number_match.group()
        
        return extracted
    
    def _extract_contract_data(self, elements: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Extract contract-specific data"""
        
        extracted = {
            'document_type': 'contract',
            'parties': [],
            'effective_date': '',
            'expiration_date': '',
            'terms': '',
            'amount': 0.0
        }
        
        # Simple extraction logic for contracts
        for element in elements:
            text = element['text']
            element_type = element['type']
            
            if element_type == 'date':
                if not extracted['effective_date']:
                    extracted['effective_date'] = text
                else:
                    extracted['expiration_date'] = text
            elif element_type == 'amount':
                import re
                amount_match = re.search(r'[\d,]+\.?\d*', text.replace('$', '').replace(',', ''))
                if amount_match:
                    extracted['amount'] = float(amount_match.group())
        
        return extracted
    
    def _extract_statement_data(self, elements: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Extract bank statement data"""
        
        extracted = {
            'document_type': 'statement',
            'account_number': '',
            'statement_date': '',
            'balance': 0.0,
            'transactions': []
        }
        
        for element in elements:
            text = element['text']
            element_type = element['type']
            
            if 'account' in text.lower():
                import re
                account_match = re.search(r'\d{4,}', text)
                if account_match:
                    extracted['account_number'] = account_match.group()
            elif element_type == 'date':
                extracted['statement_date'] = text
            elif element_type == 'amount':
                import re
                amount_match = re.search(r'[\d,]+\.?\d*', text.replace('$', '').replace(',', ''))
                if amount_match:
                    extracted['balance'] = float(amount_match.group())
        
        return extracted
    
    def _extract_generic_data(self, elements: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Extract generic document data"""
        
        extracted = {
            'document_type': 'generic',
            'text_content': ' '.join([elem['text'] for elem in elements]),
            'key_values': {}
        }
        
        # Extract key-value pairs
        for element in elements:
            if ':' in element['text']:
                parts = element['text'].split(':', 1)
                if len(parts) == 2:
                    key = parts[0].strip()
                    value = parts[1].strip()
                    extracted['key_values'][key] = value
        
        return extracted
    
    def _calculate_confidence_scores(self, extracted_data: Dict[str, Any]) -> Dict[str, float]:
        """Calculate confidence scores for extracted data"""
        
        confidence_scores = {}
        
        for key, value in extracted_data.items():
            if isinstance(value, str) and value:
                confidence_scores[key] = 0.8
            elif isinstance(value, (int, float)) and value > 0:
                confidence_scores[key] = 0.9
            elif isinstance(value, list) and value:
                confidence_scores[key] = 0.7
            else:
                confidence_scores[key] = 0.0
        
        # Calculate overall confidence
        if confidence_scores:
            confidence_scores['overall'] = sum(confidence_scores.values()) / len(confidence_scores)
        else:
            confidence_scores['overall'] = 0.0
        
        return confidence_scores
