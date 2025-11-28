"""
Unified Embedding Service

Handles all embedding generation and management in the backend,
following the clean patterns established in the crystal system.

Features:
- Direct Google API integration (no Convex middleman)
- Batch embedding generation
- Smart content preprocessing
- Memory management and error handling
- Integration with VectorSearchService
"""

import asyncio
import aiohttp
import logging
import gc
from typing import List, Dict, Any, Optional, Union
from dataclasses import dataclass
import json
import os

from app.convex_toolkit.api.vector_search_convex import (
    mutate_vector_search_data
)
from app.convex_toolkit.models.base import ConvexResponse
from app.services.safeguard_service import get_safeguard_service

logger = logging.getLogger(__name__)

# Google Gemini API configuration - use centralized config
from app.config import GOOGLE_API_KEY as CONFIG_GOOGLE_API_KEY, GOOGLE_EMBEDDING_URL
GOOGLE_API_URL = GOOGLE_EMBEDDING_URL
MAX_CONTENT_BYTES = 30000  # Conservative limit for Google API
MAX_RETRIES = 3


@dataclass
class EmbeddingRequest:
    """Structured request for embedding generation."""
    text: str
    content_id: Optional[str] = None
    content_type: Optional[str] = None
    user_id: Optional[str] = None
    title: Optional[str] = None


@dataclass 
class EmbeddingResult:
    """Result of embedding generation."""
    embedding: List[float]
    content_id: Optional[str] = None
    content_type: Optional[str] = None
    success: bool = True
    error: Optional[str] = None
    text_length: int = 0
    processing_time_ms: int = 0


class EmbeddingService:
    """Unified embedding generation and management service."""
    
    def __init__(self):
        self.api_key = CONFIG_GOOGLE_API_KEY or os.getenv("GOOGLE_API_KEY")
        if not self.api_key:
            logger.error("GOOGLE_API_KEY not found in environment variables")
            raise ValueError("GOOGLE_API_KEY environment variable is required")
        
        # Lazy initialization: Create connector only when needed (avoids event loop requirement at import time)
        # This allows the service to be imported in scripts without an event loop running
        self._connector: Optional[aiohttp.TCPConnector] = None
        self._connector_lock = asyncio.Lock()
        
        self.session: Optional[aiohttp.ClientSession] = None
        self._session_lock = asyncio.Lock()
        
        logger.info("EmbeddingService initialized (connector will be created lazily)")
    
    async def _get_connector(self) -> aiohttp.TCPConnector:
        """Get or create connector with proper configuration (lazy initialization)."""
        async with self._connector_lock:
            if self._connector is None or self._connector.closed:
                # Create connector with proper configuration (LAW IX: HTTP Client Singleton Pattern)
                self._connector = aiohttp.TCPConnector(
                    limit=100,  # Connection pool limit
                    limit_per_host=10,  # Per-host limit
                    ttl_dns_cache=300,  # DNS cache TTL
                    force_close=False,  # Keep connections alive
                    enable_cleanup_closed=True  # Clean up closed connections
                )
        return self._connector
    
    async def _get_session(self) -> aiohttp.ClientSession:
        """Get or create HTTP session with proper configuration (thread-safe)."""
        async with self._session_lock:
            if self.session is None or self.session.closed:
                # Get connector (lazy initialization)
                connector = await self._get_connector()
                
                timeout = aiohttp.ClientTimeout(total=30, connect=10)
                
                # CRITICAL: Pass connector_owner=False to indicate external management (LAW IX)
                self.session = aiohttp.ClientSession(
                    timeout=timeout,
                    headers={"Content-Type": "application/json"},
                    connector=connector,
                    connector_owner=False  # Tell aiohttp we manage lifecycle externally
                )
        return self.session
    
    async def cleanup(self):
        """Cleanup resources."""
        if self.session and not self.session.closed:
            await self.session.close()
        
        # Close the connector (LAW IX: HTTP Client Singleton Pattern)
        if self._connector and not self._connector.closed:
            await self._connector.close()
        
        gc.collect()
    
    def _preprocess_content(self, text: str, content_type: str = "generic") -> str:
        """
        Preprocess content for optimal embedding generation.
        
        Args:
            text: Raw text content
            content_type: Type of content (note, crystal, conversation, etc.)
            
        Returns:
            Processed text optimized for embedding
        """
        if not text or not text.strip():
            raise ValueError("Cannot process empty text")
        
        processed_text = text.strip()
        
        # Content type specific preprocessing
        if content_type == "crystal":
            # For crystal shards, preserve exact quotes but limit length
            if len(processed_text) > 3000:
                processed_text = processed_text[:3000] + "..."
        elif content_type == "note":
            # For notes, preserve structure but limit length
            if len(processed_text) > 3000:
                processed_text = processed_text[:3000] + "..."
        elif content_type == "conversation":
            # For conversations, keep recent content
            if len(processed_text) > 2500:
                processed_text = processed_text[:2500] + "..."
        
        # Ensure we don't exceed Google API byte limits
        text_bytes = len(processed_text.encode('utf-8'))
        if text_bytes > MAX_CONTENT_BYTES:
            logger.warning(f"Content too large ({text_bytes} bytes), truncating")
            
            # Binary search for optimal truncation point
            start, end = 0, len(processed_text)
            best_length = 0
            
            while start <= end:
                mid = (start + end) // 2
                test_text = processed_text[:mid]
                test_bytes = len(test_text.encode('utf-8'))
                
                if test_bytes <= MAX_CONTENT_BYTES:
                    best_length = mid
                    start = mid + 1
                else:
                    end = mid - 1
            
            processed_text = processed_text[:best_length] + "..."
            final_bytes = len(processed_text.encode('utf-8'))
            logger.info(f"Truncated to {best_length} chars, {final_bytes} bytes")
        
        return processed_text
    
    async def generate_embedding(self, request: EmbeddingRequest) -> EmbeddingResult:
        """
        Generate embedding for a single text.
        
        Args:
            request: EmbeddingRequest with text and metadata
            
        Returns:
            EmbeddingResult with embedding vector or error
        """
        start_time = asyncio.get_event_loop().time()
        
        try:
            # Preprocess content
            processed_text = self._preprocess_content(
                request.text, 
                request.content_type or "generic"
            )
            
            # Generate embedding via Google API
            embedding = await self._call_google_api(processed_text)
            processing_time = int((asyncio.get_event_loop().time() - start_time) * 1000)
            
            logger.info(f"[EmbeddingService] Generated {request.content_type} embedding - {len(embedding)}d - {processing_time}ms")
            
            return EmbeddingResult(
                embedding=embedding,
                content_id=request.content_id,
                content_type=request.content_type,
                success=True,
                text_length=len(processed_text),
                processing_time_ms=processing_time
            )
            
        except Exception as e:
            processing_time = int((asyncio.get_event_loop().time() - start_time) * 1000)
            logger.error(f"[EmbeddingService] Failed - {request.content_type} - {str(e)}", exc_info=True)
            return EmbeddingResult(
                embedding=[],
                content_id=request.content_id,
                content_type=request.content_type,
                success=False,
                error=str(e),
                processing_time_ms=processing_time
            )
    
    async def _call_google_api(self, text: str) -> List[float]:
        """
        Call Google's embedding API with proper error handling and retries.
        
        Args:
            text: Preprocessed text to embed
            
        Returns:
            Embedding vector as list of floats
            
        Raises:
            Exception: If API call fails after all retries
        """
        url = f"{GOOGLE_API_URL}?key={self.api_key[:10]}..."
        
        request_body = {
            "model": "models/text-embedding-004",
            "content": {"parts": [{"text": text}]},
            "taskType": "RETRIEVAL_DOCUMENT"
        }
        
        # Use USS for retry logic (migrated from manual retry loop)
        safeguard_service = await get_safeguard_service()
        
        async def make_api_request():
            """Execute Google API request - raises exception on retryable errors."""
            session = await self._get_session()
            
            async with session.post(f"{GOOGLE_API_URL}?key={self.api_key}", json=request_body) as response:
                if response.status == 200:
                    data = await response.json()
                    
                    if not data.get("embedding") or not data["embedding"].get("values"):
                        raise ValueError("Invalid response structure from Google API")
                    
                    return data["embedding"]["values"]
                
                # Handle errors
                error_text = await response.text()
                error_msg = f"Google API error {response.status}: {error_text}"
                
                # Determine if retryable (5xx server errors or 429 rate limiting)
                if response.status >= 500 or response.status == 429:
                    # Raise exception to trigger retry
                    raise Exception(error_msg)
                
                # Non-retryable error (4xx except 429)
                raise Exception(error_msg)
        
        # Use USS retry with embedding-specific config (3 retries, 2^attempt backoff)
        try:
            return await safeguard_service.with_retry(
                make_api_request,
                max_retries=MAX_RETRIES,
                base_delay=1.0,  # Base delay (will be 2^attempt in exponential backoff)
                max_delay=10.0,  # Cap at 10s
                jitter=False,  # Disable jitter for embedding API (2^attempt only)
                operation_type="embedding_api"  # Uses embedding-specific config
            )
        except Exception as e:
        # All retries failed
            raise Exception(f"Failed to generate embedding after all retries: {str(e)}")
    
    async def batch_generate_embeddings(
        self, 
        requests: List[EmbeddingRequest],
        max_concurrent: int = 3
    ) -> List[EmbeddingResult]:
        """
        Generate embeddings for multiple texts with concurrency control.
        
        Args:
            requests: List of EmbeddingRequests
            max_concurrent: Maximum concurrent API calls
            
        Returns:
            List of EmbeddingResults in same order as requests
        """
        if not requests:
            return []
        
        # Limit batch size for memory management
        if len(requests) > 20:
            logger.warning(f"Large batch ({len(requests)} items), limiting to 20")
            requests = requests[:20]
        
        # Use USS for concurrency control (migrated from asyncio.Semaphore)
        safeguard_service = await get_safeguard_service()
        max_concurrent_limit = min(max_concurrent, 5)  # Cap at 5
        
        async def generate_with_uss(req: EmbeddingRequest) -> EmbeddingResult:
            # Use USS concurrency control (preserves semaphore behavior)
            return await safeguard_service.with_concurrency_limit(
                lambda: self.generate_embedding(req),
                limit_key="embedding_batch",
                max_concurrent=max_concurrent_limit
            )
        
        logger.info(f"Starting batch embedding generation for {len(requests)} items")
        
        # Process all requests concurrently (USS handles concurrency limit internally)
        results = await asyncio.gather(
            *[generate_with_uss(req) for req in requests],
            return_exceptions=True
        )
        
        # Convert exceptions to failed results
        final_results = []
        for i, result in enumerate(results):
            if isinstance(result, Exception):
                final_results.append(EmbeddingResult(
                    embedding=[],
                    content_id=requests[i].content_id,
                    content_type=requests[i].content_type,
                    success=False,
                    error=str(result)
                ))
            else:
                final_results.append(result)
        
        successful = sum(1 for r in final_results if r.success)
        logger.info(f"Batch completed: {successful}/{len(requests)} successful")
        
        return final_results
    
    async def generate_and_store_embedding(
        self,
        user_id: str,
        content_id: str,
        content_type: str,
        title: str,
        content: str,
        metadata: Dict[str, Any] = None
    ) -> ConvexResponse:
        """
        Generate embedding and store it in the database.
        
        Args:
            user_id: User ID for data isolation
            content_id: Unique content identifier
            content_type: Type of content (note, crystal, conversation)
            title: Content title
            content: Content text
            metadata: Additional metadata
            
        Returns:
            ConvexResponse with operation result
        """
        try:
            # Generate embedding
            request = EmbeddingRequest(
                text=content,
                content_id=content_id,
                content_type=content_type,
                user_id=user_id,
                title=title
            )
            
            result = await self.generate_embedding(request)
            
            if not result.success:
                return ConvexResponse.error_response(f"Failed to generate embedding: {result.error}")
            
            # Validate required fields before storing
            if not title or not title.strip():
                logger.error(f"[EmbeddingService] ❌ Empty title provided for {content_type} {content_id}")
                return ConvexResponse.error_response("Title cannot be empty for embedding storage")
            
            if not content or not content.strip():
                logger.error(f"[EmbeddingService] ❌ Empty content provided for {content_type} {content_id}")
                return ConvexResponse.error_response("Content cannot be empty for embedding storage")
            
            # Store in database via Convex
            logger.info(f"[EmbeddingService] 🔄 Storing embedding for {content_type} {content_id}")
            logger.info(f"[EmbeddingService] Embedding dimension: {len(result.embedding)}")
            logger.info(f"[EmbeddingService] Content preview: {content[:100]}...")
            logger.info(f"[EmbeddingService] Title: {title}")
            
            store_response = await mutate_vector_search_data(
                operation="create_embedding_record",
                user_id=user_id,
                contentId=content_id,
                contentType=content_type,
                embedding=result.embedding,
                title=title.strip(),
                content=content.strip(),
                metadata=metadata or {}
            )
            
            logger.info(f"[EmbeddingService] Store response: success={store_response.success}, error={store_response.error}")
            if store_response.data:
                logger.info(f"[EmbeddingService] Store response data: {store_response.data}")
            
            if store_response.success:
                embedding_id = store_response.data.get("id") if store_response.data else None
                logger.info(f"[EmbeddingService] Stored {content_type} - ID: {embedding_id}")
                return ConvexResponse.success_response({
                    "embeddingId": embedding_id,
                    "contentId": content_id,
                    "dimension": len(result.embedding),
                    "processingTimeMs": result.processing_time_ms
                })
            else:
                error_msg = store_response.error or "Failed to store embedding"
                logger.error(f"[EmbeddingService] Storage failed: {error_msg}")
                return ConvexResponse.error_response(error_msg)
                
        except Exception as e:
            logger.error(f"[EmbeddingService] Operation failed: {str(e)}", exc_info=True)
            return ConvexResponse.error_response(f"Embedding operation failed: {str(e)}")
    
    async def get_embeddings_by_content_ids(
        self,
        user_id: str,
        content_type: str,
        content_ids: List[str]
    ) -> ConvexResponse:
        """
        Get existing embeddings by content IDs.
        
        Used by clustering to reuse pre-computed shard embeddings instead of regenerating them.
        
        Args:
            user_id: User ID for data isolation
            content_type: Type of content (shard, crystal, note, conversation)
            content_ids: List of content IDs to fetch embeddings for
            
        Returns:
            ConvexResponse with list of embeddings
        """
        try:
            from app.convex_toolkit.api.vector_search_convex import get_vector_search_data
            
            response = await get_vector_search_data(
                operation="get_by_content_ids",
                user_id=user_id,
                contentType=content_type,
                contentIds=content_ids
            )
            
            return response
            
        except Exception as e:
            logger.error(f"[EmbeddingService] Failed to get embeddings by content IDs: {str(e)}")
            return ConvexResponse.error_response(f"Failed to get embeddings by content IDs: {str(e)}")

    def get_stats(self) -> Dict[str, Any]:
        """Get service statistics."""
        return {
            "session_active": self.session is not None and not self.session.closed,
            "api_key_configured": bool(self.api_key)
        }


# Global service instance
embedding_service = EmbeddingService()


# Convenience functions for easy access
async def generate_text_embedding(text: str, content_type: str = "generic") -> EmbeddingResult:
    """Generate embedding for raw text."""
    request = EmbeddingRequest(text=text, content_type=content_type)
    return await embedding_service.generate_embedding(request)


async def generate_content_embedding(
    user_id: str,
    content_id: str, 
    content_type: str,
    title: str,
    content: str,
    store_in_db: bool = True,
    metadata: Dict[str, Any] = None
) -> ConvexResponse:
    """Generate and optionally store content embedding."""
    if store_in_db:
        return await embedding_service.generate_and_store_embedding(
            user_id, content_id, content_type, title, content, metadata
        )
    else:
        request = EmbeddingRequest(
            text=content,
            content_id=content_id,
            content_type=content_type,
            user_id=user_id,
            title=title
        )
        result = await embedding_service.generate_embedding(request)
        
        if result.success:
            return ConvexResponse.success_response({
                "embedding": result.embedding,
                "contentId": content_id,
                "dimension": len(result.embedding)
            })
        else:
            return ConvexResponse.error_response(result.error)


async def batch_generate_content_embeddings(
    user_id: str,
    content_items: List[Dict[str, Any]],
    max_concurrent: int = 3
) -> ConvexResponse:
    """Generate embeddings for multiple content items."""
    try:
        requests = [
            EmbeddingRequest(
                text=item["content"],
                content_id=item["contentId"],
                content_type=item.get("contentType", "generic"),
                user_id=user_id,
                title=item.get("title", "")
            )
            for item in content_items
        ]
        
        results = await embedding_service.batch_generate_embeddings(requests, max_concurrent)
        
        successful_results = [r for r in results if r.success]
        failed_results = [r for r in results if not r.success]
        
        return ConvexResponse.success_response({
            "results": results,
            "totalItems": len(content_items),
            "successfulItems": len(successful_results),
            "failedItems": len(failed_results),
            "successRate": len(successful_results) / len(content_items) if content_items else 0
        })
        
    except Exception as e:
        logger.error(f"Batch embedding generation failed: {str(e)}")
        return ConvexResponse.error_response(f"Batch operation failed: {str(e)}")
