"""
Qdrant Vector Database Connection

Responsibilities:
1. Initialize Qdrant client
2. Create collections
3. Health checks
4. Connection pooling

Design Pattern: Singleton pattern for client
"""
from typing import Optional
from qdrant_client import QdrantClient
from qdrant_client.models import Distance, VectorParams, PointStruct
from loguru import logger

from app.core.config import settings

# Global Qdrant client instance
_qdrant_client: Optional[QdrantClient] = None


async def init_qdrant() -> None:
    """
    Initialize Qdrant client and create collections
    
    Collections:
    - document_chunks: Stores document chunk embeddings
    
    Vector Configuration:
    - Size: 384 (all-MiniLM-L6-v2 embeddings)
    - Distance: Cosine similarity
    """
    global _qdrant_client
    
    try:
        # Create Qdrant client
        _qdrant_client = QdrantClient(
            url=settings.QDRANT_URL,
            api_key=settings.QDRANT_API_KEY,
            timeout=30,
        )
        
        # Test connection
        collections = _qdrant_client.get_collections()
        logger.info(f"Connected to Qdrant: {len(collections.collections)} collections found")
        
        # Create document_chunks collection if not exists
        collection_name = settings.COLLECTION_NAME
        
        try:
            _qdrant_client.get_collection(collection_name)
            logger.info(f"Collection '{collection_name}' already exists")
        except Exception:
            # Collection doesn't exist, create it
            _qdrant_client.create_collection(
                collection_name=collection_name,
                vectors_config=VectorParams(
                    size=settings.VECTOR_SIZE,
                    distance=Distance.COSINE,
                )
            )
            logger.info(f"Created collection '{collection_name}'")
        
        logger.info("Qdrant initialization complete")
        
    except Exception as e:
        logger.error(f"Failed to initialize Qdrant: {e}")
        raise


async def close_qdrant() -> None:
    """Close Qdrant client connection"""
    global _qdrant_client
    
    if _qdrant_client:
        try:
            _qdrant_client.close()
            logger.info("Qdrant connection closed")
        except Exception as e:
            logger.warning(f"Error closing Qdrant: {e}")
        finally:
            _qdrant_client = None


def get_qdrant_client() -> QdrantClient:
    """
    Get Qdrant client instance
    
    Returns:
        QdrantClient instance
    
    Raises:
        RuntimeError: If client not initialized
    """
    if _qdrant_client is None:
        raise RuntimeError("Qdrant client not initialized. Call init_qdrant() first.")
    return _qdrant_client


async def health_check() -> bool:
    """
    Check if Qdrant is healthy
    
    Returns:
        True if healthy, False otherwise
    """
    try:
        client = get_qdrant_client()
        collections = client.get_collections()
        return True
    except Exception as e:
        logger.error(f"Qdrant health check failed: {e}")
        return False
