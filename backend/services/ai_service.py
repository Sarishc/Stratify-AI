import os
import json
from typing import List, Dict, Any
import openai
from anthropic import Anthropic
from utils.logger import get_logger

logger = get_logger(__name__)

class AIQueryService:
    def __init__(self):
        self.openai_client = openai.OpenAI(api_key=os.getenv("OPENAI_API_KEY"))
        self.anthropic_client = Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))
        self.model_preference = os.getenv("AI_MODEL", "gpt-4o")  # gpt-4o, claude-3-sonnet
        
    def build_context(self, documents: List[Any]) -> str:
        """Build context string from documents for AI querying"""
        context_parts = []
        
        for doc in documents:
            if doc.extracted_text:
                context_parts.append(f"Document: {doc.original_filename}\n{doc.extracted_text}\n")
            
            if doc.structured_data:
                context_parts.append(f"Structured Data from {doc.original_filename}:\n{json.dumps(doc.structured_data, indent=2)}\n")
        
        return "\n".join(context_parts)
    
    async def query_documents(self, query: str, context: str, user_id: int) -> Dict[str, Any]:
        """Query documents using AI service"""
        try:
            if self.model_preference.startswith("gpt"):
                return await self._query_openai(query, context)
            else:
                return await self._query_anthropic(query, context)
                
        except Exception as e:
            logger.error(f"AI query failed: {e}")
            return {
                "answer": "I apologize, but I'm unable to process your query at the moment. Please try again later.",
                "confidence_score": 0.0,
                "tokens_used": 0,
                "model_used": self.model_preference
            }
    
    async def _query_openai(self, query: str, context: str) -> Dict[str, Any]:
        """Query using OpenAI GPT models"""
        try:
            system_prompt = """You are an AI assistant specialized in analyzing financial documents. 
            You help users extract insights, answer questions, and analyze financial data from various document types.
            
            Guidelines:
            - Provide accurate, helpful responses based on the provided context
            - If information is not available in the context, say so clearly
            - Focus on financial insights, trends, and actionable information
            - Be precise with numbers and calculations
            - Cite specific documents when referencing data
            """
            
            response = self.openai_client.chat.completions.create(
                model=self.model_preference,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": f"Context:\n{context}\n\nQuery: {query}"}
                ],
                max_tokens=1000,
                temperature=0.1
            )
            
            answer = response.choices[0].message.content
            tokens_used = response.usage.total_tokens
            
            # Calculate confidence score based on response length and completeness
            confidence_score = min(0.9, len(answer) / 100) if answer else 0.0
            
            return {
                "answer": answer,
                "confidence_score": confidence_score,
                "tokens_used": tokens_used,
                "model_used": self.model_preference
            }
            
        except Exception as e:
            logger.error(f"OpenAI query failed: {e}")
            raise e
    
    async def _query_anthropic(self, query: str, context: str) -> Dict[str, Any]:
        """Query using Anthropic Claude models"""
        try:
            system_prompt = """You are an AI assistant specialized in analyzing financial documents. 
            You help users extract insights, answer questions, and analyze financial data from various document types.
            
            Guidelines:
            - Provide accurate, helpful responses based on the provided context
            - If information is not available in the context, say so clearly
            - Focus on financial insights, trends, and actionable information
            - Be precise with numbers and calculations
            - Cite specific documents when referencing data
            """
            
            response = self.anthropic_client.messages.create(
                model="claude-3-sonnet-20240229",
                max_tokens=1000,
                temperature=0.1,
                system=system_prompt,
                messages=[
                    {"role": "user", "content": f"Context:\n{context}\n\nQuery: {query}"}
                ]
            )
            
            answer = response.content[0].text
            tokens_used = response.usage.input_tokens + response.usage.output_tokens
            
            # Calculate confidence score based on response length and completeness
            confidence_score = min(0.9, len(answer) / 100) if answer else 0.0
            
            return {
                "answer": answer,
                "confidence_score": confidence_score,
                "tokens_used": tokens_used,
                "model_used": "claude-3-sonnet"
            }
            
        except Exception as e:
            logger.error(f"Anthropic query failed: {e}")
            raise e
    
    async def summarize_document(self, document_text: str, document_type: str) -> str:
        """Generate a summary of a document"""
        try:
            prompt = f"""Please provide a concise summary of this {document_type} document. 
            Focus on key financial information, amounts, dates, and important details.
            
            Document content:
            {document_text[:4000]}  # Limit context length
            """
            
            if self.model_preference.startswith("gpt"):
                response = self.openai_client.chat.completions.create(
                    model="gpt-3.5-turbo",
                    messages=[{"role": "user", "content": prompt}],
                    max_tokens=300,
                    temperature=0.1
                )
                return response.choices[0].message.content
            else:
                response = self.anthropic_client.messages.create(
                    model="claude-3-haiku-20240307",
                    max_tokens=300,
                    temperature=0.1,
                    messages=[{"role": "user", "content": prompt}]
                )
                return response.content[0].text
                
        except Exception as e:
            logger.error(f"Document summarization failed: {e}")
            return "Unable to generate summary at this time."
