"""
Vector store for document embeddings and retrieval
"""

import asyncio
from typing import Dict, Any, List, Tuple
import structlog
import numpy as np
from datetime import datetime
import json

from utils.logger import LoggerMixin

logger = structlog.get_logger()

class VectorStore(LoggerMixin):
    """Vector store for document embeddings and similarity search"""
    
    def __init__(self):
        self.embeddings = {}  # Document ID -> embedding vector
        self.documents = {}    # Document ID -> document metadata
        self.index = None      # Vector index for similarity search
        self.embedding_model = None
        self._initialize_embedding_model()
    
    def _initialize_embedding_model(self):
        """Initialize embedding model"""
        try:
            # This would typically load a pre-trained embedding model
            # For now, we'll use a mock implementation
            self.embedding_model = "mock_model"
            self.logger.info("Embedding model initialized")
        except Exception as e:
            self.logger.error("Failed to initialize embedding model", error=str(e))
            self.embedding_model = None
    
    async def add_document(
        self,
        document_id: str,
        text: str,
        metadata: Dict[str, Any] = None
    ) -> bool:
        """Add a document to the vector store"""
        
        self.logger.info("Adding document to vector store", 
                        document_id=document_id,
                        text_length=len(text))
        
        try:
            # Generate embedding
            embedding = await self._generate_embedding(text)
            
            # Store document and embedding
            self.documents[document_id] = {
                'text': text,
                'metadata': metadata or {},
                'created_at': datetime.utcnow().isoformat()
            }
            self.embeddings[document_id] = embedding
            
            # Update index
            await self._update_index()
            
            self.logger.info("Document added successfully", 
                            document_id=document_id,
                            embedding_dim=len(embedding))
            
            return True
            
        except Exception as e:
            self.logger.error("Failed to add document", 
                             document_id=document_id,
                             error=str(e))
            return False
    
    async def search_similar(
        self,
        query: str,
        top_k: int = 5,
        filters: Dict[str, Any] = None
    ) -> List[Dict[str, Any]]:
        """Search for similar documents"""
        
        self.logger.info("Searching similar documents", 
                        query_length=len(query),
                        top_k=top_k)
        
        try:
            # Generate query embedding
            query_embedding = await self._generate_embedding(query)
            
            # Find similar documents
            similarities = await self._compute_similarities(query_embedding)
            
            # Apply filters if provided
            if filters:
                similarities = self._apply_filters(similarities, filters)
            
            # Sort by similarity and return top_k
            similarities.sort(key=lambda x: x['similarity'], reverse=True)
            results = similarities[:top_k]
            
            # Add document metadata
            for result in results:
                doc_id = result['document_id']
                if doc_id in self.documents:
                    result.update(self.documents[doc_id])
            
            self.logger.info("Search completed", 
                            results_count=len(results),
                            max_similarity=results[0]['similarity'] if results else 0)
            
            return results
            
        except Exception as e:
            self.logger.error("Search failed", error=str(e))
            return []
    
    async def _generate_embedding(self, text: str) -> List[float]:
        """Generate embedding for text"""
        
        if not self.embedding_model:
            # Mock embedding generation
            return self._mock_embedding(text)
        
        try:
            # This would typically use a real embedding model like OpenAI's text-embedding-ada-002
            # or a local model like sentence-transformers
            return self._mock_embedding(text)
            
        except Exception as e:
            self.logger.error("Embedding generation failed", error=str(e))
            return self._mock_embedding(text)
    
    def _mock_embedding(self, text: str) -> List[float]:
        """Generate mock embedding for testing"""
        
        # Simple hash-based embedding for demonstration
        import hashlib
        
        # Create a deterministic "embedding" based on text hash
        text_hash = hashlib.md5(text.encode()).hexdigest()
        
        # Convert hash to 384-dimensional vector (common embedding size)
        embedding = []
        for i in range(0, len(text_hash), 2):
            # Convert hex pairs to float values
            hex_pair = text_hash[i:i+2]
            value = int(hex_pair, 16) / 255.0  # Normalize to 0-1
            embedding.append(value)
        
        # Pad or truncate to 384 dimensions
        while len(embedding) < 384:
            embedding.append(0.0)
        embedding = embedding[:384]
        
        return embedding
    
    async def _compute_similarities(self, query_embedding: List[float]) -> List[Dict[str, Any]]:
        """Compute similarities between query and all documents"""
        
        similarities = []
        
        for doc_id, doc_embedding in self.embeddings.items():
            similarity = self._cosine_similarity(query_embedding, doc_embedding)
            similarities.append({
                'document_id': doc_id,
                'similarity': similarity
            })
        
        return similarities
    
    def _cosine_similarity(self, vec1: List[float], vec2: List[float]) -> float:
        """Compute cosine similarity between two vectors"""
        
        # Convert to numpy arrays
        vec1 = np.array(vec1)
        vec2 = np.array(vec2)
        
        # Compute cosine similarity
        dot_product = np.dot(vec1, vec2)
        norm1 = np.linalg.norm(vec1)
        norm2 = np.linalg.norm(vec2)
        
        if norm1 == 0 or norm2 == 0:
            return 0.0
        
        return dot_product / (norm1 * norm2)
    
    def _apply_filters(
        self, 
        similarities: List[Dict[str, Any]], 
        filters: Dict[str, Any]
    ) -> List[Dict[str, Any]]:
        """Apply filters to similarity results"""
        
        filtered = []
        
        for result in similarities:
            doc_id = result['document_id']
            if doc_id not in self.documents:
                continue
            
            metadata = self.documents[doc_id].get('metadata', {})
            
            # Apply filters
            include = True
            for filter_key, filter_value in filters.items():
                if filter_key in metadata:
                    if metadata[filter_key] != filter_value:
                        include = False
                        break
                else:
                    include = False
                    break
            
            if include:
                filtered.append(result)
        
        return filtered
    
    async def _update_index(self):
        """Update the vector index for efficient search"""
        
        # In a real implementation, this would update a vector index like FAISS
        # For now, we'll just log the update
        self.logger.info("Vector index updated", 
                        document_count=len(self.documents))
    
    async def delete_document(self, document_id: str) -> bool:
        """Delete a document from the vector store"""
        
        self.logger.info("Deleting document from vector store", 
                        document_id=document_id)
        
        try:
            if document_id in self.documents:
                del self.documents[document_id]
            
            if document_id in self.embeddings:
                del self.embeddings[document_id]
            
            await self._update_index()
            
            self.logger.info("Document deleted successfully", 
                            document_id=document_id)
            
            return True
            
        except Exception as e:
            self.logger.error("Failed to delete document", 
                             document_id=document_id,
                             error=str(e))
            return False
    
    async def get_document(self, document_id: str) -> Dict[str, Any]:
        """Get document by ID"""
        
        if document_id in self.documents:
            return self.documents[document_id]
        else:
            return {}
    
    async def list_documents(self, limit: int = 100) -> List[Dict[str, Any]]:
        """List all documents in the vector store"""
        
        documents = []
        for doc_id, doc_data in list(self.documents.items())[:limit]:
            doc_data['document_id'] = doc_id
            documents.append(doc_data)
        
        return documents
    
    async def get_stats(self) -> Dict[str, Any]:
        """Get vector store statistics"""
        
        return {
            'document_count': len(self.documents),
            'embedding_dimension': 384,
            'model_name': self.embedding_model or 'mock_model',
            'created_at': datetime.utcnow().isoformat()
        }
    
    async def batch_add_documents(
        self,
        documents: List[Dict[str, Any]]
    ) -> List[bool]:
        """Add multiple documents in batch"""
        
        self.logger.info("Batch adding documents", 
                        document_count=len(documents))
        
        results = []
        
        for doc in documents:
            success = await self.add_document(
                document_id=doc['id'],
                text=doc['text'],
                metadata=doc.get('metadata', {})
            )
            results.append(success)
        
        success_count = sum(results)
        self.logger.info("Batch add completed", 
                        success_count=success_count,
                        total_count=len(documents))
        
        return results
    
    async def search_by_metadata(
        self,
        metadata_filters: Dict[str, Any],
        limit: int = 100
    ) -> List[Dict[str, Any]]:
        """Search documents by metadata filters"""
        
        results = []
        
        for doc_id, doc_data in self.documents.items():
            metadata = doc_data.get('metadata', {})
            
            # Check if all filter conditions are met
            match = True
            for filter_key, filter_value in metadata_filters.items():
                if filter_key not in metadata or metadata[filter_key] != filter_value:
                    match = False
                    break
            
            if match:
                doc_data['document_id'] = doc_id
                results.append(doc_data)
                
                if len(results) >= limit:
                    break
        
        return results
