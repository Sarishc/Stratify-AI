"""
ETL Connectors router
"""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import Dict, Any, List, Optional
import structlog

from db.session import get_db
from models.user import User
from routers.auth import get_current_user
from services.etl_service import ETLService
from utils.logger import LoggerMixin

logger = structlog.get_logger()
router = APIRouter()

class ETLConnection(BaseModel):
    """ETL connection schema"""
    name: str
    type: str  # snowflake, bigquery, redshift, s3, postgres
    config: Dict[str, Any]
    is_active: bool = True

class ETLJob(BaseModel):
    """ETL job schema"""
    name: str
    source_schema: str
    destination: str
    schedule: Optional[str] = None  # cron expression
    is_active: bool = True

class ETLJobResponse(BaseModel):
    """ETL job response schema"""
    id: int
    name: str
    source_schema: str
    destination: str
    status: str
    last_run: Optional[str] = None
    next_run: Optional[str] = None
    is_active: bool
    created_at: str

@router.post("/connections", response_model=Dict[str, Any])
async def create_etl_connection(
    connection: ETLConnection,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Create an ETL connection"""
    logger.info("ETL connection creation request", 
               user_id=current_user.id,
               connection_type=connection.type)
    
    try:
        # Initialize ETL service
        etl_service = ETLService()
        
        # Test connection
        is_valid = await etl_service.test_connection(
            connection_type=connection.type,
            config=connection.config
        )
        
        if not is_valid:
            raise HTTPException(
                status_code=400,
                detail="Invalid connection configuration"
            )
        
        # Save connection (this would typically save to database)
        connection_id = f"conn_{current_user.id}_{len(connection.name)}"
        
        logger.info("ETL connection created", 
                   user_id=current_user.id,
                   connection_id=connection_id)
        
        return {
            "connection_id": connection_id,
            "status": "created",
            "message": "Connection created successfully"
        }
        
    except Exception as e:
        logger.error("ETL connection creation failed", 
                    user_id=current_user.id,
                    error=str(e))
        
        raise HTTPException(
            status_code=500,
            detail=f"Connection creation failed: {str(e)}"
        )

@router.get("/connections", response_model=List[Dict[str, Any]])
async def get_etl_connections(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get user's ETL connections"""
    # This would typically query the database for user's connections
    # For now, return empty list
    return []

@router.post("/jobs", response_model=ETLJobResponse)
async def create_etl_job(
    job: ETLJob,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Create an ETL job"""
    logger.info("ETL job creation request", 
               user_id=current_user.id,
               job_name=job.name)
    
    try:
        # Initialize ETL service
        etl_service = ETLService()
        
        # Create job
        job_id = await etl_service.create_job(
            name=job.name,
            source_schema=job.source_schema,
            destination=job.destination,
            schedule=job.schedule,
            user_id=current_user.id
        )
        
        logger.info("ETL job created", 
                   user_id=current_user.id,
                   job_id=job_id)
        
        return ETLJobResponse(
            id=job_id,
            name=job.name,
            source_schema=job.source_schema,
            destination=job.destination,
            status="created",
            is_active=job.is_active,
            created_at="2024-01-01T00:00:00Z"
        )
        
    except Exception as e:
        logger.error("ETL job creation failed", 
                    user_id=current_user.id,
                    error=str(e))
        
        raise HTTPException(
            status_code=500,
            detail=f"Job creation failed: {str(e)}"
        )

@router.get("/jobs", response_model=List[ETLJobResponse])
async def get_etl_jobs(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get user's ETL jobs"""
    # This would typically query the database for user's jobs
    # For now, return empty list
    return []

@router.post("/jobs/{job_id}/run")
async def run_etl_job(
    job_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Run an ETL job"""
    logger.info("ETL job run request", 
               user_id=current_user.id,
               job_id=job_id)
    
    try:
        # Initialize ETL service
        etl_service = ETLService()
        
        # Run job
        result = await etl_service.run_job(job_id, current_user.id)
        
        logger.info("ETL job completed", 
                   user_id=current_user.id,
                   job_id=job_id,
                   status=result['status'])
        
        return {
            "job_id": job_id,
            "status": result['status'],
            "message": "Job completed successfully"
        }
        
    except Exception as e:
        logger.error("ETL job run failed", 
                    user_id=current_user.id,
                    job_id=job_id,
                    error=str(e))
        
        raise HTTPException(
            status_code=500,
            detail=f"Job run failed: {str(e)}"
        )

@router.get("/connectors/available")
async def get_available_connectors():
    """Get available ETL connectors"""
    connectors = [
        {
            "type": "snowflake",
            "name": "Snowflake",
            "description": "Connect to Snowflake data warehouse",
            "icon": "snowflake",
            "config_fields": ["account", "username", "password", "database", "schema"]
        },
        {
            "type": "bigquery",
            "name": "Google BigQuery",
            "description": "Connect to Google BigQuery",
            "icon": "bigquery",
            "config_fields": ["project_id", "credentials", "dataset"]
        },
        {
            "type": "redshift",
            "name": "Amazon Redshift",
            "description": "Connect to Amazon Redshift",
            "icon": "redshift",
            "config_fields": ["host", "port", "database", "username", "password"]
        },
        {
            "type": "s3",
            "name": "Amazon S3",
            "description": "Connect to Amazon S3",
            "icon": "s3",
            "config_fields": ["bucket", "region", "access_key", "secret_key"]
        },
        {
            "type": "postgres",
            "name": "PostgreSQL",
            "description": "Connect to PostgreSQL database",
            "icon": "postgres",
            "config_fields": ["host", "port", "database", "username", "password"]
        }
    ]
    
    return {"connectors": connectors}
