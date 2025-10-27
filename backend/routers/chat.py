"""
AI Chat Assistant router
"""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import Dict, Any, List, Optional
import structlog

from db.session import get_db
from models.user import User
from routers.auth import get_current_user
from services.qa_agent import QAAgent
from utils.logger import LoggerMixin

logger = structlog.get_logger()
router = APIRouter()

class ChatMessage(BaseModel):
    """Chat message schema"""
    message: str
    context: Optional[Dict[str, Any]] = None

class ChatResponse(BaseModel):
    """Chat response schema"""
    reply: str
    sources: List[Dict[str, Any]] = []
    confidence: float
    suggestions: List[str] = []

class ChatSession(BaseModel):
    """Chat session schema"""
    session_id: str
    messages: List[Dict[str, Any]]
    created_at: str

@router.post("/", response_model=ChatResponse)
async def chat_with_assistant(
    message: ChatMessage,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Chat with AI assistant"""
    logger.info("Chat message received", 
               user_id=current_user.id,
               message_length=len(message.message))
    
    try:
        # Initialize QA agent
        qa_agent = QAAgent()
        
        # Process message
        result = await qa_agent.process_message(
            message=message.message,
            user_id=current_user.id,
            context=message.context or {},
            db=db
        )
        
        logger.info("Chat response generated", 
                   user_id=current_user.id,
                   confidence=result['confidence'])
        
        return ChatResponse(
            reply=result['reply'],
            sources=result['sources'],
            confidence=result['confidence'],
            suggestions=result['suggestions']
        )
        
    except Exception as e:
        logger.error("Chat processing failed", 
                    user_id=current_user.id,
                    error=str(e))
        
        raise HTTPException(
            status_code=500,
            detail=f"Chat processing failed: {str(e)}"
        )

@router.get("/sessions", response_model=List[ChatSession])
async def get_chat_sessions(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get user's chat sessions"""
    # This would typically query a chat_sessions table
    # For now, return empty list
    return []

@router.post("/sessions/{session_id}/clear")
async def clear_chat_session(
    session_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Clear a chat session"""
    # This would typically clear the session from database
    logger.info("Chat session cleared", 
               session_id=session_id,
               user_id=current_user.id)
    
    return {"message": "Chat session cleared successfully"}

@router.get("/suggestions")
async def get_chat_suggestions(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get chat suggestions"""
    suggestions = [
        "Summarize Q2 financial trends",
        "What documents need review?",
        "Show me processing statistics",
        "Find high-value transactions",
        "What are the compliance issues?",
        "Generate a monthly report",
        "Explain the extraction process",
        "What templates are available?"
    ]
    
    return {"suggestions": suggestions}
