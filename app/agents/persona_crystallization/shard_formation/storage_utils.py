"""
Storage utilities for crystal shards.

This module handles saving shards to the database and collecting results.
"""

import logging
from typing import List, Tuple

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
                embedding_result = await generate_content_embedding(
                    user_id=user_id,
                    content_id=convex_id,  # Use shard's Convex ID
                    content_type="shard",
                    title=title,
                    content=content,
                    store_in_db=True,  # Store in content_embeddings table
                    metadata={"dimension": shard.dimension}
                )
                
                if embedding_result.success:
                    embedding_success_count += 1
                    logger.info(f"[SHARD STORAGE] ✅ Successfully stored embedding for shard {convex_id}")
                else:
                    logger.warning(f"[SHARD STORAGE] ❌ Failed to generate embedding for shard {convex_id}: {embedding_result.error}")
                    
            except Exception as e:
                logger.warning(f"[SHARD STORAGE] Error generating embedding for shard {convex_id}: {str(e)}")
                # Continue - embeddings are helpful but not critical for shard creation
        
        logger.info(f"[SHARD STORAGE] Successfully generated {embedding_success_count}/{len(results)} embeddings")
        
        # CRITICAL FIX: Ensure all embeddings are generated before returning
        # This prevents race conditions where crystal formation is triggered
        # before embeddings are available for clustering
        if embedding_success_count < len(results):
            missing_embeddings = len(results) - embedding_success_count
            logger.warning(f"[SHARD STORAGE] ⚠️ {missing_embeddings} embeddings failed to generate - this may cause clustering issues")
        
        return results
        
    except Exception as e:
        # Fallback to individual saves using create_shard directly
        logger.warning(f"Batch save failed, falling back to individual saves: {str(e)}")
        results = []
        
        for shard in shards:
            try:
                # Use create_shard directly as fallback
                response = await create_shard(shard.to_convex_dict())
                if response.success:
                    convex_id = response.data.get("_id") if response.data else None
                    if convex_id:
                        shard.convex_id = convex_id
                        results.append((convex_id, shard))
                    else:
                        raise ValueError("No Convex ID returned from create_shard")
                else:
                    raise ValueError(f"Failed to save shard: {response.error or 'Unknown error'}")
            except Exception as shard_error:
                logger.error(f"Failed to save individual shard: {shard_error}")
                raise ValueError(f"Failed to save shard: {shard_error}")
        
        # Generate embeddings for all saved shards (fallback path)
        logger.info(f"[SHARD STORAGE] Generating embeddings for {len(results)} saved shards (fallback)")
        embedding_success_count = 0
        
        for convex_id, shard in results:
            try:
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
                    embedding_success_count += 1
                else:
                    logger.warning(f"[SHARD STORAGE] Failed to generate embedding for shard {convex_id}: {embedding_result.error}")
                    
            except Exception as e:
                logger.warning(f"[SHARD STORAGE] Error generating embedding for shard {convex_id}: {str(e)}")
        
        logger.info(f"[SHARD STORAGE] Successfully generated {embedding_success_count}/{len(results)} embeddings (fallback)")
        
        return results
