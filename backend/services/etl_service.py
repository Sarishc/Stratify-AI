"""
ETL Service for data connectors
"""

import asyncio
from typing import Dict, Any, List
import structlog
from datetime import datetime

from utils.logger import LoggerMixin
from etl.connectors import get_connector
from etl.etl_runner import ETLRunner

logger = structlog.get_logger()

class ETLService(LoggerMixin):
    """Service for ETL operations"""
    
    def __init__(self):
        self.etl_runner = ETLRunner()
    
    async def test_connection(
        self,
        connection_type: str,
        config: Dict[str, Any]
    ) -> bool:
        """Test ETL connection"""
        
        self.logger.info("Testing ETL connection", 
                        connection_type=connection_type)
        
        try:
            connector = get_connector(connection_type)
            is_valid = await connector.test_connection(config)
            
            self.logger.info("Connection test result", 
                            connection_type=connection_type,
                            is_valid=is_valid)
            
            return is_valid
            
        except Exception as e:
            self.logger.error("Connection test failed", 
                             connection_type=connection_type,
                             error=str(e))
            return False
    
    async def create_job(
        self,
        name: str,
        source_schema: str,
        destination: str,
        schedule: str = None,
        user_id: int = None
    ) -> int:
        """Create an ETL job"""
        
        self.logger.info("Creating ETL job", 
                        name=name,
                        destination=destination,
                        user_id=user_id)
        
        try:
            job_id = await self.etl_runner.create_job(
                name=name,
                source_schema=source_schema,
                destination=destination,
                schedule=schedule,
                user_id=user_id
            )
            
            self.logger.info("ETL job created", 
                            job_id=job_id,
                            name=name)
            
            return job_id
            
        except Exception as e:
            self.logger.error("ETL job creation failed", 
                             name=name,
                             error=str(e))
            raise
    
    async def run_job(self, job_id: int, user_id: int) -> Dict[str, Any]:
        """Run an ETL job"""
        
        self.logger.info("Running ETL job", 
                        job_id=job_id,
                        user_id=user_id)
        
        try:
            result = await self.etl_runner.run_job(job_id, user_id)
            
            self.logger.info("ETL job completed", 
                            job_id=job_id,
                            status=result['status'])
            
            return result
            
        except Exception as e:
            self.logger.error("ETL job run failed", 
                             job_id=job_id,
                             error=str(e))
            raise
    
    async def get_job_status(self, job_id: int, user_id: int) -> Dict[str, Any]:
        """Get ETL job status"""
        
        try:
            status = await self.etl_runner.get_job_status(job_id, user_id)
            return status
            
        except Exception as e:
            self.logger.error("Failed to get job status", 
                             job_id=job_id,
                             error=str(e))
            raise
    
    async def list_jobs(self, user_id: int) -> List[Dict[str, Any]]:
        """List user's ETL jobs"""
        
        try:
            jobs = await self.etl_runner.list_jobs(user_id)
            return jobs
            
        except Exception as e:
            self.logger.error("Failed to list jobs", 
                             user_id=user_id,
                             error=str(e))
            raise
    
    async def delete_job(self, job_id: int, user_id: int) -> bool:
        """Delete an ETL job"""
        
        self.logger.info("Deleting ETL job", 
                        job_id=job_id,
                        user_id=user_id)
        
        try:
            success = await self.etl_runner.delete_job(job_id, user_id)
            
            self.logger.info("ETL job deleted", 
                            job_id=job_id,
                            success=success)
            
            return success
            
        except Exception as e:
            self.logger.error("ETL job deletion failed", 
                             job_id=job_id,
                             error=str(e))
            raise
    
    async def get_available_connectors(self) -> List[Dict[str, Any]]:
        """Get available ETL connectors"""
        
        connectors = [
            {
                "type": "snowflake",
                "name": "Snowflake",
                "description": "Connect to Snowflake data warehouse",
                "icon": "snowflake",
                "config_fields": ["account", "username", "password", "database", "schema"],
                "supported_formats": ["json", "csv", "parquet"]
            },
            {
                "type": "bigquery",
                "name": "Google BigQuery",
                "description": "Connect to Google BigQuery",
                "icon": "bigquery",
                "config_fields": ["project_id", "credentials", "dataset"],
                "supported_formats": ["json", "csv", "avro"]
            },
            {
                "type": "redshift",
                "name": "Amazon Redshift",
                "description": "Connect to Amazon Redshift",
                "icon": "redshift",
                "config_fields": ["host", "port", "database", "username", "password"],
                "supported_formats": ["json", "csv", "parquet"]
            },
            {
                "type": "s3",
                "name": "Amazon S3",
                "description": "Connect to Amazon S3",
                "icon": "s3",
                "config_fields": ["bucket", "region", "access_key", "secret_key"],
                "supported_formats": ["json", "csv", "parquet", "avro"]
            },
            {
                "type": "postgres",
                "name": "PostgreSQL",
                "description": "Connect to PostgreSQL database",
                "icon": "postgres",
                "config_fields": ["host", "port", "database", "username", "password"],
                "supported_formats": ["json", "csv"]
            }
        ]
        
        return connectors
    
    async def validate_schema_mapping(
        self,
        source_schema: Dict[str, Any],
        destination_schema: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Validate schema mapping for ETL"""
        
        validation_result = {
            "is_valid": True,
            "warnings": [],
            "errors": [],
            "mapping": {}
        }
        
        # Check for required fields
        required_fields = destination_schema.get("required_fields", [])
        for field in required_fields:
            if field not in source_schema:
                validation_result["errors"].append(f"Required field '{field}' not found in source schema")
                validation_result["is_valid"] = False
        
        # Check data types
        for field, field_config in destination_schema.get("fields", {}).items():
            if field in source_schema:
                source_type = source_schema[field].get("type")
                dest_type = field_config.get("type")
                
                if source_type != dest_type:
                    validation_result["warnings"].append(
                        f"Type mismatch for field '{field}': {source_type} -> {dest_type}"
                    )
        
        return validation_result
