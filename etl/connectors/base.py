"""
Base ETL Connector class
"""

from abc import ABC, abstractmethod
from typing import Dict, Any, List, Optional
import structlog
from datetime import datetime

from utils.logger import LoggerMixin

logger = structlog.get_logger()

class BaseConnector(LoggerMixin, ABC):
    """Base class for all ETL connectors"""
    
    def __init__(self):
        self.connection = None
        self.config = None
    
    @abstractmethod
    async def test_connection(self, config: Dict[str, Any]) -> bool:
        """Test connection to the data source"""
        pass
    
    @abstractmethod
    async def connect(self, config: Dict[str, Any]) -> bool:
        """Establish connection to the data source"""
        pass
    
    @abstractmethod
    async def disconnect(self) -> None:
        """Close connection to the data source"""
        pass
    
    @abstractmethod
    async def write_data(
        self, 
        data: List[Dict[str, Any]], 
        table_name: str,
        schema: Optional[Dict[str, Any]] = None
    ) -> bool:
        """Write data to the destination"""
        pass
    
    @abstractmethod
    async def read_data(
        self, 
        query: str, 
        params: Optional[Dict[str, Any]] = None
    ) -> List[Dict[str, Any]]:
        """Read data from the source"""
        pass
    
    @abstractmethod
    async def create_table(
        self, 
        table_name: str, 
        schema: Dict[str, Any]
    ) -> bool:
        """Create a table with the specified schema"""
        pass
    
    @abstractmethod
    async def table_exists(self, table_name: str) -> bool:
        """Check if a table exists"""
        pass
    
    @abstractmethod
    async def get_table_schema(self, table_name: str) -> Dict[str, Any]:
        """Get the schema of a table"""
        pass
    
    async def validate_config(self, config: Dict[str, Any]) -> Dict[str, Any]:
        """Validate connector configuration"""
        
        validation_result = {
            'is_valid': True,
            'errors': [],
            'warnings': []
        }
        
        # Check for required fields
        required_fields = self.get_required_config_fields()
        for field in required_fields:
            if field not in config:
                validation_result['errors'].append(f"Required field '{field}' is missing")
                validation_result['is_valid'] = False
        
        # Validate field types
        field_types = self.get_config_field_types()
        for field, expected_type in field_types.items():
            if field in config:
                if not isinstance(config[field], expected_type):
                    validation_result['errors'].append(
                        f"Field '{field}' must be of type {expected_type.__name__}"
                    )
                    validation_result['is_valid'] = False
        
        return validation_result
    
    @abstractmethod
    def get_required_config_fields(self) -> List[str]:
        """Get list of required configuration fields"""
        pass
    
    @abstractmethod
    def get_config_field_types(self) -> Dict[str, type]:
        """Get expected types for configuration fields"""
        pass
    
    def get_supported_formats(self) -> List[str]:
        """Get list of supported data formats"""
        return ['json', 'csv', 'parquet']
    
    async def get_connection_status(self) -> Dict[str, Any]:
        """Get current connection status"""
        
        return {
            'connected': self.connection is not None,
            'connector_type': self.__class__.__name__,
            'last_connected': getattr(self, 'last_connected', None),
            'config_valid': self.config is not None
        }
    
    async def execute_query(
        self, 
        query: str, 
        params: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """Execute a query and return results with metadata"""
        
        start_time = datetime.utcnow()
        
        try:
            results = await self.read_data(query, params)
            
            execution_time = (datetime.utcnow() - start_time).total_seconds()
            
            return {
                'success': True,
                'results': results,
                'row_count': len(results),
                'execution_time': execution_time,
                'query': query
            }
            
        except Exception as e:
            execution_time = (datetime.utcnow() - start_time).total_seconds()
            
            self.logger.error("Query execution failed", 
                             query=query,
                             error=str(e),
                             execution_time=execution_time)
            
            return {
                'success': False,
                'error': str(e),
                'execution_time': execution_time,
                'query': query
            }
    
    async def batch_write_data(
        self, 
        data: List[Dict[str, Any]], 
        table_name: str,
        batch_size: int = 1000,
        schema: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """Write data in batches"""
        
        total_rows = len(data)
        successful_rows = 0
        failed_rows = 0
        errors = []
        
        self.logger.info("Starting batch write", 
                        table_name=table_name,
                        total_rows=total_rows,
                        batch_size=batch_size)
        
        for i in range(0, total_rows, batch_size):
            batch = data[i:i + batch_size]
            
            try:
                success = await self.write_data(batch, table_name, schema)
                if success:
                    successful_rows += len(batch)
                else:
                    failed_rows += len(batch)
                    errors.append(f"Batch {i//batch_size + 1} failed")
                    
            except Exception as e:
                failed_rows += len(batch)
                errors.append(f"Batch {i//batch_size + 1} error: {str(e)}")
        
        self.logger.info("Batch write completed", 
                        successful_rows=successful_rows,
                        failed_rows=failed_rows,
                        error_count=len(errors))
        
        return {
            'success': failed_rows == 0,
            'total_rows': total_rows,
            'successful_rows': successful_rows,
            'failed_rows': failed_rows,
            'errors': errors
        }
