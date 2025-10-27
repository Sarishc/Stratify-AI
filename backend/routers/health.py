from fastapi import APIRouter
from utils.logger import get_logger

router = APIRouter()
logger = get_logger(__name__)

@router.get("/health")
async def health_check():
    """
    Health check endpoint for monitoring and load balancers
    """
    logger.info("Health check requested")
    return {
        "status": "ok",
        "service": "stratify-ai-backend",
        "version": "1.0.0"
    }

@router.get("/health/detailed")
async def detailed_health_check():
    """
    Detailed health check including database and external service status
    """
    try:
        # Check database connection
        from services.db import get_db
        db = next(get_db())
        db.execute("SELECT 1")
        db_status = "healthy"
    except Exception as e:
        logger.error(f"Database health check failed: {e}")
        db_status = "unhealthy"
    
    try:
        # Check Redis connection
        from services.db import get_redis
        redis = get_redis()
        redis.ping()
        redis_status = "healthy"
    except Exception as e:
        logger.error(f"Redis health check failed: {e}")
        redis_status = "unhealthy"
    
    return {
        "status": "ok" if db_status == "healthy" and redis_status == "healthy" else "degraded",
        "service": "stratify-ai-backend",
        "version": "1.0.0",
        "components": {
            "database": db_status,
            "redis": redis_status
        }
    }
