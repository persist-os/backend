"""
Unified Vector Search Service

Centralizes all vector search operations across the application following 
the clean patterns established in the crystal system.

Features:
- Embedding generation with memory management
- Vector similarity search across content types
- Batch operations for efficiency
- Resource cleanup and error handling
- Logging and metrics
"""

import asyncio
import gc
import logging
from typing import List, Dict, Any, Optional, Union
from dataclasses import dataclass
from collections import defaultdict
from app.convex_toolkit.api.vector_search_convex import (
    search_similar_content as convex_search_similar_content,
    generate_embedding as convex_generate_embedding,
    search_with_context_grading as convex_search_with_context_grading
)
from app.convex_toolkit.models.base import ConvexResponse
from .embedding_service import embedding_service, EmbeddingRequest
from app.utility.log_sanitizer import sanitize_user_id_for_log, sanitize_query

logger = logging.getLogger(__name__)


@dataclass
class VectorSearchRequest:
    """Structured request for vector search operations."""
    query: str
    user_id: str
    content_types: List[str] = None
    limit: int = 10
    threshold: float = 0.7
    include_metadata: bool = True


@dataclass
class VectorSearchResult:
    """Standardized result from vector search operations."""
    content_id: str
    content_type: str
    title: str
    content: str
    score: float
    metadata: Dict[str, Any] = None


@dataclass
class EmbeddingResult:
    """Result from embedding generation."""
    embedding: List[float]
    content_id: Optional[str] = None
    content_type: Optional[str] = None
    success: bool = True
    error: Optional[str] = None


class VectorSearchService:
    """
    Unified vector search service following crystal system patterns.
    
    Handles all vector search operations with proper resource management,
    error handling, and performance optimization.
    """
    
    def __init__(self, 
                 default_limit: int = 10,
                 default_threshold: float = 0.7,
                 batch_size: int = 20,
                 timeout_seconds: int = 30):
        """
        Initialize vector search service.
        
        Args:
            default_limit: Default number of results to return
            default_threshold: Default similarity threshold
            batch_size: Size for batch operations
            timeout_seconds: Timeout for individual operations
        """
        self.default_limit = default_limit
        self.default_threshold = default_threshold
        self.batch_size = batch_size
        self.timeout_seconds = timeout_seconds
        
        # Stats tracking
        self._stats = {
            "searches_performed": 0,
            "embeddings_generated": 0,
            "total_results_returned": 0,
            "errors_encountered": 0,
            "batch_operations": 0
        }
        
        logger.info(f"🔍 [VECTOR_SEARCH] Service initialized with limits={default_limit}, threshold={default_threshold}")

    async def search_similar_content(self, request: VectorSearchRequest) -> List[VectorSearchResult]:
        """
        Search for content similar to the query using vector embeddings.
        
        Args:
            request: Structured search request
            
        Returns:
            List of similar content results
        """
        try:
            self._stats["searches_performed"] += 1
            
            user_hash = sanitize_user_id_for_log(request.user_id)
            logger.info(f"🔍 [VECTOR_SEARCH] Searching (user_hash: {user_hash}, query: {sanitize_query(request.query)})")
            
            # Call convex vector search using proper wrapper
            convex_response = await asyncio.wait_for(
                convex_search_similar_content(
                    user_id=request.user_id,
                    query=request.query,
                    content_types=request.content_types or ["note", "crystal", "conversation"],
                    limit=request.limit or self.default_limit,
                    threshold=request.threshold or self.default_threshold,
                    include_metadata=request.include_metadata
                ),
                timeout=self.timeout_seconds
            )
            
            if not convex_response.success:
                logger.warning(f"🔍 [VECTOR_SEARCH] Convex search failed: {convex_response.error}")
                return []
            
            search_data = convex_response.data
            if not search_data or not isinstance(search_data, list):
                logger.warning(f"🔍 [VECTOR_SEARCH] No results returned for query")
                return []
            
            # Convert response to standardized results
            results = []
            for item in search_data:
                result = VectorSearchResult(
                    content_id=item.get("_id", ""),
                    content_type=item.get("contentType", "unknown"),
                    title=item.get("title", "Untitled"),
                    content=item.get("content", ""),
                    score=float(item.get("score", 0.0)),
                    metadata=item.get("metadata") if request.include_metadata else None
                )
                results.append(result)
            
            self._stats["total_results_returned"] += len(results)
            
            logger.info(f"🔍 [VECTOR_SEARCH] Found {len(results)} results with scores: {[f'{r.score:.3f}' for r in results[:3]]}")
            
            return results
            
        except asyncio.TimeoutError:
            self._stats["errors_encountered"] += 1
            logger.error(f"🔍 [VECTOR_SEARCH] Search timed out after {self.timeout_seconds}s")
            raise Exception(f"Vector search timed out")
        except Exception as e:
            self._stats["errors_encountered"] += 1
            logger.error(f"🔍 [VECTOR_SEARCH] Search failed: {str(e)}")
            raise Exception(f"Vector search failed: {str(e)}")

    async def generate_embedding(self, request: EmbeddingRequest) -> EmbeddingResult:
        """
        Generate embedding for text with proper error handling.
        
        Args:
            request: Embedding generation request
            
        Returns:
            Embedding result with error handling
        """
        try:
            self._stats["embeddings_generated"] += 1
            
            logger.debug(f"🔍 [VECTOR_SEARCH] Generating embedding for text length: {len(request.text)}")
            
            # Generate embedding using proper convex wrapper
            convex_response = await asyncio.wait_for(
                convex_generate_embedding(
                    text=request.text,
                    content_id=request.content_id,
                    content_type=request.content_type,
                    user_id=request.user_id
                ),
                timeout=self.timeout_seconds
            )
            
            if not convex_response.success:
                return EmbeddingResult(
                    embedding=[],
                    content_id=request.content_id,
                    content_type=request.content_type,
                    success=False,
                    error=convex_response.error
                )
            
            embedding_data = convex_response.data.get("embedding", [])
            return EmbeddingResult(
                embedding=embedding_data,
                content_id=request.content_id,
                content_type=request.content_type,
                success=True
            )
            
        except asyncio.TimeoutError:
            self._stats["errors_encountered"] += 1
            logger.error(f"🔍 [VECTOR_SEARCH] Embedding generation timed out")
            return EmbeddingResult(
                embedding=[],
                content_id=request.content_id,
                content_type=request.content_type,
                success=False,
                error="Embedding generation timed out"
            )
        except Exception as e:
            self._stats["errors_encountered"] += 1
            logger.error(f"🔍 [VECTOR_SEARCH] Embedding generation failed: {str(e)}")
            return EmbeddingResult(
                embedding=[],
                content_id=request.content_id,
                content_type=request.content_type,
                success=False,
                error=str(e)
            )

    async def batch_generate_embeddings(self, requests: List[EmbeddingRequest]) -> List[EmbeddingResult]:
        """
        Generate embeddings for multiple texts efficiently.
        
        Args:
            requests: List of embedding requests
            
        Returns:
            List of embedding results
        """
        try:
            self._stats["batch_operations"] += 1
            
            logger.info(f"🔍 [VECTOR_SEARCH] Batch generating {len(requests)} embeddings")
            
            results = []
            
            # Process in chunks to manage memory and API limits
            for i in range(0, len(requests), self.batch_size):
                chunk = requests[i:i + self.batch_size]
                
                # Generate embeddings for this chunk with small delays
                chunk_results = []
                for j, request in enumerate(chunk):
                    # Small delay to avoid overwhelming the API
                    if j > 0:
                        await asyncio.sleep(0.1)
                    
                    result = await self.generate_embedding(request)
                    chunk_results.append(result)
                
                results.extend(chunk_results)
                
                # Memory cleanup between chunks
                if i + self.batch_size < len(requests):
                    gc.collect()
                    await asyncio.sleep(0.2)  # Brief pause between chunks
            
            successful_count = sum(1 for r in results if r.success)
            logger.info(f"🔍 [VECTOR_SEARCH] Batch complete: {successful_count}/{len(results)} successful")
            
            return results
            
        except Exception as e:
            self._stats["errors_encountered"] += 1
            logger.error(f"🔍 [VECTOR_SEARCH] Batch embedding generation failed: {str(e)}")
            # Return error results for all requests
            return [
                EmbeddingResult(
                    embedding=[],
                    content_id=req.content_id,
                    content_type=req.content_type,
                    success=False,
                    error=str(e)
                )
                for req in requests
            ]

    async def search_with_context_grading(self, 
                                         request: VectorSearchRequest,
                                         grading_query: Optional[str] = None) -> Dict[str, Any]:
        """
        Perform vector search and grade results for relevance.
        
        Args:
            request: Vector search request
            grading_query: Optional different query for grading (defaults to search query)
            
        Returns:
            Dictionary with search results and grading metadata
        """
        try:
            # Perform vector search
            search_results = await self.search_similar_content(request)
            
            if not search_results:
                return {
                    "search_results": [],
                    "graded_results": [],
                    "grading_summary": {
                        "total_items": 0,
                        "relevant_items": 0,
                        "confidence_score": 0.0
                    }
                }
            
            # Prepare for context grading
            grading_query = grading_query or request.query
            vector_results_for_grading = [
                {
                    "title": result.title,
                    "contentType": result.content_type,
                    "content": result.content,
                    "score": result.score,
                    "_id": result.content_id
                }
                for result in search_results
            ]
            
            # Use integrated search with context grading
            convex_response = await convex_search_with_context_grading(
                user_id=request.user_id,
                query=grading_query,
                content_types=request.content_types or ["note", "crystal", "conversation"],
                limit=request.limit or self.default_limit,
                threshold=request.threshold or self.default_threshold
            )
            
            if not convex_response.success:
                raise Exception(f"Context grading failed: {convex_response.error}")
                
            grading_data = convex_response.data
            
            return {
                "search_results": search_results,
                "graded_results": grading_data.get("gradedResults", []),
                "grading_summary": grading_data.get("gradingSummary", {}),
                "metadata": {
                    "search_performed": True,
                    "grading_performed": True,
                    "original_results_count": len(search_results),
                    "graded_results_count": len(grading_data.get("gradedResults", []))
                }
            }
            
        except Exception as e:
            self._stats["errors_encountered"] += 1
            logger.error(f"🔍 [VECTOR_SEARCH] Search with grading failed: {str(e)}")
            raise Exception(f"Vector search with grading failed: {str(e)}")

    def get_service_stats(self) -> Dict[str, Any]:
        """Get service usage statistics."""
        return {
            **self._stats,
            "avg_results_per_search": (
                self._stats["total_results_returned"] / max(self._stats["searches_performed"], 1)
            ),
            "error_rate": (
                self._stats["errors_encountered"] / max(
                    self._stats["searches_performed"] + self._stats["embeddings_generated"], 1
                )
            )
        }

    def reset_stats(self):
        """Reset service statistics."""
        for key in self._stats:
            self._stats[key] = 0
        logger.info("🔍 [VECTOR_SEARCH] Service statistics reset")

    async def health_check(self) -> Dict[str, Any]:
        """
        Perform a basic health check of vector search capabilities.
        
        Returns:
            Health status and basic metrics
        """
        try:
            # Simple test embedding
            test_request = EmbeddingRequest(text="health check test")
            test_result = await self.generate_embedding(test_request)
            
            return {
                "status": "healthy" if test_result.success else "degraded",
                "embedding_service": "available" if test_result.success else "unavailable",
                "error": test_result.error if not test_result.success else None,
                "stats": self.get_service_stats()
            }
            
        except Exception as e:
            return {
                "status": "unhealthy",
                "embedding_service": "error",
                "error": str(e),
                "stats": self.get_service_stats()
            }


# Global service instance following crystal system pattern
vector_search_service = VectorSearchService()


# Convenience functions for backward compatibility
async def search_similar_content(user_id: str, query: str, 
                                content_types: List[str] = None,
                                limit: int = 10, 
                                threshold: float = 0.7) -> List[VectorSearchResult]:
    """Convenience function for simple vector search."""
    request = VectorSearchRequest(
        query=query,
        user_id=user_id,
        content_types=content_types,
        limit=limit,
        threshold=threshold
    )
    return await vector_search_service.search_similar_content(request)


async def generate_text_embedding(text: str) -> List[float]:
    """Convenience function for simple embedding generation."""
    request = EmbeddingRequest(text=text)
    result = await vector_search_service.generate_embedding(request)
    if result.success:
        return result.embedding
    else:
        raise Exception(f"Embedding generation failed: {result.error}")
