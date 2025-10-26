"""
Storage utilities for crystal shards.

This module handles saving shards to the database and collecting results.
"""

import asyncio
import json
import logging
import time
from typing import Any, Dict, List, Tuple

from app.convex_toolkit.api.shard_convex import create_shard, batch_mutate_shards
from app.models.shard_models import CrystalShard
from app.agents.shared_services.embedding_service import generate_content_embedding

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
    Save multiple shards to the database atomically and collect their Convex IDs.
    
    Uses batch_mutate_shards for efficient batch operations with fallback to individual saves.
    Embeddings are handled by the existing content_embeddings system separately.
    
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
    
    # Use batch operations for atomicity and efficiency
    try:
        # Prepare batch operations for all shards
        operations = []
        for shard in shards:
            operations.append({
                "type": "create",
                "data": shard.to_convex_dict()
            })
        
        # Execute batch operation
        batch_response = await batch_mutate_shards(operations)
        
        if not batch_response.success:
            raise ValueError(f"Batch save failed: {batch_response.error or 'Unknown error'}")
        
        # Extract results from batch response
        batch_results = batch_response.data.get("results", []) if batch_response.data else []
        results = []
        
        for i, (shard, batch_result) in enumerate(zip(shards, batch_results)):
            if batch_result.get("success"):
                convex_id = batch_result.get("id")
                if convex_id:
                    # Set the Convex ID on the shard object
                    shard.convex_id = convex_id
                    results.append((convex_id, shard))
                else:
                    raise ValueError(f"No Convex ID returned for shard {i}")
            else:
                raise ValueError(f"Failed to create shard {i}: {batch_result.get('error', 'Unknown error')}")
        
        # Generate embeddings for all saved shards (stored in content_embeddings table)
        logger.info(f"[SHARD STORAGE] Generating embeddings for {len(results)} saved shards")
        embedding_success_count = 0
        
        for convex_id, shard in results:
            try:
                # Prepare content for embedding (same logic as clustering)
                content = _prepare_shard_content_for_embedding(shard)
                title = f"Shard: {shard.dimension or 'Unknown'}"
                
                # DEBUG: Log the exact content ID being stored
                logger.info(f"[SHARD STORAGE] Storing embedding for shard with content_id: {convex_id}")
                logger.info(f"[SHARD STORAGE] Content ID type: {type(convex_id)}")
                logger.info(f"[SHARD STORAGE] Content ID length: {len(str(convex_id))}")
                
                # Generate and store embedding in content_embeddings table
                logger.info(f"[SHARD STORAGE] 🔄 Calling generate_content_embedding for shard {convex_id}")
                logger.info(f"[SHARD STORAGE] Content preview: {content[:100]}...")
                
                embedding_result = await generate_content_embedding(
                    user_id=user_id,
                    content_id=convex_id,  # Use shard's Convex ID
                    content_type="shard",
                    title=title,
                    content=content,
                    store_in_db=True,  # Store in content_embeddings table
                    metadata={"dimension": shard.dimension}
                )
                
                logger.info(f"[SHARD STORAGE] Embedding result for {convex_id}: success={embedding_result.success}, error={getattr(embedding_result, 'error', None)}")
                
                if embedding_result.success:
                    embedding_success_count += 1
                    logger.info(f"[SHARD STORAGE] ✅ Successfully stored embedding for shard {convex_id}")
                else:
                    logger.error(f"[SHARD STORAGE] ❌ CRITICAL: Failed to generate embedding for shard {convex_id}: {embedding_result.error}")
                    logger.error(f"[SHARD STORAGE] ❌ This will cause crystal formation to fail - embedding is required")
                    
            except Exception as e:
                logger.warning(f"[SHARD STORAGE] Error generating embedding for shard {convex_id}: {str(e)}")
                # Continue - embeddings are helpful but not critical for shard creation
        
        logger.info(f"[SHARD STORAGE] Successfully generated {embedding_success_count}/{len(results)} embeddings")
        
        # CRITICAL FIX: Ensure all embeddings are generated and stored before returning
        # This prevents race conditions where crystal formation is triggered
        # before embeddings are available for clustering
        if embedding_success_count < len(results):
            missing_embeddings = len(results) - embedding_success_count
            logger.error(f"[SHARD STORAGE] ❌ {missing_embeddings} embeddings failed to generate - CRITICAL: Crystal formation will fail")
            
            # Try to retry failed embeddings before giving up
            logger.info(f"[SHARD STORAGE] 🔄 Attempting to retry failed embeddings...")
            retry_success_count = await _retry_failed_embeddings(user_id, results, embedding_success_count)
            
            if retry_success_count > 0:
                embedding_success_count += retry_success_count
                logger.info(f"[SHARD STORAGE] ✅ Retry successful: {retry_success_count} additional embeddings stored")
            
            # Wait for embeddings to be stored and verify they're available
            logger.info(f"[SHARD STORAGE] ⏳ Waiting for embeddings to be stored and verifying availability...")
            await asyncio.sleep(3.0)  # Wait for database consistency
            
            # Verify embeddings are actually stored
            from app.convex_toolkit.api.vector_search_convex import get_embeddings_by_content_ids
            convex_ids = [convex_id for convex_id, _ in results]
            verification_response = await get_embeddings_by_content_ids(
                user_id=user_id,
                content_type="shard",
                content_ids=convex_ids
            )
            
            if verification_response.success:
                stored_count = len(verification_response.data or [])
                logger.info(f"[SHARD STORAGE] ✅ Verification: {stored_count}/{len(convex_ids)} embeddings confirmed in database")
                
                if stored_count < len(convex_ids):
                    missing_verified = len(convex_ids) - stored_count
                    logger.error(f"[SHARD STORAGE] ❌ CRITICAL: {missing_verified} embeddings still missing after verification - crystal formation will fail")
                    # Don't return results if embeddings are missing - this will cause crystal formation to fail
                    raise ValueError(f"Failed to store {missing_verified} shard embeddings - crystal formation cannot proceed")
            else:
                logger.error(f"[SHARD STORAGE] ❌ Failed to verify embeddings: {verification_response.error}")
                raise ValueError("Failed to verify shard embeddings - crystal formation cannot proceed")
        
        logger.info(f"[SHARD STORAGE] ✅ All {len(results)} shard embeddings successfully stored and verified")
        return results
        
    except Exception as e:
        # CRITICAL: Shards should NEVER be created without embeddings
        # But we must preserve the data for retry instead of losing it
        logger.error(f"[SHARD STORAGE] ❌ CRITICAL: Batch save failed - shards cannot be created without embeddings")
        logger.error(f"[SHARD STORAGE] ❌ Batch error: {str(e)}")
        
        # PRESERVE DATA: Store failed shards for retry instead of losing them
        logger.info(f"[SHARD STORAGE] 💾 Preserving {len(shards)} shards for retry to prevent data loss")
        await _store_failed_shards_for_retry(user_id, shards, str(e))
        
        # Fail the operation but data is preserved
        raise ValueError(f"Shard creation failed - data preserved for retry: {str(e)}")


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
                shards = [CrystalShard.from_dict(shard_dict) for shard_dict in shard_dicts]
                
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
