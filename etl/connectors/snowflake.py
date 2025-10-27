"""
Snowflake ETL Connector
"""

import asyncio
from typing import Dict, Any, List, Optional
import structlog
import snowflake.connector
from snowflake.connector import DictCursor

from .base import BaseConnector

logger = structlog.get_logger()

class SnowflakeConnector(BaseConnector):
    """Snowflake data warehouse connector"""
    
    def __init__(self):
        super().__init__()
        self.connection = None
        self.cursor = None
    
    async def test_connection(self, config: Dict[str, Any]) -> bool:
        """Test Snowflake connection"""
        
        self.logger.info("Testing Snowflake connection")
        
        try:
            # Validate config first
            validation = await self.validate_config(config)
            if not validation['is_valid']:
                self.logger.error("Invalid Snowflake configuration", errors=validation['errors'])
                return False
            
            # Test connection
            conn = snowflake.connector.connect(
                user=config['username'],
                password=config['password'],
                account=config['account'],
                warehouse=config.get('warehouse'),
                database=config.get('database'),
                schema=config.get('schema')
            )
            
            # Test query
            cursor = conn.cursor()
            cursor.execute("SELECT 1")
            result = cursor.fetchone()
            
            cursor.close()
            conn.close()
            
            self.logger.info("Snowflake connection test successful")
            return True
            
        except Exception as e:
            self.logger.error("Snowflake connection test failed", error=str(e))
            return False
    
    async def connect(self, config: Dict[str, Any]) -> bool:
        """Connect to Snowflake"""
        
        self.logger.info("Connecting to Snowflake")
        
        try:
            self.connection = snowflake.connector.connect(
                user=config['username'],
                password=config['password'],
                account=config['account'],
                warehouse=config.get('warehouse'),
                database=config.get('database'),
                schema=config.get('schema')
            )
            
            self.cursor = self.connection.cursor(DictCursor)
            self.config = config
            self.last_connected = datetime.utcnow().isoformat()
            
            self.logger.info("Snowflake connection established")
            return True
            
        except Exception as e:
            self.logger.error("Snowflake connection failed", error=str(e))
            return False
    
    async def disconnect(self) -> None:
        """Disconnect from Snowflake"""
        
        if self.cursor:
            self.cursor.close()
            self.cursor = None
        
        if self.connection:
            self.connection.close()
            self.connection = None
        
        self.logger.info("Disconnected from Snowflake")
    
    async def write_data(
        self, 
        data: List[Dict[str, Any]], 
        table_name: str,
        schema: Optional[Dict[str, Any]] = None
    ) -> bool:
        """Write data to Snowflake table"""
        
        if not self.connection:
            raise RuntimeError("Not connected to Snowflake")
        
        try:
            if not data:
                return True
            
            # Get column names from first row
            columns = list(data[0].keys())
            
            # Create table if it doesn't exist
            if not await self.table_exists(table_name):
                if schema:
                    await self.create_table(table_name, schema)
                else:
                    # Create table with inferred schema
                    await self._create_table_from_data(table_name, data)
            
            # Prepare INSERT statement
            placeholders = ', '.join(['%s'] * len(columns))
            insert_sql = f"INSERT INTO {table_name} ({', '.join(columns)}) VALUES ({placeholders})"
            
            # Execute batch insert
            rows_to_insert = []
            for row in data:
                values = [row.get(col) for col in columns]
                rows_to_insert.append(values)
            
            self.cursor.executemany(insert_sql, rows_to_insert)
            self.connection.commit()
            
            self.logger.info("Data written to Snowflake", 
                            table_name=table_name,
                            row_count=len(data))
            
            return True
            
        except Exception as e:
            self.logger.error("Failed to write data to Snowflake", 
                             table_name=table_name,
                             error=str(e))
            return False
    
    async def read_data(
        self, 
        query: str, 
        params: Optional[Dict[str, Any]] = None
    ) -> List[Dict[str, Any]]:
        """Read data from Snowflake"""
        
        if not self.connection:
            raise RuntimeError("Not connected to Snowflake")
        
        try:
            if params:
                # Replace named parameters
                for key, value in params.items():
                    query = query.replace(f':{key}', str(value))
            
            self.cursor.execute(query)
            results = self.cursor.fetchall()
            
            # Convert to list of dictionaries
            data = [dict(row) for row in results]
            
            self.logger.info("Data read from Snowflake", 
                            row_count=len(data))
            
            return data
            
        except Exception as e:
            self.logger.error("Failed to read data from Snowflake", 
                             query=query,
                             error=str(e))
            raise
    
    async def create_table(
        self, 
        table_name: str, 
        schema: Dict[str, Any]
    ) -> bool:
        """Create table in Snowflake"""
        
        if not self.connection:
            raise RuntimeError("Not connected to Snowflake")
        
        try:
            # Build CREATE TABLE statement
            columns = []
            for field_name, field_config in schema.get('fields', {}).items():
                field_type = self._map_field_type(field_config.get('type', 'string'))
                nullable = "NULL" if not field_config.get('required', False) else "NOT NULL"
                columns.append(f"{field_name} {field_type} {nullable}")
            
            create_sql = f"CREATE TABLE IF NOT EXISTS {table_name} ({', '.join(columns)})"
            
            self.cursor.execute(create_sql)
            self.connection.commit()
            
            self.logger.info("Table created in Snowflake", table_name=table_name)
            return True
            
        except Exception as e:
            self.logger.error("Failed to create table in Snowflake", 
                             table_name=table_name,
                             error=str(e))
            return False
    
    async def table_exists(self, table_name: str) -> bool:
        """Check if table exists in Snowflake"""
        
        if not self.connection:
            return False
        
        try:
            query = """
                SELECT COUNT(*) as count 
                FROM INFORMATION_SCHEMA.TABLES 
                WHERE TABLE_NAME = %s
            """
            
            self.cursor.execute(query, (table_name,))
            result = self.cursor.fetchone()
            
            return result['COUNT'] > 0
            
        except Exception as e:
            self.logger.error("Failed to check table existence", 
                             table_name=table_name,
                             error=str(e))
            return False
    
    async def get_table_schema(self, table_name: str) -> Dict[str, Any]:
        """Get table schema from Snowflake"""
        
        if not self.connection:
            raise RuntimeError("Not connected to Snowflake")
        
        try:
            query = """
                SELECT COLUMN_NAME, DATA_TYPE, IS_NULLABLE
                FROM INFORMATION_SCHEMA.COLUMNS
                WHERE TABLE_NAME = %s
                ORDER BY ORDINAL_POSITION
            """
            
            self.cursor.execute(query, (table_name,))
            results = self.cursor.fetchall()
            
            schema = {
                'table_name': table_name,
                'fields': {}
            }
            
            for row in results:
                field_name = row['COLUMN_NAME']
                field_type = row['DATA_TYPE']
                is_nullable = row['IS_NULLABLE'] == 'YES'
                
                schema['fields'][field_name] = {
                    'type': self._reverse_map_field_type(field_type),
                    'required': not is_nullable,
                    'snowflake_type': field_type
                }
            
            return schema
            
        except Exception as e:
            self.logger.error("Failed to get table schema", 
                             table_name=table_name,
                             error=str(e))
            return {}
    
    def get_required_config_fields(self) -> List[str]:
        """Get required Snowflake configuration fields"""
        return ['username', 'password', 'account']
    
    def get_config_field_types(self) -> Dict[str, type]:
        """Get expected types for Snowflake configuration fields"""
        return {
            'username': str,
            'password': str,
            'account': str,
            'warehouse': str,
            'database': str,
            'schema': str
        }
    
    def _map_field_type(self, field_type: str) -> str:
        """Map generic field type to Snowflake type"""
        
        type_mapping = {
            'string': 'VARCHAR(255)',
            'text': 'TEXT',
            'number': 'NUMBER',
            'integer': 'INTEGER',
            'float': 'FLOAT',
            'boolean': 'BOOLEAN',
            'date': 'DATE',
            'datetime': 'TIMESTAMP',
            'json': 'VARIANT'
        }
        
        return type_mapping.get(field_type, 'VARCHAR(255)')
    
    def _reverse_map_field_type(self, snowflake_type: str) -> str:
        """Map Snowflake type back to generic field type"""
        
        reverse_mapping = {
            'VARCHAR': 'string',
            'TEXT': 'text',
            'NUMBER': 'number',
            'INTEGER': 'integer',
            'FLOAT': 'float',
            'BOOLEAN': 'boolean',
            'DATE': 'date',
            'TIMESTAMP': 'datetime',
            'VARIANT': 'json'
        }
        
        # Extract base type (before parentheses)
        base_type = snowflake_type.split('(')[0]
        return reverse_mapping.get(base_type, 'string')
    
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
