"""
Vector Storage Service - Qdrant Integration

Responsibilities:
1. Store document chunks as vectors
2. Semantic search
3. Vector CRUD operations
4. Filtering by metadata

Design Patterns:
- Repository Pattern (abstracts vector storage)
- Batch processing for efficiency
"""
import uuid
from typing import List, Dict, Any, Optional
from qdrant_client.models import PointStruct, Filter, FieldCondition, MatchValue
from loguru import logger

from app.db.qdrant import get_qdrant_client
from app.services.embedding_service import get_embedding_service
from app.core.config import settings
from app.core.retry import with_db_retry


class VectorService:
    """
    Service for vector storage and retrieval
    
    Uses Qdrant for vector database and sentence-transformers for embeddings
    
    Workflow:
    1. Text → Embedding (sentence-transformers)
    2. Embedding → Qdrant storage
    3. Query → Similar vectors → Retrieved texts
    """
    
    def __init__(self):
        """Initialize vector service"""
        self.client = get_qdrant_client()
        self.embedding_service = get_embedding_service()
        self.collection_name = settings.COLLECTION_NAME
    
    @with_db_retry()
    async def store_document_chunks(
        self,
        document_id: uuid.UUID,
        session_id: uuid.UUID,
        user_id: uuid.UUID,
        chunks: List[Dict[str, Any]]
    ) -> int:
        """
        Store document chunks as vectors in Qdrant
        
        Args:
            document_id: Document UUID
            session_id: Session UUID
            user_id: User UUID
            chunks: List of chunk dicts with 'text' and optional metadata
        
        Returns:
            Number of chunks stored
        
        Chunk format:
        {
            'text': 'chunk text content',
            'chunk_index': 0,
            'start_char': 0,
            'end_char': 500,
            'metadata': {...}
        }
        """
        if not chunks:
            return 0
        
        try:
            # Extract texts for embedding
            texts = [chunk.get('text', '') for chunk in chunks]
            
            # Generate embeddings (batched for efficiency)
            logger.info(f"Generating embeddings for {len(chunks)} chunks")
            embeddings = self.embedding_service.embed_batch(
                texts,
                batch_size=32,
                show_progress=False
            )
            
            # Create Qdrant points
            points = []
            for idx, (chunk, embedding) in enumerate(zip(chunks, embeddings)):
                point_id = str(uuid.uuid4())
                
                # Payload: metadata for filtering and retrieval
                payload = {
                    'document_id': str(document_id),
                    'session_id': str(session_id),
                    'user_id': str(user_id),
                    'chunk_index': chunk.get('chunk_index', idx),
                    'text': chunk.get('text', ''),
                    'start_char': chunk.get('start_char', 0),
                    'end_char': chunk.get('end_char', len(chunk.get('text', ''))),
                    'chunk_metadata': chunk.get('metadata', {}),
                }
                
                points.append(
                    PointStruct(
                        id=point_id,
                        vector=embedding,
                        payload=payload
                    )
                )
            
            # Upload to Qdrant (batched)
            logger.info(f"Uploading {len(points)} vectors to Qdrant")
            self.client.upsert(
                collection_name=self.collection_name,
                points=points,
                wait=True  # Wait for operation to complete
            )
            
            logger.info(f"Successfully stored {len(points)} chunks in Qdrant")
            return len(points)
            
        except Exception as e:
            logger.error(f"Failed to store document chunks: {e}")
            raise
    
    @with_db_retry()
    async def search(
        self,
        query: str,
        session_id: uuid.UUID,
        limit: int = 10,
        score_threshold: float = 0.5
    ) -> List[Dict[str, Any]]:
        """
        Semantic search for similar chunks
        
        Args:
            query: Search query text
            session_id: Session to search within
            limit: Max number of results
            score_threshold: Minimum similarity score (0-1)
        
        Returns:
            List of matching chunks with scores
        
        Result format:
        {
            'text': 'chunk text',
            'score': 0.85,
            'document_id': '...',
            'chunk_index': 0,
            'metadata': {...}
        }
        """
        try:
            # Generate query embedding
            query_embedding = self.embedding_service.embed_text(query)
            
            # Search in Qdrant with session filter
            results = self.client.search(
                collection_name=self.collection_name,
                query_vector=query_embedding,
                query_filter=Filter(
                    must=[
                        FieldCondition(
                            key="session_id",
                            match=MatchValue(value=str(session_id))
                        )
                    ]
                ),
                limit=limit,
                score_threshold=score_threshold,
                with_payload=True,
                with_vectors=False  # Don't return vectors (save bandwidth)
            )
            
            # Format results
            formatted_results = []
            for hit in results:
                formatted_results.append({
                    'text': hit.payload.get('text', ''),
                    'score': hit.score,
                    'document_id': hit.payload.get('document_id'),
                    'chunk_index': hit.payload.get('chunk_index', 0),
                    'start_char': hit.payload.get('start_char', 0),
                    'end_char': hit.payload.get('end_char', 0),
                    'metadata': hit.payload.get('chunk_metadata', {}),
                })
            
            logger.info(f"Search returned {len(formatted_results)} results for query: {query[:50]}...")
            return formatted_results
            
        except Exception as e:
            logger.error(f"Search failed: {e}")
            raise
    
    @with_db_retry()
    async def delete_document_vectors(
        self,
        document_id: uuid.UUID
    ) -> int:
        """
        Delete all vectors for a document
        
        Args:
            document_id: Document UUID
        
        Returns:
            Number of vectors deleted
        """
        try:
            # Delete by filter
            result = self.client.delete(
                collection_name=self.collection_name,
                points_selector=Filter(
                    must=[
                        FieldCondition(
                            key="document_id",
                            match=MatchValue(value=str(document_id))
                        )
                    ]
                ),
                wait=True
            )
            
            logger.info(f"Deleted vectors for document {document_id}")
            return 1  # Qdrant doesn't return count in delete response
            
        except Exception as e:
            logger.error(f"Failed to delete document vectors: {e}")
            raise
    
    @with_db_retry()
    async def delete_session_vectors(
        self,
        session_id: uuid.UUID
    ) -> int:
        """
        Delete all vectors for a session
        
        Args:
            session_id: Session UUID
        
        Returns:
            Number of vectors deleted
        """
        try:
            result = self.client.delete(
                collection_name=self.collection_name,
                points_selector=Filter(
                    must=[
                        FieldCondition(
                            key="session_id",
                            match=MatchValue(value=str(session_id))
                        )
                    ]
                ),
                wait=True
            )
            
            logger.info(f"Deleted vectors for session {session_id}")
            return 1
            
        except Exception as e:
            logger.error(f"Failed to delete session vectors: {e}")
            raise
    
    async def get_collection_stats(self) -> Dict[str, Any]:
        """
        Get statistics about the vector collection
        
        Returns:
            Dict with collection info
        """
        try:
            collection_info = self.client.get_collection(self.collection_name)
            
            return {
                'collection_name': self.collection_name,
                'vectors_count': collection_info.vectors_count,
                'points_count': collection_info.points_count,
                'indexed_vectors_count': collection_info.indexed_vectors_count,
                'status': collection_info.status,
            }
            
        except Exception as e:
            logger.error(f"Failed to get collection stats: {e}")
            return {}
