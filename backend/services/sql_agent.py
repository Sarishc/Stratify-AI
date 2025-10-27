"""
SQL Agent service for natural language queries
"""

import asyncio
import time
from typing import Dict, Any, List
import structlog
from datetime import datetime

from utils.logger import LoggerMixin
from ml.qa_agent import QAAgent

logger = structlog.get_logger()

class SQLAgent(LoggerMixin):
    """Service for natural language to SQL translation"""
    
    def __init__(self):
        self.qa_agent = QAAgent()
    
    async def process_query(
        self,
        query: str,
        user_id: int,
        context: Dict[str, Any] = None,
        db=None
    ) -> Dict[str, Any]:
        """Process a natural language query and return results"""
        
        self.logger.info("Processing natural language query", 
                        user_id=user_id,
                        query=query)
        
        start_time = time.time()
        
        try:
            # Step 1: Analyze the query intent
            intent = await self._analyze_query_intent(query)
            
            # Step 2: Generate SQL query
            sql_query = await self._generate_sql_query(query, intent, user_id, context)
            
            # Step 3: Execute SQL query
            results = await self._execute_sql_query(sql_query, db)
            
            # Step 4: Format results
            formatted_results = self._format_results(results, intent)
            
            execution_time = time.time() - start_time
            
            result = {
                'sql_query': sql_query,
                'results': formatted_results,
                'execution_time': round(execution_time, 3),
                'row_count': len(formatted_results),
                'confidence': intent.get('confidence', 0.8)
            }
            
            self.logger.info("Query processed successfully", 
                            user_id=user_id,
                            execution_time=execution_time,
                            row_count=len(formatted_results))
            
            return result
            
        except Exception as e:
            self.logger.error("Query processing failed", 
                             user_id=user_id,
                             error=str(e))
            raise
    
    async def _analyze_query_intent(self, query: str) -> Dict[str, Any]:
        """Analyze the intent of the natural language query"""
        
        # This would use an LLM to analyze query intent
        # For now, return mock analysis
        intent_mapping = {
            'show': 'SELECT',
            'find': 'SELECT',
            'get': 'SELECT',
            'list': 'SELECT',
            'count': 'COUNT',
            'sum': 'SUM',
            'average': 'AVG',
            'total': 'SUM'
        }
        
        query_lower = query.lower()
        intent_type = 'SELECT'
        
        for keyword, sql_type in intent_mapping.items():
            if keyword in query_lower:
                intent_type = sql_type
                break
        
        return {
            'type': intent_type,
            'confidence': 0.85,
            'entities': self._extract_entities(query),
            'filters': self._extract_filters(query)
        }
    
    def _extract_entities(self, query: str) -> List[str]:
        """Extract entities from the query"""
        # Simple entity extraction
        entities = []
        query_lower = query.lower()
        
        if 'invoice' in query_lower:
            entities.append('invoice')
        if 'contract' in query_lower:
            entities.append('contract')
        if 'statement' in query_lower:
            entities.append('statement')
        if 'amount' in query_lower or 'revenue' in query_lower:
            entities.append('amount')
        if 'date' in query_lower or 'month' in query_lower or 'year' in query_lower:
            entities.append('date')
        
        return entities
    
    def _extract_filters(self, query: str) -> Dict[str, Any]:
        """Extract filters from the query"""
        filters = {}
        query_lower = query.lower()
        
        # Amount filters
        if 'over' in query_lower and '$' in query:
            # Extract amount after "over"
            import re
            amount_match = re.search(r'over\s*\$?([0-9,]+)', query_lower)
            if amount_match:
                filters['amount_min'] = float(amount_match.group(1).replace(',', ''))
        
        if 'under' in query_lower and '$' in query:
            amount_match = re.search(r'under\s*\$?([0-9,]+)', query_lower)
            if amount_match:
                filters['amount_max'] = float(amount_match.group(1).replace(',', ''))
        
        # Date filters
        if 'last month' in query_lower:
            filters['date_range'] = 'last_month'
        elif 'this month' in query_lower:
            filters['date_range'] = 'this_month'
        elif 'last year' in query_lower:
            filters['date_range'] = 'last_year'
        elif 'q3' in query_lower or 'q4' in query_lower:
            filters['quarter'] = query_lower.split()[-1].upper()
        
        return filters
    
    async def _generate_sql_query(
        self, 
        query: str, 
        intent: Dict[str, Any], 
        user_id: int,
        context: Dict[str, Any] = None
    ) -> str:
        """Generate SQL query from natural language"""
        
        # This would use an LLM to generate SQL
        # For now, return mock SQL based on intent
        base_query = "SELECT * FROM extractions WHERE user_id = %s"
        params = [user_id]
        
        # Add filters based on intent
        filters = intent.get('filters', {})
        
        if 'amount_min' in filters:
            base_query += " AND extracted_data->>'amount'::numeric > %s"
            params.append(filters['amount_min'])
        
        if 'amount_max' in filters:
            base_query += " AND extracted_data->>'amount'::numeric < %s"
            params.append(filters['amount_max'])
        
        if 'date_range' in filters:
            if filters['date_range'] == 'last_month':
                base_query += " AND created_at >= NOW() - INTERVAL '1 month'"
            elif filters['date_range'] == 'this_month':
                base_query += " AND created_at >= DATE_TRUNC('month', NOW())"
        
        # Add ordering
        if intent['type'] == 'COUNT':
            base_query = base_query.replace('SELECT *', 'SELECT COUNT(*)')
        elif 'amount' in intent.get('entities', []):
            base_query += " ORDER BY (extracted_data->>'amount')::numeric DESC"
        
        # Add limit
        if intent['type'] == 'SELECT':
            base_query += " LIMIT 100"
        
        return base_query
    
    async def _execute_sql_query(self, sql_query: str, db) -> List[Dict[str, Any]]:
        """Execute SQL query and return results"""
        
        # This would execute the actual SQL query
        # For now, return mock results
        mock_results = [
            {
                'id': 1,
                'document_id': 101,
                'extracted_data': {
                    'vendor': 'ABC Company',
                    'amount': 1234.56,
                    'date': '2024-01-01',
                    'invoice_number': 'INV-001'
                },
                'confidence_score': 0.92,
                'created_at': '2024-01-01T10:00:00Z'
            },
            {
                'id': 2,
                'document_id': 102,
                'extracted_data': {
                    'vendor': 'XYZ Corp',
                    'amount': 5678.90,
                    'date': '2024-01-02',
                    'invoice_number': 'INV-002'
                },
                'confidence_score': 0.88,
                'created_at': '2024-01-02T11:00:00Z'
            }
        ]
        
        return mock_results
    
    def _format_results(self, results: List[Dict[str, Any]], intent: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Format query results for display"""
        
        if intent['type'] == 'COUNT':
            return [{'count': len(results)}]
        
        formatted_results = []
        for result in results:
            formatted_result = {
                'id': result['id'],
                'document_id': result['document_id'],
                'confidence_score': result['confidence_score'],
                'created_at': result['created_at']
            }
            
            # Flatten extracted data
            if 'extracted_data' in result:
                formatted_result.update(result['extracted_data'])
            
            formatted_results.append(formatted_result)
        
        return formatted_results
    
    async def get_query_suggestions(self, user_id: int) -> List[str]:
        """Get query suggestions based on user's data"""
        
        suggestions = [
            "Show me all invoices from last month",
            "What's the total revenue for Q3?",
            "Find invoices over $10,000",
            "Show me contracts expiring this year",
            "What are the top 10 vendors by amount?",
            "Show me all failed extractions",
            "What's the average processing time?",
            "Find documents with low confidence scores"
        ]
        
        return suggestions
