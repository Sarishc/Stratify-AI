"""
Analytics router
"""

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from typing import List, Dict, Any, Optional
from datetime import datetime, timedelta
import structlog

from db.session import get_db
from models.user import User
from models.document import Document, Extraction
from models.analytics import AnalyticsEvent, SystemMetrics, DocumentMetrics
from routers.auth import get_current_user
from utils.logger import LoggerMixin

logger = structlog.get_logger()
router = APIRouter()

@router.get("/dashboard")
async def get_dashboard_analytics(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get dashboard analytics"""
    
    # Document processing metrics
    total_documents = db.query(Document).filter(
        Document.user_id == current_user.id
    ).count()
    
    completed_documents = db.query(Document).filter(
        Document.user_id == current_user.id,
        Document.status == "completed"
    ).count()
    
    # Recent activity (last 7 days)
    week_ago = datetime.utcnow() - timedelta(days=7)
    recent_documents = db.query(Document).filter(
        Document.user_id == current_user.id,
        Document.created_at >= week_ago
    ).count()
    
    # Average confidence score
    avg_confidence = db.query(db.func.avg(Document.confidence_score)).filter(
        Document.user_id == current_user.id,
        Document.confidence_score.isnot(None)
    ).scalar() or 0
    
    # Processing time metrics
    processing_times = db.query(Document).filter(
        Document.user_id == current_user.id,
        Document.processed_at.isnot(None)
    ).all()
    
    avg_processing_time = 0
    if processing_times:
        total_time = sum([
            (doc.processed_at - doc.created_at).total_seconds() 
            for doc in processing_times
        ])
        avg_processing_time = total_time / len(processing_times)
    
    return {
        "overview": {
            "total_documents": total_documents,
            "completed_documents": completed_documents,
            "success_rate": (completed_documents / total_documents * 100) if total_documents > 0 else 0,
            "recent_activity": recent_documents
        },
        "performance": {
            "average_confidence": round(avg_confidence, 2),
            "average_processing_time": round(avg_processing_time, 2),
            "documents_per_day": round(recent_documents / 7, 1)
        }
    }

@router.get("/metrics/processing")
async def get_processing_metrics(
    days: int = Query(30, ge=1, le=365),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get document processing metrics over time"""
    
    start_date = datetime.utcnow() - timedelta(days=days)
    
    # Daily processing counts
    daily_counts = db.query(
        db.func.date(Document.created_at).label('date'),
        db.func.count(Document.id).label('count')
    ).filter(
        Document.user_id == current_user.id,
        Document.created_at >= start_date
    ).group_by(
        db.func.date(Document.created_at)
    ).all()
    
    # Success rate by day
    daily_success = db.query(
        db.func.date(Document.created_at).label('date'),
        db.func.count(db.case([(Document.status == "completed", 1)], else_=0)).label('successful'),
        db.func.count(Document.id).label('total')
    ).filter(
        Document.user_id == current_user.id,
        Document.created_at >= start_date
    ).group_by(
        db.func.date(Document.created_at)
    ).all()
    
    # Format data for charts
    processing_data = [
        {
            "date": str(day.date),
            "documents": day.count
        }
        for day in daily_counts
    ]
    
    success_data = [
        {
            "date": str(day.date),
            "success_rate": (day.successful / day.total * 100) if day.total > 0 else 0
        }
        for day in daily_success
    ]
    
    return {
        "processing_trend": processing_data,
        "success_rate_trend": success_data,
        "period_days": days
    }

@router.get("/metrics/confidence")
async def get_confidence_metrics(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get confidence score distribution"""
    
    # Confidence score ranges
    ranges = [
        (0, 0.5, "Low"),
        (0.5, 0.7, "Medium"),
        (0.7, 0.9, "High"),
        (0.9, 1.0, "Very High")
    ]
    
    confidence_distribution = []
    for min_conf, max_conf, label in ranges:
        count = db.query(Document).filter(
            Document.user_id == current_user.id,
            Document.confidence_score >= min_conf,
            Document.confidence_score < max_conf
        ).count()
        
        confidence_distribution.append({
            "range": label,
            "count": count,
            "min": min_conf,
            "max": max_conf
        })
    
    # Average confidence by file type
    file_type_confidence = db.query(
        Document.file_type,
        db.func.avg(Document.confidence_score).label('avg_confidence')
    ).filter(
        Document.user_id == current_user.id,
        Document.confidence_score.isnot(None)
    ).group_by(Document.file_type).all()
    
    return {
        "distribution": confidence_distribution,
        "by_file_type": [
            {
                "file_type": item.file_type,
                "average_confidence": round(item.avg_confidence, 2)
            }
            for item in file_type_confidence
        ]
    }

@router.get("/metrics/usage")
async def get_usage_metrics(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get usage metrics for billing"""
    
    # Current month usage
    month_start = datetime.utcnow().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    
    documents_this_month = db.query(Document).filter(
        Document.user_id == current_user.id,
        Document.created_at >= month_start
    ).count()
    
    # API calls (this would typically come from a separate table)
    api_calls_this_month = 0  # Placeholder
    
    # Storage usage (this would typically calculate file sizes)
    storage_used_mb = db.query(db.func.sum(Document.file_size)).filter(
        Document.user_id == current_user.id
    ).scalar() or 0
    storage_used_gb = storage_used_mb / (1024 * 1024)
    
    return {
        "current_month": {
            "documents_processed": documents_this_month,
            "api_calls": api_calls_this_month,
            "storage_used_gb": round(storage_used_gb, 2)
        },
        "total_usage": {
            "total_documents": db.query(Document).filter(
                Document.user_id == current_user.id
            ).count(),
            "total_storage_gb": round(storage_used_gb, 2)
        }
    }

@router.post("/events")
async def track_event(
    event_type: str,
    event_name: str,
    properties: Dict[str, Any] = {},
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Track an analytics event"""
    
    event = AnalyticsEvent(
        user_id=current_user.id,
        event_type=event_type,
        event_name=event_name,
        properties=properties
    )
    
    db.add(event)
    db.commit()
    
    logger.info("Analytics event tracked", 
               user_id=current_user.id,
               event_type=event_type,
               event_name=event_name)
    
    return {"status": "success"}
