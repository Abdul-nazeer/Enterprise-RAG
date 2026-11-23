"""
Embedding Service - Text to Vector Conversion

Uses sentence-transformers for local embedding generation
Model: all-MiniLM-L6-v2 (384 dimensions, fast, good quality)

Responsibilities:
1. Load and cache embedding model
2. Generate embeddings for text chunks
3. Batch processing for efficiency
4. Handle errors gracefully

Design Pattern: Singleton for model caching
"""
from typing import List, Optional
import numpy as np
from sentence_transformers import SentenceTransformer
from loguru import logger

from app.core.config import settings

# Global model instance (cached)
_embedding_model: Optional[SentenceTransformer] = None


class EmbeddingService:
    """
    Service for generating text embeddings
    
    Features:
    - Local embedding generation (no API calls)
    - Model caching for performance
    - Batch processing support
    - Automatic normalization
    
    Model: all-MiniLM-L6-v2
    - Size: 384 dimensions
    - Speed: ~14k sentences/sec on CPU
    - Quality: Good for semantic search
    - License: Apache 2.0 (commercial friendly)
    """
    
    def __init__(self):
        """Initialize embedding service"""
        self.model = self._get_model()
    
    @staticmethod
    def _get_model() -> SentenceTransformer:
        """
        Get or load embedding model (cached)
        
        Uses global cache to avoid reloading model
        Model loaded once and reused across requests
        
        Returns:
            SentenceTransformer model instance
        """
        global _embedding_model
        
        if _embedding_model is None:
            logger.info(f"Loading embedding model: {settings.EMBEDDING_MODEL}")
            
            try:
                _embedding_model = SentenceTransformer(
                    settings.EMBEDDING_MODEL,
                    device=settings.EMBEDDING_DEVICE
                )
                logger.info(
                    f"Embedding model loaded successfully "
                    f"(device: {settings.EMBEDDING_DEVICE}, "
                    f"dimensions: {_embedding_model.get_sentence_embedding_dimension()})"
                )
            except Exception as e:
                logger.error(f"Failed to load embedding model: {e}")
                raise
        
        return _embedding_model
    
    def embed_text(self, text: str) -> List[float]:
        """
        Generate embedding for single text
        
        Args:
            text: Text to embed
        
        Returns:
            List of floats (embedding vector)
        
        Time Complexity: O(n) where n = text length
        """
        if not text or not text.strip():
            # Return zero vector for empty text
            return [0.0] * settings.VECTOR_SIZE
        
        try:
            # Generate embedding
            embedding = self.model.encode(
                text,
                convert_to_numpy=True,
                normalize_embeddings=True  # L2 normalization
            )
            
            return embedding.tolist()
            
        except Exception as e:
            logger.error(f"Failed to generate embedding: {e}")
            raise
    
    def embed_batch(
        self,
        texts: List[str],
        batch_size: int = 32,
        show_progress: bool = False
    ) -> List[List[float]]:
        """
        Generate embeddings for multiple texts (batched for efficiency)
        
        Args:
            texts: List of texts to embed
            batch_size: Batch size for processing
            show_progress: Show progress bar
        
        Returns:
            List of embedding vectors
        
        Performance:
        - Batch processing is 10-100x faster than individual
        - Optimal batch_size depends on available memory
        - CPU: 16-32, GPU: 64-128
        
        Time Complexity: O(n*m) where n = num texts, m = avg length
        """
        if not texts:
            return []
        
        try:
            # Filter out empty texts but remember their positions
            non_empty_texts = []
            non_empty_indices = []
            
            for i, text in enumerate(texts):
                if text and text.strip():
                    non_empty_texts.append(text)
                    non_empty_indices.append(i)
            
            # Generate embeddings for non-empty texts
            if non_empty_texts:
                embeddings = self.model.encode(
                    non_empty_texts,
                    batch_size=batch_size,
                    convert_to_numpy=True,
                    normalize_embeddings=True,
                    show_progress_bar=show_progress
                )
            else:
                embeddings = np.array([])
            
            # Build result with zero vectors for empty texts
            result = []
            embedding_idx = 0
            zero_vector = [0.0] * settings.VECTOR_SIZE
            
            for i in range(len(texts)):
                if i in non_empty_indices:
                    result.append(embeddings[embedding_idx].tolist())
                    embedding_idx += 1
                else:
                    result.append(zero_vector)
            
            return result
            
        except Exception as e:
            logger.error(f"Failed to generate batch embeddings: {e}")
            raise
    
    def compute_similarity(
        self,
        embedding1: List[float],
        embedding2: List[float]
    ) -> float:
        """
        Compute cosine similarity between two embeddings
        
        Args:
            embedding1: First embedding vector
            embedding2: Second embedding vector
        
        Returns:
            Similarity score between -1 and 1 (higher = more similar)
        
        Note: Assumes embeddings are already normalized
        """
        try:
            # Convert to numpy arrays
            vec1 = np.array(embedding1)
            vec2 = np.array(embedding2)
            
            # Cosine similarity (dot product for normalized vectors)
            similarity = np.dot(vec1, vec2)
            
            return float(similarity)
            
        except Exception as e:
            logger.error(f"Failed to compute similarity: {e}")
            return 0.0
    
    def get_model_info(self) -> dict:
        """
        Get information about the embedding model
        
        Returns:
            Dict with model metadata
        """
        return {
            "model_name": settings.EMBEDDING_MODEL,
            "dimensions": self.model.get_sentence_embedding_dimension(),
            "device": str(self.model.device),
            "max_sequence_length": self.model.max_seq_length,
            "tokenizer": self.model.tokenizer.__class__.__name__,
        }


# Singleton instance
_embedding_service: Optional[EmbeddingService] = None


def get_embedding_service() -> EmbeddingService:
    """
    Get singleton embedding service instance
    
    Returns:
        EmbeddingService instance
    """
    global _embedding_service
    
    if _embedding_service is None:
        _embedding_service = EmbeddingService()
    
    return _embedding_service
