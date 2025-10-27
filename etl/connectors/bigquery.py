"""
Google BigQuery ETL Connector
"""

import asyncio
from typing import Dict, Any, List, Optional
import structlog
from google.cloud import bigquery
from google.oauth2 import service_account

from .base import BaseConnector

logger = structlog.get_logger()

class BigQueryConnector(BaseConnector):
    """Google BigQuery connector"""
    
    def __init__(self):
        super().__init__()
        self.client = None
        self.dataset_id = None
    
    async def test_connection(self, config: Dict[str, Any]) -> bool:
        """Test BigQuery connection"""
        
        self.logger.info("Testing BigQuery connection")
        
        try:
            # Validate config first
            validation = await self.validate_config(config)
            if not validation['is_valid']:
                self.logger.error("Invalid BigQuery configuration", errors=validation['errors'])
                return False
            
            # Test connection
            credentials = service_account.Credentials.from_service_account_info(
                config['credentials']
            )
            client = bigquery.Client(
                credentials=credentials,
                project=config['project_id']
            )
            
            # Test query
            query = "SELECT 1 as test"
            result = client.query(query).result()
            list(result)  # Execute query
            
            self.logger.info("BigQuery connection test successful")
            return True
            
        except Exception as e:
            self.logger.error("BigQuery connection test failed", error=str(e))
            return False
    
    async def connect(self, config: Dict[str, Any]) -> bool:
        """Connect to BigQuery"""
        
        self.logger.info("Connecting to BigQuery")
        
        try:
            credentials = service_account.Credentials.from_service_account_info(
                config['credentials']
            )
            
            self.client = bigquery.Client(
                credentials=credentials,
                project=config['project_id']
            )
            
            self.dataset_id = config.get('dataset')
            self.config = config
            self.last_connected = datetime.utcnow().isoformat()
            
            self.logger.info("BigQuery connection established")
            return True
            
        except Exception as e:
            self.logger.error("BigQuery connection failed", error=str(e))
            return False
    
    async def disconnect(self) -> None:
        """Disconnect from BigQuery"""
        
        self.client = None
        self.logger.info("Disconnected from BigQuery")
    
    async def write_data(
        self, 
        data: List[Dict[str, Any]], 
        table_name: str,
        schema: Optional[Dict[str, Any]] = None
    ) -> bool:
        """Write data to BigQuery table"""
        
        if not self.client:
            raise RuntimeError("Not connected to BigQuery")
        
        try:
            if not data:
                return True
            
            # Create table reference
            table_ref = self.client.dataset(self.dataset_id).table(table_name)
            
            # Create table if it doesn't exist
            if not await self.table_exists(table_name):
                if schema:
                    await self.create_table(table_name, schema)
                else:
                    # Create table with inferred schema
                    await self._create_table_from_data(table_name, data)
            
            # Convert data to BigQuery format
            rows_to_insert = []
            for row in data:
                # Convert None values to None (BigQuery handles this)
                clean_row = {k: v if v is not None else None for k, v in row.items()}
                rows_to_insert.append(clean_row)
            
            # Insert data
            errors = self.client.insert_rows_json(table_ref, rows_to_insert)
            
            if errors:
                self.logger.error("BigQuery insert errors", errors=errors)
                return False
            
            self.logger.info("Data written to BigQuery", 
                            table_name=table_name,
                            row_count=len(data))
            
            return True
            
        except Exception as e:
            self.logger.error("Failed to write data to BigQuery", 
                             table_name=table_name,
                             error=str(e))
            return False
    
    async def read_data(
        self, 
        query: str, 
        params: Optional[Dict[str, Any]] = None
    ) -> List[Dict[str, Any]]:
        """Read data from BigQuery"""
        
        if not self.client:
            raise RuntimeError("Not connected to BigQuery")
        
        try:
            # Execute query
            query_job = self.client.query(query)
            results = query_job.result()
            
            # Convert to list of dictionaries
            data = []
            for row in results:
                data.append(dict(row))
            
            self.logger.info("Data read from BigQuery", 
                            row_count=len(data))
            
            return data
            
        except Exception as e:
            self.logger.error("Failed to read data from BigQuery", 
                             query=query,
                             error=str(e))
            raise
    
    async def create_table(
        self, 
        table_name: str, 
        schema: Dict[str, Any]
    ) -> bool:
        """Create table in BigQuery"""
        
        if not self.client:
            raise RuntimeError("Not connected to BigQuery")
        
        try:
            # Create table reference
            table_ref = self.client.dataset(self.dataset_id).table(table_name)
            
            # Build schema
            bq_schema = []
            for field_name, field_config in schema.get('fields', {}).items():
                field_type = self._map_field_type(field_config.get('type', 'string'))
                mode = "REQUIRED" if field_config.get('required', False) else "NULLABLE"
                
                bq_schema.append(
                    bigquery.SchemaField(field_name, field_type, mode=mode)
                )
            
            # Create table
            table = bigquery.Table(table_ref, schema=bq_schema)
            table = self.client.create_table(table)
            
            self.logger.info("Table created in BigQuery", table_name=table_name)
            return True
            
        except Exception as e:
            self.logger.error("Failed to create table in BigQuery", 
                             table_name=table_name,
                             error=str(e))
            return False
    
    async def table_exists(self, table_name: str) -> bool:
        """Check if table exists in BigQuery"""
        
        if not self.client:
            return False
        
        try:
            table_ref = self.client.dataset(self.dataset_id).table(table_name)
            table = self.client.get_table(table_ref)
            return table is not None
            
        except Exception as e:
            # Table doesn't exist if we get an exception
            return False
    
    async def get_table_schema(self, table_name: str) -> Dict[str, Any]:
        """Get table schema from BigQuery"""
        
        if not self.client:
            raise RuntimeError("Not connected to BigQuery")
        
        try:
            table_ref = self.client.dataset(self.dataset_id).table(table_name)
            table = self.client.get_table(table_ref)
            
            schema = {
                'table_name': table_name,
                'fields': {}
            }
            
            for field in table.schema:
                schema['fields'][field.name] = {
                    'type': self._reverse_map_field_type(field.field_type),
                    'required': field.mode == 'REQUIRED',
                    'bigquery_type': field.field_type
                }
            
            return schema
            
        except Exception as e:
            self.logger.error("Failed to get table schema", 
                             table_name=table_name,
                             error=str(e))
            return {}
    
    def get_required_config_fields(self) -> List[str]:
        """Get required BigQuery configuration fields"""
        return ['project_id', 'credentials']
    
    def get_config_field_types(self) -> Dict[str, type]:
        """Get expected types for BigQuery configuration fields"""
        return {
            'project_id': str,
            'credentials': dict,
            'dataset': str
        }
    
    def _map_field_type(self, field_type: str) -> str:
        """Map generic field type to BigQuery type"""
        
        type_mapping = {
            'string': 'STRING',
            'text': 'STRING',
            'number': 'NUMERIC',
            'integer': 'INTEGER',
            'float': 'FLOAT',
            'boolean': 'BOOLEAN',
            'date': 'DATE',
            'datetime': 'TIMESTAMP',
            'json': 'JSON'
        }
        
        return type_mapping.get(field_type, 'STRING')
    
    def _reverse_map_field_type(self, bigquery_type: str) -> str:
        """Map BigQuery type back to generic field type"""
        
        reverse_mapping = {
            'STRING': 'string',
            'NUMERIC': 'number',
            'INTEGER': 'integer',
            'FLOAT': 'float',
            'BOOLEAN': 'boolean',
            'DATE': 'date',
            'TIMESTAMP': 'datetime',
            'JSON': 'json'
        }
        
        return reverse_mapping.get(bigquery_type, 'string')
    
    async def _create_table_from_data(self, table_name: str, data: List[Dict[str, Any]]) -> bool:
        """Create table with schema inferred from data"""
        
        if not data:
            return False
        
        # Infer schema from first row
        first_row = data[0]
        schema = {
            'fields': {}
        }
        
        for field_name, value in first_row.items():
            if isinstance(value, str):
                field_type = 'string'
            elif isinstance(value, int):
                field_type = 'integer'
            elif isinstance(value, float):
                field_type = 'float'
            elif isinstance(value, bool):
                field_type = 'boolean'
            elif isinstance(value, dict):
                field_type = 'json'
            else:
                field_type = 'string'
            
            schema['fields'][field_name] = {
                'type': field_type,
                'required': False
            }
        
        return await self.create_table(table_name, schema)
