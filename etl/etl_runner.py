"""
ETL Runner for executing ETL jobs
"""

import asyncio
from typing import Dict, Any, List, Optional
import structlog
from datetime import datetime
import json

from utils.logger import LoggerMixin
from etl.connectors import get_connector

logger = structlog.get_logger()

class ETLRunner(LoggerMixin):
    """ETL job runner"""
    
    def __init__(self):
        self.jobs = {}  # Job ID -> job configuration
        self.job_status = {}  # Job ID -> status
    
    async def create_job(
        self,
        name: str,
        source_schema: str,
        destination: str,
        schedule: str = None,
        user_id: int = None
    ) -> int:
        """Create a new ETL job"""
        
        job_id = len(self.jobs) + 1
        
        job_config = {
            'id': job_id,
            'name': name,
            'source_schema': source_schema,
            'destination': destination,
            'schedule': schedule,
            'user_id': user_id,
            'created_at': datetime.utcnow().isoformat(),
            'status': 'created'
        }
        
        self.jobs[job_id] = job_config
        self.job_status[job_id] = 'created'
        
        self.logger.info("ETL job created", 
                        job_id=job_id,
                        name=name,
                        user_id=user_id)
        
        return job_id
    
    async def run_job(self, job_id: int, user_id: int) -> Dict[str, Any]:
        """Run an ETL job"""
        
        if job_id not in self.jobs:
            raise ValueError(f"Job {job_id} not found")
        
        job = self.jobs[job_id]
        
        if job['user_id'] != user_id:
            raise ValueError("Unauthorized access to job")
        
        self.logger.info("Starting ETL job", 
                        job_id=job_id,
                        name=job['name'])
        
        try:
            # Update job status
            self.job_status[job_id] = 'running'
            
            # Parse destination configuration
            dest_config = json.loads(job['destination'])
            connector_type = dest_config['type']
            connector_config = dest_config['config']
            
            # Get connector
            connector = get_connector(connector_type)
            
            # Connect to destination
            if not await connector.connect(connector_config):
                raise RuntimeError(f"Failed to connect to {connector_type}")
            
            # Mock data extraction (in real implementation, this would extract from source)
            mock_data = self._generate_mock_data(job['source_schema'])
            
            # Write data to destination
            table_name = f"stratify_data_{job_id}"
            success = await connector.write_data(
                data=mock_data,
                table_name=table_name,
                schema=json.loads(job['source_schema'])
            )
            
            # Disconnect
            await connector.disconnect()
            
            if success:
                self.job_status[job_id] = 'completed'
                result = {
                    'status': 'completed',
                    'message': 'ETL job completed successfully',
                    'rows_processed': len(mock_data)
                }
            else:
                self.job_status[job_id] = 'failed'
                result = {
                    'status': 'failed',
                    'message': 'ETL job failed during data write'
                }
            
            self.logger.info("ETL job completed", 
                            job_id=job_id,
                            status=result['status'])
            
            return result
            
        except Exception as e:
            self.job_status[job_id] = 'failed'
            self.logger.error("ETL job failed", 
                             job_id=job_id,
                             error=str(e))
            
            return {
                'status': 'failed',
                'message': f'ETL job failed: {str(e)}'
            }
    
    async def get_job_status(self, job_id: int, user_id: int) -> Dict[str, Any]:
        """Get job status"""
        
        if job_id not in self.jobs:
            raise ValueError(f"Job {job_id} not found")
        
        job = self.jobs[job_id]
        
        if job['user_id'] != user_id:
            raise ValueError("Unauthorized access to job")
        
        return {
            'job_id': job_id,
            'name': job['name'],
            'status': self.job_status.get(job_id, 'unknown'),
            'created_at': job['created_at'],
            'last_run': getattr(self, f'last_run_{job_id}', None)
        }
    
    async def list_jobs(self, user_id: int) -> List[Dict[str, Any]]:
        """List user's ETL jobs"""
        
        user_jobs = []
        for job_id, job in self.jobs.items():
            if job['user_id'] == user_id:
                user_jobs.append({
                    'job_id': job_id,
                    'name': job['name'],
                    'status': self.job_status.get(job_id, 'unknown'),
                    'created_at': job['created_at']
                })
        
        return user_jobs
    
    async def delete_job(self, job_id: int, user_id: int) -> bool:
        """Delete an ETL job"""
        
        if job_id not in self.jobs:
            return False
        
        job = self.jobs[job_id]
        
        if job['user_id'] != user_id:
            return False
        
        del self.jobs[job_id]
        if job_id in self.job_status:
            del self.job_status[job_id]
        
        self.logger.info("ETL job deleted", job_id=job_id)
        return True
    
    def _generate_mock_data(self, schema_json: str) -> List[Dict[str, Any]]:
        """Generate mock data based on schema"""
        
        schema = json.loads(schema_json)
        mock_data = []
        
        # Generate 10 mock records
        for i in range(10):
            record = {}
            for field_name, field_config in schema.get('fields', {}).items():
                field_type = field_config.get('type', 'string')
                
                if field_type == 'string':
                    record[field_name] = f"Mock {field_name} {i+1}"
                elif field_type == 'number':
                    record[field_name] = (i + 1) * 100.50
                elif field_type == 'integer':
                    record[field_name] = (i + 1) * 10
                elif field_type == 'boolean':
                    record[field_name] = i % 2 == 0
                elif field_type == 'date':
                    record[field_name] = f"2024-01-{(i % 28) + 1:02d}"
                else:
                    record[field_name] = f"Mock {field_name} {i+1}"
            
            mock_data.append(record)
        
        return mock_data
