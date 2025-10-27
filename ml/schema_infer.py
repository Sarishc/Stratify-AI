"""
Schema inference using few-shot learning
"""

import asyncio
from typing import Dict, Any, List, Tuple
import structlog
import json
from datetime import datetime

from utils.logger import LoggerMixin

logger = structlog.get_logger()

class SchemaInferencer(LoggerMixin):
    """Schema inference using few-shot learning"""
    
    def __init__(self):
        self.schema_templates = self._load_schema_templates()
        self.few_shot_examples = self._load_few_shot_examples()
    
    def _load_schema_templates(self) -> Dict[str, Dict[str, Any]]:
        """Load predefined schema templates"""
        
        return {
            'invoice': {
                'name': 'Invoice',
                'description': 'Extract data from invoices',
                'fields': {
                    'vendor': {
                        'type': 'string',
                        'description': 'Vendor or company name',
                        'required': True,
                        'examples': ['ABC Company', 'XYZ Corp', 'Acme Inc']
                    },
                    'amount': {
                        'type': 'number',
                        'description': 'Total invoice amount',
                        'required': True,
                        'examples': [1234.56, 5678.90, 999.99]
                    },
                    'date': {
                        'type': 'string',
                        'description': 'Invoice date',
                        'required': True,
                        'examples': ['2024-01-01', '01/01/2024', 'January 1, 2024']
                    },
                    'invoice_number': {
                        'type': 'string',
                        'description': 'Invoice number or ID',
                        'required': False,
                        'examples': ['INV-001', '12345', '2024-001']
                    },
                    'line_items': {
                        'type': 'array',
                        'description': 'List of line items',
                        'required': False,
                        'item_type': 'object',
                        'item_fields': {
                            'description': {'type': 'string'},
                            'quantity': {'type': 'number'},
                            'unit_price': {'type': 'number'},
                            'total': {'type': 'number'}
                        }
                    }
                }
            },
            'contract': {
                'name': 'Contract',
                'description': 'Extract data from contracts',
                'fields': {
                    'parties': {
                        'type': 'array',
                        'description': 'Contracting parties',
                        'required': True,
                        'examples': [['Company A', 'Company B']]
                    },
                    'effective_date': {
                        'type': 'string',
                        'description': 'Contract effective date',
                        'required': True,
                        'examples': ['2024-01-01', 'January 1, 2024']
                    },
                    'expiration_date': {
                        'type': 'string',
                        'description': 'Contract expiration date',
                        'required': False,
                        'examples': ['2024-12-31', 'December 31, 2024']
                    },
                    'amount': {
                        'type': 'number',
                        'description': 'Contract value',
                        'required': False,
                        'examples': [50000.00, 100000.00]
                    },
                    'terms': {
                        'type': 'string',
                        'description': 'Key contract terms',
                        'required': False,
                        'examples': ['Payment due in 30 days', 'Annual renewal']
                    }
                }
            },
            'statement': {
                'name': 'Bank Statement',
                'description': 'Extract data from bank statements',
                'fields': {
                    'account_number': {
                        'type': 'string',
                        'description': 'Bank account number',
                        'required': True,
                        'examples': ['1234567890', '****1234']
                    },
                    'statement_date': {
                        'type': 'string',
                        'description': 'Statement date',
                        'required': True,
                        'examples': ['2024-01-31', 'January 31, 2024']
                    },
                    'balance': {
                        'type': 'number',
                        'description': 'Account balance',
                        'required': True,
                        'examples': [1234.56, 5678.90]
                    },
                    'transactions': {
                        'type': 'array',
                        'description': 'List of transactions',
                        'required': False,
                        'item_type': 'object',
                        'item_fields': {
                            'date': {'type': 'string'},
                            'description': {'type': 'string'},
                            'amount': {'type': 'number'},
                            'type': {'type': 'string', 'enum': ['debit', 'credit']}
                        }
                    }
                }
            }
        }
    
    def _load_few_shot_examples(self) -> Dict[str, List[Dict[str, Any]]]:
        """Load few-shot learning examples"""
        
        return {
            'invoice': [
                {
                    'input_text': 'INVOICE\nABC Company\nAmount: $1,234.56\nDate: 2024-01-01\nInvoice #: INV-001',
                    'extracted_data': {
                        'vendor': 'ABC Company',
                        'amount': 1234.56,
                        'date': '2024-01-01',
                        'invoice_number': 'INV-001'
                    }
                },
                {
                    'input_text': 'Bill from XYZ Corp\nTotal: $5,678.90\nDate: January 15, 2024',
                    'extracted_data': {
                        'vendor': 'XYZ Corp',
                        'amount': 5678.90,
                        'date': 'January 15, 2024',
                        'invoice_number': ''
                    }
                }
            ],
            'contract': [
                {
                    'input_text': 'Contract between Company A and Company B\nEffective Date: 2024-01-01\nValue: $50,000',
                    'extracted_data': {
                        'parties': ['Company A', 'Company B'],
                        'effective_date': '2024-01-01',
                        'amount': 50000.0
                    }
                }
            ],
            'statement': [
                {
                    'input_text': 'Bank Statement\nAccount: ****1234\nStatement Date: 2024-01-31\nBalance: $1,234.56',
                    'extracted_data': {
                        'account_number': '****1234',
                        'statement_date': '2024-01-31',
                        'balance': 1234.56
                    }
                }
            ]
        }
    
    async def infer_schema(
        self,
        document_text: str,
        document_type: str = None
    ) -> Dict[str, Any]:
        """Infer schema from document text"""
        
        self.logger.info("Inferring schema", 
                        document_type=document_type,
                        text_length=len(document_text))
        
        try:
            # If document type is specified, use that schema
            if document_type and document_type in self.schema_templates:
                return self.schema_templates[document_type]
            
            # Otherwise, infer the document type first
            inferred_type = await self._infer_document_type(document_text)
            
            if inferred_type in self.schema_templates:
                return self.schema_templates[inferred_type]
            else:
                # Return a generic schema
                return self._create_generic_schema(document_text)
                
        except Exception as e:
            self.logger.error("Schema inference failed", error=str(e))
            return self._create_generic_schema(document_text)
    
    async def _infer_document_type(self, document_text: str) -> str:
        """Infer document type from text content"""
        
        text_lower = document_text.lower()
        
        # Simple keyword-based classification
        if any(keyword in text_lower for keyword in ['invoice', 'bill', 'receipt', 'payment']):
            return 'invoice'
        elif any(keyword in text_lower for keyword in ['contract', 'agreement', 'terms', 'parties']):
            return 'contract'
        elif any(keyword in text_lower for keyword in ['statement', 'account', 'balance', 'transaction']):
            return 'statement'
        else:
            return 'generic'
    
    def _create_generic_schema(self, document_text: str) -> Dict[str, Any]:
        """Create a generic schema for unknown document types"""
        
        return {
            'name': 'Generic Document',
            'description': 'Generic document extraction',
            'fields': {
                'text_content': {
                    'type': 'string',
                    'description': 'Full document text',
                    'required': True
                },
                'key_values': {
                    'type': 'object',
                    'description': 'Key-value pairs found in document',
                    'required': False
                },
                'entities': {
                    'type': 'array',
                    'description': 'Named entities found in document',
                    'required': False,
                    'item_type': 'string'
                }
            }
        }
    
    async def extract_with_schema(
        self,
        document_text: str,
        schema: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Extract data using a specific schema"""
        
        self.logger.info("Extracting data with schema", 
                        schema_name=schema.get('name', 'unknown'))
        
        try:
            extracted_data = {}
            schema_fields = schema.get('fields', {})
            
            for field_name, field_config in schema_fields.items():
                field_value = await self._extract_field_value(
                    document_text, field_name, field_config
                )
                extracted_data[field_name] = field_value
            
            return extracted_data
            
        except Exception as e:
            self.logger.error("Schema-based extraction failed", error=str(e))
            return {}
    
    async def _extract_field_value(
        self,
        document_text: str,
        field_name: str,
        field_config: Dict[str, Any]
    ) -> Any:
        """Extract value for a specific field"""
        
        field_type = field_config.get('type', 'string')
        examples = field_config.get('examples', [])
        
        if field_type == 'string':
            return await self._extract_string_field(document_text, field_name, examples)
        elif field_type == 'number':
            return await self._extract_number_field(document_text, field_name, examples)
        elif field_type == 'array':
            return await self._extract_array_field(document_text, field_name, field_config)
        elif field_type == 'object':
            return await self._extract_object_field(document_text, field_name, field_config)
        else:
            return None
    
    async def _extract_string_field(
        self,
        document_text: str,
        field_name: str,
        examples: List[str]
    ) -> str:
        """Extract string field value"""
        
        # Simple pattern matching based on field name and examples
        text_lower = document_text.lower()
        field_lower = field_name.lower()
        
        # Look for field name followed by colon or equals
        patterns = [
            f"{field_lower}:",
            f"{field_lower}=",
            f"{field_lower} is",
            f"{field_lower} -"
        ]
        
        for pattern in patterns:
            if pattern in text_lower:
                # Extract value after pattern
                start_idx = text_lower.find(pattern) + len(pattern)
                line_end = document_text.find('\n', start_idx)
                if line_end == -1:
                    line_end = len(document_text)
                
                value = document_text[start_idx:line_end].strip()
                if value:
                    return value
        
        # If no pattern found, try to match examples
        for example in examples:
            if example.lower() in text_lower:
                return example
        
        return ""
    
    async def _extract_number_field(
        self,
        document_text: str,
        field_name: str,
        examples: List[float]
    ) -> float:
        """Extract number field value"""
        
        import re
        
        # Look for currency amounts
        currency_patterns = [
            r'\$[\d,]+\.?\d*',
            r'[\d,]+\.?\d*\s*dollars?',
            r'amount[:\s]*\$?([\d,]+\.?\d*)',
            r'total[:\s]*\$?([\d,]+\.?\d*)'
        ]
        
        for pattern in currency_patterns:
            matches = re.findall(pattern, document_text, re.IGNORECASE)
            if matches:
                # Extract the first match
                value_str = matches[0] if isinstance(matches[0], str) else matches[0]
                value_str = value_str.replace('$', '').replace(',', '')
                try:
                    return float(value_str)
                except ValueError:
                    continue
        
        # Look for general number patterns
        number_patterns = [
            r'[\d,]+\.?\d*',
            r'\d+\.\d+'
        ]
        
        for pattern in number_patterns:
            matches = re.findall(pattern, document_text)
            if matches:
                try:
                    return float(matches[0].replace(',', ''))
                except ValueError:
                    continue
        
        return 0.0
    
    async def _extract_array_field(
        self,
        document_text: str,
        field_name: str,
        field_config: Dict[str, Any]
    ) -> List[Any]:
        """Extract array field value"""
        
        # For now, return empty array
        # In a real implementation, this would parse structured data
        return []
    
    async def _extract_object_field(
        self,
        document_text: str,
        field_name: str,
        field_config: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Extract object field value"""
        
        # For now, return empty object
        # In a real implementation, this would parse structured data
        return {}
    
    async def learn_from_feedback(
        self,
        document_text: str,
        extracted_data: Dict[str, Any],
        corrected_data: Dict[str, Any],
        schema_name: str
    ) -> None:
        """Learn from user feedback to improve extraction"""
        
        self.logger.info("Learning from feedback", 
                        schema_name=schema_name,
                        corrections_count=len(corrected_data))
        
        # This would typically update the model or add to training data
        # For now, just log the feedback
        feedback = {
            'timestamp': datetime.utcnow().isoformat(),
            'schema_name': schema_name,
            'original_extraction': extracted_data,
            'corrected_data': corrected_data,
            'document_text': document_text[:1000]  # Truncate for storage
        }
        
        # In a real implementation, this would be stored in a database
        # and used to retrain the model
        self.logger.info("Feedback recorded", feedback=feedback)
    
    def get_schema_templates(self) -> Dict[str, Dict[str, Any]]:
        """Get all available schema templates"""
        return self.schema_templates
    
    def get_schema_by_name(self, schema_name: str) -> Dict[str, Any]:
        """Get schema template by name"""
        return self.schema_templates.get(schema_name, {})
    
    def create_custom_schema(
        self,
        name: str,
        description: str,
        fields: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Create a custom schema template"""
        
        custom_schema = {
            'name': name,
            'description': description,
            'fields': fields,
            'custom': True
        }
        
        self.schema_templates[name.lower()] = custom_schema
        
        self.logger.info("Custom schema created", 
                        schema_name=name,
                        field_count=len(fields))
        
        return custom_schema
