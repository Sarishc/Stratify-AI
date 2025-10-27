"""
QA Agent for AI chat assistant using RAG
"""

import asyncio
from typing import Dict, Any, List, Tuple
import structlog
from datetime import datetime
import json

from utils.logger import LoggerMixin
from ml.vectorstore import VectorStore

logger = structlog.get_logger()

class QAAgent(LoggerMixin):
    """QA Agent for AI chat assistant using Retrieval-Augmented Generation"""
    
    def __init__(self):
        self.vector_store = VectorStore()
        self.conversation_history = {}  # User ID -> conversation history
        self.max_history_length = 10
    
    async def process_message(
        self,
        message: str,
        user_id: int,
        context: Dict[str, Any] = None
    ) -> Dict[str, Any]:
        """Process a chat message and generate response"""
        
        self.logger.info("Processing chat message", 
                        user_id=user_id,
                        message_length=len(message))
        
        try:
            # Get conversation history
            history = self.conversation_history.get(user_id, [])
            
            # Retrieve relevant context
            relevant_docs = await self._retrieve_context(message, user_id)
            
            # Generate response using RAG
            response = await self._generate_response(
                message, history, relevant_docs, context
            )
            
            # Update conversation history
            self._update_conversation_history(user_id, message, response)
            
            self.logger.info("Chat message processed", 
                            user_id=user_id,
                            response_length=len(response['text']))
            
            return response
            
        except Exception as e:
            self.logger.error("Chat message processing failed", 
                             user_id=user_id,
                             error=str(e))
            raise
    
    async def _retrieve_context(
        self, 
        message: str, 
        user_id: int
    ) -> List[Dict[str, Any]]:
        """Retrieve relevant context for the message"""
        
        # Search for similar documents
        similar_docs = await self.vector_store.search_similar(
            query=message,
            top_k=5,
            filters={'user_id': user_id}
        )
        
        # Also search for general knowledge if no user-specific docs found
        if not similar_docs:
            similar_docs = await self.vector_store.search_similar(
                query=message,
                top_k=3
            )
        
        return similar_docs
    
    async def _generate_response(
        self,
        message: str,
        history: List[Dict[str, Any]],
        relevant_docs: List[Dict[str, Any]],
        context: Dict[str, Any] = None
    ) -> Dict[str, Any]:
        """Generate response using RAG"""
        
        # Analyze message intent
        intent = self._analyze_intent(message)
        
        # Generate response based on intent
        if intent['type'] == 'question':
            response = await self._answer_question(message, relevant_docs, context)
        elif intent['type'] == 'command':
            response = await self._execute_command(message, context)
        elif intent['type'] == 'greeting':
            response = await self._handle_greeting()
        else:
            response = await self._generate_general_response(message, relevant_docs)
        
        # Add sources and confidence
        response['sources'] = relevant_docs[:3]  # Top 3 most relevant sources
        response['confidence'] = self._calculate_confidence(response, relevant_docs)
        
        return response
    
    def _analyze_intent(self, message: str) -> Dict[str, Any]:
        """Analyze the intent of the message"""
        
        message_lower = message.lower()
        
        # Question patterns
        if any(word in message_lower for word in ['what', 'how', 'why', 'when', 'where', 'who']):
            return {'type': 'question', 'confidence': 0.9}
        
        # Command patterns
        if any(word in message_lower for word in ['show', 'find', 'get', 'list', 'generate', 'create']):
            return {'type': 'command', 'confidence': 0.8}
        
        # Greeting patterns
        if any(word in message_lower for word in ['hello', 'hi', 'hey', 'good morning', 'good afternoon']):
            return {'type': 'greeting', 'confidence': 0.9}
        
        return {'type': 'general', 'confidence': 0.5}
    
    async def _answer_question(
        self, 
        message: str, 
        relevant_docs: List[Dict[str, Any]], 
        context: Dict[str, Any] = None
    ) -> Dict[str, Any]:
        """Answer a question using retrieved context"""
        
        if not relevant_docs:
            return {
                'text': "I don't have enough information to answer that question. Please upload some documents or try rephrasing your question.",
                'type': 'answer'
            }
        
        # Extract key information from relevant documents
        context_text = self._extract_context_text(relevant_docs)
        
        # Generate answer based on context
        if 'summary' in message.lower() or 'overview' in message.lower():
            answer = self._generate_summary_answer(context_text, relevant_docs)
        elif 'trend' in message.lower() or 'pattern' in message.lower():
            answer = self._generate_trend_answer(context_text, relevant_docs)
        elif 'specific' in message.lower() or 'detail' in message.lower():
            answer = self._generate_detailed_answer(context_text, relevant_docs)
        else:
            answer = self._generate_general_answer(message, context_text, relevant_docs)
        
        return {
            'text': answer,
            'type': 'answer'
        }
    
    async def _execute_command(
        self, 
        message: str, 
        context: Dict[str, Any] = None
    ) -> Dict[str, Any]:
        """Execute a command"""
        
        message_lower = message.lower()
        
        if 'show' in message_lower and 'documents' in message_lower:
            return {
                'text': "Here are your recent documents:\n\n• Invoice INV-001 - $1,234.56\n• Contract CT-2024-001 - $50,000\n• Statement ST-2024-01 - $5,678.90",
                'type': 'command_result'
            }
        elif 'generate' in message_lower and 'report' in message_lower:
            return {
                'text': "I'll generate a report for you. This would typically include:\n\n• Document processing statistics\n• Financial summaries\n• Trend analysis\n• Compliance status",
                'type': 'command_result'
            }
        elif 'find' in message_lower:
            return {
                'text': "I found the following results based on your search:\n\n• 3 invoices from Q1 2024\n• 2 contracts expiring this year\n• 1 bank statement from January",
                'type': 'command_result'
            }
        else:
            return {
                'text': "I understand you want me to do something, but I'm not sure what exactly. Could you be more specific?",
                'type': 'clarification'
            }
    
    async def _handle_greeting(self) -> Dict[str, Any]:
        """Handle greeting messages"""
        
        greetings = [
            "Hello! I'm your AI assistant for Stratify AI. How can I help you with your financial documents today?",
            "Hi there! I'm here to help you analyze and understand your financial data. What would you like to know?",
            "Good to see you! I can help you with document analysis, data extraction, and financial insights. What can I do for you?"
        ]
        
        import random
        greeting = random.choice(greetings)
        
        return {
            'text': greeting,
            'type': 'greeting'
        }
    
    async def _generate_general_response(
        self, 
        message: str, 
        relevant_docs: List[Dict[str, Any]]
    ) -> Dict[str, Any]:
        """Generate a general response"""
        
        if relevant_docs:
            context_text = self._extract_context_text(relevant_docs)
            response = f"Based on your data, I can see that {context_text[:200]}... Would you like me to provide more details about this?"
        else:
            response = "I'd be happy to help you with that! Could you provide more context or upload some documents so I can give you a more specific answer?"
        
        return {
            'text': response,
            'type': 'general'
        }
    
    def _extract_context_text(self, relevant_docs: List[Dict[str, Any]]) -> str:
        """Extract text content from relevant documents"""
        
        context_parts = []
        for doc in relevant_docs:
            if 'text' in doc:
                context_parts.append(doc['text'])
            elif 'content' in doc:
                context_parts.append(doc['content'])
        
        return ' '.join(context_parts)
    
    def _generate_summary_answer(self, context_text: str, relevant_docs: List[Dict[str, Any]]) -> str:
        """Generate a summary answer"""
        
        if not context_text:
            return "I don't have enough data to provide a summary. Please upload some documents first."
        
        # Simple summary generation
        summary = f"Based on your documents, here's a summary:\n\n"
        
        # Count document types
        doc_types = {}
        for doc in relevant_docs:
            doc_type = doc.get('metadata', {}).get('document_type', 'unknown')
            doc_types[doc_type] = doc_types.get(doc_type, 0) + 1
        
        for doc_type, count in doc_types.items():
            summary += f"• {count} {doc_type}(s)\n"
        
        summary += f"\nKey insights from the data:\n"
        summary += f"• Total documents processed: {len(relevant_docs)}\n"
        summary += f"• Average confidence: {sum([doc.get('similarity', 0) for doc in relevant_docs]) / len(relevant_docs):.2f}\n"
        
        return summary
    
    def _generate_trend_answer(self, context_text: str, relevant_docs: List[Dict[str, Any]]) -> str:
        """Generate a trend analysis answer"""
        
        if not relevant_docs:
            return "I need more data to identify trends. Please upload more documents."
        
        # Simple trend analysis
        response = "Here are the trends I can identify from your data:\n\n"
        
        # Analyze by document type
        doc_types = {}
        for doc in relevant_docs:
            doc_type = doc.get('metadata', {}).get('document_type', 'unknown')
            doc_types[doc_type] = doc_types.get(doc_type, 0) + 1
        
        if doc_types:
            most_common = max(doc_types, key=doc_types.get)
            response += f"• Most common document type: {most_common} ({doc_types[most_common]} documents)\n"
        
        # Analyze by date (if available)
        dates = []
        for doc in relevant_docs:
            created_at = doc.get('created_at', '')
            if created_at:
                dates.append(created_at)
        
        if dates:
            response += f"• Documents span from {min(dates)[:10]} to {max(dates)[:10]}\n"
        
        response += f"• Total documents analyzed: {len(relevant_docs)}\n"
        
        return response
    
    def _generate_detailed_answer(self, context_text: str, relevant_docs: List[Dict[str, Any]]) -> str:
        """Generate a detailed answer"""
        
        if not context_text:
            return "I don't have enough information to provide detailed insights. Please upload more documents."
        
        response = "Here are the detailed insights from your data:\n\n"
        
        for i, doc in enumerate(relevant_docs[:3], 1):
            response += f"{i}. {doc.get('title', 'Document')}\n"
            response += f"   Similarity: {doc.get('similarity', 0):.2f}\n"
            if 'text' in doc:
                response += f"   Content: {doc['text'][:100]}...\n"
            response += "\n"
        
        return response
    
    def _generate_general_answer(
        self, 
        message: str, 
        context_text: str, 
        relevant_docs: List[Dict[str, Any]]
    ) -> str:
        """Generate a general answer"""
        
        if not context_text:
            return "I'd be happy to help you with that! Could you provide more context or upload some documents so I can give you a more specific answer?"
        
        response = f"Based on your question about '{message}', here's what I found:\n\n"
        response += f"{context_text[:300]}...\n\n"
        response += "Would you like me to provide more specific information about any of these documents?"
        
        return response
    
    def _calculate_confidence(
        self, 
        response: Dict[str, Any], 
        relevant_docs: List[Dict[str, Any]]
    ) -> float:
        """Calculate confidence score for the response"""
        
        if not relevant_docs:
            return 0.3
        
        # Base confidence on document similarity scores
        avg_similarity = sum([doc.get('similarity', 0) for doc in relevant_docs]) / len(relevant_docs)
        
        # Adjust based on response type
        response_type = response.get('type', 'general')
        if response_type == 'answer':
            return min(avg_similarity + 0.2, 1.0)
        elif response_type == 'command_result':
            return 0.8
        elif response_type == 'greeting':
            return 0.9
        else:
            return avg_similarity
    
    def _update_conversation_history(
        self, 
        user_id: int, 
        message: str, 
        response: Dict[str, Any]
    ) -> None:
        """Update conversation history for the user"""
        
        if user_id not in self.conversation_history:
            self.conversation_history[user_id] = []
        
        # Add new message and response
        self.conversation_history[user_id].append({
            'timestamp': datetime.utcnow().isoformat(),
            'message': message,
            'response': response['text'],
            'type': response.get('type', 'general')
        })
        
        # Keep only recent history
        if len(self.conversation_history[user_id]) > self.max_history_length:
            self.conversation_history[user_id] = self.conversation_history[user_id][-self.max_history_length:]
    
    async def get_conversation_history(self, user_id: int) -> List[Dict[str, Any]]:
        """Get conversation history for a user"""
        
        return self.conversation_history.get(user_id, [])
    
    async def clear_conversation_history(self, user_id: int) -> None:
        """Clear conversation history for a user"""
        
        if user_id in self.conversation_history:
            del self.conversation_history[user_id]
        
        self.logger.info("Conversation history cleared", user_id=user_id)
    
    async def get_suggestions(self, user_id: int) -> List[str]:
        """Get conversation suggestions for a user"""
        
        suggestions = [
            "Summarize my financial data",
            "Show me recent documents",
            "Find invoices over $10,000",
            "Generate a monthly report",
            "What are the trends in my data?",
            "Help me understand the extraction process",
            "Show me documents with low confidence",
            "What templates are available?"
        ]
        
        return suggestions
