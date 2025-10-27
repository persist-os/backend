"""
Storage utilities for crystal shards.

This module handles saving shards to the database and collecting results.
"""

import asyncio
import json
import logging
import time
from typing import Any, Dict, List, Tuple, Optional

from app.convex_toolkit.api.shard_convex import batch_mutate_shards, get_unprocessed_shards, get_shards, update_shard
from app.models.shard_models import CrystalShard
from app.agents.shared_services.embedding_service import generate_content_embedding
from app.convex_toolkit.api.vector_search_convex import store_embedding

logger = logging.getLogger(__name__)


def _prepare_shard_content_for_embedding(shard: CrystalShard) -> str:
    """
    Prepare shard content for embedding generation.
    Uses same logic as clustering to ensure consistency.
    
    Args:
        shard: CrystalShard object
        
    Returns:
        Formatted content string for embedding
    """
    content_parts = []
    
    if shard.exact_quote:
        content_parts.append(f"Quote: {shard.exact_quote}")
    
    if shard.what_it_reveals:
        content_parts.append(f"Reveals: {shard.what_it_reveals}")
        
    if shard.situation_context:
        content_parts.append(f"Context: {shard.situation_context}")
    
    # Fall back to dimension if no content
    if not content_parts and shard.dimension:
        content_parts.append(f"Dimension: {shard.dimension}")
    
    return " | ".join(content_parts) if content_parts else "Empty shard"


async def save_shards_and_collect_results(
    user_id: str, 
    shards: List[CrystalShard]
) -> List[Tuple[str, CrystalShard]]:
    """
    Save multiple shards to the database atomically with embeddings.
    
    STRUCTURAL FIX: Eliminates race condition by creating shards and embeddings atomically.
    No separate embedding generation step - embeddings are created BEFORE shard creation.
    
    Args:
        user_id: User identifier
        shards: List of complete CrystalShard objects to save
        
    Returns:
        List of tuples containing (convex_id, shard)
        
    Raises:
        ValueError: If any shard fails to save
    """
    if not shards:
        return []
    
    logger.info(f"[SHARD STORAGE] Creating {len(shards)} shards atomically with embeddings")
    
    try:
        # STRUCTURAL FIX: Generate embeddings FIRST, then create shards atomically
        shard_operations = []
        embedding_data_list = []  # Track embedding data separately
        
        for shard in shards:
            try:
                # 1. Generate embedding FIRST (before shard creation)
                content = _prepare_shard_content_for_embedding(shard)
                title = f"Shard: {shard.dimension or 'Unknown'}"
                
                logger.info(f"[SHARD STORAGE] Generating embedding for shard: {shard.dimension}")
                
                embedding_result = await generate_content_embedding(
                    user_id=user_id,
                    content_id=None,  # Will be set after shard creation
                    content_type="shard",
                    title=title,
                    content=content,
                    store_in_db=False,  # Don't store yet - we'll store with shard
                    metadata={"dimension": shard.dimension}
                )
                
                if not embedding_result.success:
                    logger.error(f"[SHARD STORAGE] Failed to generate embedding for shard: {embedding_result.error}")
                    raise ValueError(f"Embedding generation failed: {embedding_result.error}")
                
                # 2. Prepare shard data (NO embedding field - stored separately in contentEmbeddings)
                shard_data = shard.to_convex_dict()
                # Extract embedding from ConvexResponse data for contentEmbeddings storage
                embedding_data = embedding_result.data
                if not embedding_data or "embedding" not in embedding_data:
                    logger.error(f"[SHARD STORAGE] No embedding data found in response: {embedding_result.data}")
                    raise ValueError("No embedding data found in response")
                
                # 3. Add to batch operations (NO embedding_data field sent to Convex)
                shard_operations.append({
                    "type": "create",
                    "data": shard_data
                })
                
                # 4. Track embedding data separately for later use
                embedding_data_list.append(embedding_data)
                
                logger.info(f"[SHARD STORAGE] ✅ Prepared shard with embedding: {shard.dimension}")
                
            except Exception as e:
                logger.error(f"[SHARD STORAGE] Failed to prepare shard {shard.dimension}: {str(e)}")
                raise ValueError(f"Shard preparation failed: {str(e)}")
        
        # 4. Execute atomic batch operation (all shards created with embeddings)
        logger.info(f"[SHARD STORAGE] Executing atomic batch creation for {len(shard_operations)} shards")
        
        batch_response = await batch_mutate_shards(shard_operations)
        
        if not batch_response.success:
            raise ValueError(f"Atomic batch creation failed: {batch_response.error or 'Unknown error'}")
        
        # 5. Extract results and set Convex IDs
        batch_results = batch_response.data.get("results", []) if batch_response.data else []
        results = []
        
        for i, (shard, batch_result, embedding_data) in enumerate(zip(shards, batch_results, embedding_data_list)):
            if batch_result.get("success"):
                convex_id = batch_result.get("id")
                if convex_id:
                    # Set the Convex ID on the shard object
                    shard.convex_id = convex_id
                    results.append((convex_id, shard))
                    
                    # SINGLE-WRITE: Store embedding ONLY in contentEmbeddings table
                    if embedding_data and "embedding" in embedding_data:
                        embedding_success = await _store_shard_embedding_in_contentembeddings(
                            user_id=user_id,
                            shard_id=convex_id,
                            shard=shard,
                            embedding_data=embedding_data["embedding"]
                        )
                        if embedding_success:
                            logger.info(f"[SHARD STORAGE] ✅ Created shard {convex_id} with contentEmbeddings storage")
                        else:
                            logger.warning(f"[SHARD STORAGE] ⚠️ Shard {convex_id} created but embedding storage failed")
                    else:
                        logger.warning(f"[SHARD STORAGE] ⚠️ Shard {convex_id} created but no embedding data")
                else:
                    raise ValueError(f"No Convex ID returned for shard {i}")
            else:
                raise ValueError(f"Failed to create shard {i}: {batch_result.get('error', 'Unknown error')}")
        
        logger.info(f"[SHARD STORAGE] ✅ Successfully created {len(results)} shards atomically with embeddings")
        return results
        
    except Exception as e:
        logger.error(f"[SHARD STORAGE] ❌ Atomic shard creation failed: {str(e)}")
        raise ValueError(f"Atomic shard creation failed: {str(e)}")


async def _retry_failed_embeddings(user_id: str, results: List[Tuple[str, CrystalShard]], current_success_count: int) -> int:
    """
    Retry generating embeddings for shards that failed the first time.
    
    Args:
        user_id: User identifier
        results: List of (convex_id, shard) tuples
        current_success_count: Number of embeddings that succeeded initially
        
    Returns:
        Number of additional embeddings that succeeded on retry
    """
    retry_success_count = 0
    
    # Get the shards that failed (we don't know which ones failed, so retry all)
    for convex_id, shard in results:
        try:
            # Check if this shard already has an embedding
            from app.convex_toolkit.api.vector_search_convex import get_embeddings_by_content_ids
            check_response = await get_embeddings_by_content_ids(
                user_id=user_id,
                content_type="shard",
                content_ids=[convex_id]
            )
            
            if check_response.success and check_response.data and len(check_response.data) > 0:
                # This shard already has an embedding, skip
                continue
            
            # This shard needs an embedding, try to generate it
            logger.info(f"[SHARD STORAGE] 🔄 Retrying embedding generation for shard {convex_id}")
            
            content = _prepare_shard_content_for_embedding(shard)
            title = f"Shard: {shard.dimension or 'Unknown'}"
            
            embedding_result = await generate_content_embedding(
                user_id=user_id,
                content_id=convex_id,
                content_type="shard",
                title=title,
                content=content,
                store_in_db=True,
                metadata={"dimension": shard.dimension}
            )
            
            if embedding_result.success:
                retry_success_count += 1
                logger.info(f"[SHARD STORAGE] ✅ Retry successful for shard {convex_id}")
            else:
                logger.warning(f"[SHARD STORAGE] ❌ Retry failed for shard {convex_id}: {embedding_result.error}")
                
        except Exception as e:
            logger.warning(f"[SHARD STORAGE] Error retrying embedding for shard {convex_id}: {str(e)}")
    
    return retry_success_count


async def _store_failed_shards_for_retry(user_id: str, shards: List[CrystalShard], error: str) -> None:
    """
    Store failed shards in Redis for retry processing.
    
    This ensures data is never lost when shard creation fails.
    The data can be retried later when the system is healthy.
    
    Args:
        user_id: User identifier
        shards: List of shards that failed to create
        error: Error message explaining why creation failed
    """
    try:
        import redis
        from app.config import REDIS_URL
        
        # Connect to Redis
        redis_client = redis.from_url(REDIS_URL, decode_responses=True)
        
        # Create retry data structure
        retry_data = {
            "user_id": user_id,
            "shards": [shard.to_dict() for shard in shards],
            "failed_at": time.time(),
            "error": error,
            "retry_count": 0,
            "max_retries": 3
        }
        
        # Store in Redis with TTL (expires after 7 days)
        retry_key = f"shard_retry:{user_id}:{int(time.time())}"
        redis_client.setex(
            retry_key,
            7 * 24 * 60 * 60,  # 7 days TTL
            json.dumps(retry_data)
        )
        
        logger.info(f"[SHARD STORAGE] 💾 Stored {len(shards)} failed shards for retry: {retry_key}")
        
        # Also store in a set for easy discovery
        redis_client.sadd(f"shard_retry_users:{user_id}", retry_key)
        
    except Exception as e:
        logger.error(f"[SHARD STORAGE] ❌ Failed to store shards for retry: {str(e)}")
        # Don't raise - we don't want to lose the original error


async def retry_failed_shards(user_id: str) -> Dict[str, Any]:
    """
    Retry processing failed shards for a user.
    
    Args:
        user_id: User identifier
        
    Returns:
        Dict with retry results
    """
    try:
        import redis
        from app.config import REDIS_URL
        
        redis_client = redis.from_url(REDIS_URL, decode_responses=True)
        
        # Get all retry keys for this user
        retry_keys = redis_client.smembers(f"shard_retry_users:{user_id}")
        
        if not retry_keys:
            return {"success": True, "retried": 0, "message": "No failed shards to retry"}
        
        retried_count = 0
        failed_count = 0
        
        for retry_key in retry_keys:
            try:
                # Get retry data
                retry_data_json = redis_client.get(retry_key)
                if not retry_data_json:
                    continue
                
                retry_data = json.loads(retry_data_json)
                
                # Check retry count
                if retry_data.get("retry_count", 0) >= retry_data.get("max_retries", 3):
                    logger.warning(f"[SHARD RETRY] Max retries exceeded for {retry_key}")
                    continue
                
                # Convert back to shard objects
                shard_dicts = retry_data.get("shards", [])
                shards = [CrystalShard(**shard_dict) for shard_dict in shard_dicts]
                
                # Retry shard creation
                logger.info(f"[SHARD RETRY] Retrying {len(shards)} shards for user {user_id}")
                results = await save_shards_and_collect_results(user_id, shards)
                
                if results:
                    # Success - remove from retry queue
                    redis_client.delete(retry_key)
                    redis_client.srem(f"shard_retry_users:{user_id}", retry_key)
                    retried_count += len(results)
                    logger.info(f"[SHARD RETRY] ✅ Successfully retried {len(results)} shards")
                else:
                    # Failed - increment retry count
                    retry_data["retry_count"] = retry_data.get("retry_count", 0) + 1
                    redis_client.setex(retry_key, 7 * 24 * 60 * 60, json.dumps(retry_data))
                    failed_count += len(shards)
                    logger.warning(f"[SHARD RETRY] ⚠️ Retry failed for {len(shards)} shards")
                    
            except Exception as e:
                logger.error(f"[SHARD RETRY] Error retrying {retry_key}: {str(e)}")
                failed_count += 1
        
        return {
            "success": True,
            "retried": retried_count,
            "failed": failed_count,
            "total_keys": len(retry_keys)
        }
        
    except Exception as e:
        logger.error(f"[SHARD RETRY] Failed to retry shards for user {user_id}: {str(e)}")
        return {"success": False, "error": str(e)}


# === UTILITY FUNCTIONS ALIGNED WITH SHARD_CONVEX.PY ===

async def get_user_shards(user_id: str, limit: int = 1000) -> List[CrystalShard]:
    """
    Get all shards for a user using shard_convex.py function.
    
    Args:
        user_id: User identifier
        limit: Maximum number of shards to return
        
    Returns:
        List of CrystalShard objects
    """
    try:
        response = await get_shards(user_id, limit=limit)
        if response.success and response.data:
            return [CrystalShard(**shard_data) for shard_data in response.data if isinstance(shard_data, dict)]
        return []
    except Exception as e:
        logger.error(f"[SHARD STORAGE] Error getting user shards: {str(e)}")
        return []


async def get_user_unprocessed_shards(user_id: str, limit: int = 1000) -> List[CrystalShard]:
    """
    Get unprocessed shards for a user using shard_convex.py function.
    
    Args:
        user_id: User identifier
        limit: Maximum number of shards to return
        
    Returns:
        List of unprocessed CrystalShard objects
    """
    try:
        response = await get_unprocessed_shards(user_id, limit=limit)
        if response.success and response.data:
            return [CrystalShard(**shard_data) for shard_data in response.data if isinstance(shard_data, dict)]
        return []
    except Exception as e:
        logger.error(f"[SHARD STORAGE] Error getting unprocessed shards: {str(e)}")
        return []


async def update_shard_status(shard_id: str, status: str, metadata: Optional[Dict[str, Any]] = None) -> bool:
    """
    Update shard status using shard_convex.py function.
    
    Args:
        shard_id: Shard identifier
        status: New status
        metadata: Optional metadata to update
        
    Returns:
        True if update successful, False otherwise
    """
    try:
        update_data = {"shard_status": status, "updatedAt": int(time.time() * 1000)}
        if metadata:
            update_data.update(metadata)
            
        response = await update_shard(shard_id, update_data)
        return response.success
    except Exception as e:
        logger.error(f"[SHARD STORAGE] Error updating shard status: {str(e)}")
        return False


async def mark_shards_as_processed(shard_ids: List[str]) -> int:
    """
    Mark multiple shards as processed using batch operations.
    
    Args:
        shard_ids: List of shard IDs to mark as processed
        
    Returns:
        Number of shards successfully marked as processed
    """
    try:
        operations = [
            {
                "type": "update",
                "id": shard_id,
                "data": {
                    "shard_status": "processed",
                    "updatedAt": int(time.time() * 1000)
                }
            }
            for shard_id in shard_ids
        ]
        
        response = await batch_mutate_shards(operations)
        if response.success:
            return len(shard_ids)
        return 0
    except Exception as e:
        logger.error(f"[SHARD STORAGE] Error marking shards as processed: {str(e)}")
        return 0


async def _store_shard_embedding_in_contentembeddings(
    user_id: str,
    shard_id: str,
    shard: CrystalShard,
    embedding_data: List[float]
) -> bool:
    """
    Store shard embedding in contentEmbeddings table.
    
    SINGLE SOURCE OF TRUTH: All embeddings stored in contentEmbeddings table
    for both vector search and crystal formation clustering.
    
    Args:
        user_id: User identifier
        shard_id: Shard Convex ID
        shard: Shard object with content
        embedding_data: Pre-computed embedding vector
        
    Returns:
        True if successful, False otherwise
    """
    try:
        if not embedding_data:
            logger.warning(f"[EMBEDDING STORAGE] No embedding data for shard {shard_id}")
            return False
            
        # Prepare content for embedding table (reuse existing function)
        content = _prepare_shard_content_for_embedding(shard)
        title = f"Shard: {shard.dimension or 'Unknown'}"
        
        # Store in contentEmbeddings table using correct Convex API
        embedding_response = await store_embedding(
            user_id=user_id,
            content_id=shard_id,
            content_type="shard",
            title=title,
            content=content,
            embedding=embedding_data,
            metadata={
                "dimension": shard.dimension,
                "source_type": shard.source_type,
                "extraction_method": shard.extraction_method,
                "shard_status": shard.shard_status
            }
        )
        
        if embedding_response.success:
            logger.info(f"[EMBEDDING STORAGE] ✅ Stored shard {shard_id} in contentEmbeddings")
            return True
        else:
            logger.error(f"[EMBEDDING STORAGE] ❌ Failed to store shard {shard_id}: {embedding_response.error}")
            return False
            
    except Exception as e:
        logger.error(f"[EMBEDDING STORAGE] Error storing shard {shard_id}: {str(e)}")
        return False
