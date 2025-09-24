"""
Shared Services Module

Contains unified services that can be used across different agents and components.
These services follow clean patterns established in the crystal system.
"""

from .vector_search_service import (
    vector_search_service,
    VectorSearchService,
    VectorSearchRequest,
    VectorSearchResult,
    search_similar_content
)

from .embedding_service import (
    embedding_service,
    EmbeddingService,
    EmbeddingRequest,
    EmbeddingResult,
    generate_text_embedding,
    generate_content_embedding,
    batch_generate_content_embeddings
)

__all__ = [
    # Vector Search Service
    "vector_search_service",
    "VectorSearchService", 
    "VectorSearchRequest",
    "VectorSearchResult",
    "search_similar_content",
    
    # Embedding Service
    "embedding_service",
    "EmbeddingService",
    "EmbeddingRequest", 
    "EmbeddingResult",
    "generate_text_embedding",
    "generate_content_embedding",
    "batch_generate_content_embeddings"
]
