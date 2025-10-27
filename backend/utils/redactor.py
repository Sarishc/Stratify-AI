"""
PII redaction utilities
"""

import re
from typing import Dict, List, Any
import structlog

logger = structlog.get_logger()

class PIIRedactor:
    """PII redaction utility"""
    
    # Common PII patterns
    PATTERNS = {
        'ssn': r'\b\d{3}-?\d{2}-?\d{4}\b',
        'credit_card': r'\b\d{4}[-\s]?\d{4}[-\s]?\d{4}[-\s]?\d{4}\b',
        'phone': r'\b(?:\+?1[-.\s]?)?\(?([0-9]{3})\)?[-.\s]?([0-9]{3})[-.\s]?([0-9]{4})\b',
        'email': r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b',
        'bank_account': r'\b\d{8,17}\b',
        'routing_number': r'\b\d{9}\b',
        'ein': r'\b\d{2}-?\d{7}\b',
        'address': r'\b\d+\s+[A-Za-z0-9\s,.-]+(?:Street|St|Avenue|Ave|Road|Rd|Boulevard|Blvd|Lane|Ln|Drive|Dr|Court|Ct|Place|Pl)\b',
    }
    
    def __init__(self, enable_redaction: bool = True):
        self.enable_redaction = enable_redaction
        self.compiled_patterns = {
            key: re.compile(pattern, re.IGNORECASE) 
            for key, pattern in self.PATTERNS.items()
        }
    
    def redact_text(self, text: str) -> Dict[str, Any]:
        """Redact PII from text and return redacted text with metadata"""
        if not self.enable_redaction:
            return {
                'redacted_text': text,
                'redacted_items': [],
                'redaction_count': 0
            }
        
        redacted_text = text
        redacted_items = []
        redaction_count = 0
        
        for pii_type, pattern in self.compiled_patterns.items():
            matches = pattern.findall(text)
            for match in matches:
                if isinstance(match, tuple):
                    match = ''.join(match)
                
                # Create redaction placeholder
                if pii_type == 'ssn':
                    placeholder = 'XXX-XX-XXXX'
                elif pii_type == 'credit_card':
                    placeholder = 'XXXX-XXXX-XXXX-XXXX'
                elif pii_type == 'phone':
                    placeholder = '(XXX) XXX-XXXX'
                elif pii_type == 'email':
                    placeholder = 'xxx@xxx.xxx'
                elif pii_type == 'bank_account':
                    placeholder = 'XXXXXXXX'
                elif pii_type == 'routing_number':
                    placeholder = 'XXXXXXXXX'
                elif pii_type == 'ein':
                    placeholder = 'XX-XXXXXXX'
                elif pii_type == 'address':
                    placeholder = 'XXX [REDACTED ADDRESS]'
                else:
                    placeholder = '[REDACTED]'
                
                # Replace in text
                redacted_text = redacted_text.replace(match, placeholder)
                redacted_items.append({
                    'type': pii_type,
                    'original': match,
                    'placeholder': placeholder
                })
                redaction_count += 1
        
        logger.info("PII redaction completed", 
                   redaction_count=redaction_count,
                   pii_types=[item['type'] for item in redacted_items])
        
        return {
            'redacted_text': redacted_text,
            'redacted_items': redacted_items,
            'redaction_count': redaction_count
        }
    
    def redact_json(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """Redact PII from JSON data"""
        if not self.enable_redaction:
            return data
        
        redacted_data = {}
        redacted_items = []
        
        for key, value in data.items():
            if isinstance(value, str):
                result = self.redact_text(value)
                redacted_data[key] = result['redacted_text']
                redacted_items.extend(result['redacted_items'])
            elif isinstance(value, dict):
                redacted_data[key] = self.redact_json(value)
            elif isinstance(value, list):
                redacted_data[key] = [
                    self.redact_json(item) if isinstance(item, dict) 
                    else self.redact_text(item)['redacted_text'] if isinstance(item, str)
                    else item
                    for item in value
                ]
            else:
                redacted_data[key] = value
        
        return redacted_data
    
    def is_pii_present(self, text: str) -> bool:
        """Check if PII is present in text"""
        for pattern in self.compiled_patterns.values():
            if pattern.search(text):
                return True
        return False

# Global redactor instance
pii_redactor = PIIRedactor()

def redact_document_data(data: Dict[str, Any], enable_redaction: bool = True) -> Dict[str, Any]:
    """Redact PII from document data"""
    if not enable_redaction:
        return data
    
    redactor = PIIRedactor(enable_redaction=enable_redaction)
    return redactor.redact_json(data)

def check_pii_compliance(data: Dict[str, Any]) -> Dict[str, Any]:
    """Check PII compliance status"""
    redactor = PIIRedactor()
    
    # Check for PII in string values
    pii_found = []
    for key, value in data.items():
        if isinstance(value, str) and redactor.is_pii_present(value):
            pii_found.append(key)
        elif isinstance(value, dict):
            sub_pii = check_pii_compliance(value)
            if sub_pii['pii_found']:
                pii_found.append(f"{key}.{'.'.join(sub_pii['pii_fields'])}")
    
    return {
        'is_compliant': len(pii_found) == 0,
        'pii_found': len(pii_found) > 0,
        'pii_fields': pii_found
    }
