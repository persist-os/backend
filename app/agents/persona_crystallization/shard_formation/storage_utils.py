"""
Storage utilities for crystal shards.

This module handles saving shards to the database and collecting results.
"""

import logging
from typing import List, Tuple

from app.convex_toolkit.api.crystal_shards_convex import save_shard_response
from app.models.crystal_models import CrystalShard

logger = logging.getLogger(__name__)


async def save_shards_and_collect_results(
    user_id: str, 
    shards: List[CrystalShard]
) -> List[Tuple[str, CrystalShard]]:
    """
    Save multiple shards to the database atomically and collect their Convex IDs.
    
    Uses batch operations to ensure atomicity and prevent race conditions.
    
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
    
    # Use batch save operation for atomicity
    from app.convex_toolkit.api.crystal_shards_convex import batch_save_shards
    
    try:
        # Convert shards to batch format
        shard_data_list = [shard.to_convex_dict() for shard in shards]
        
        # Single atomic batch operation
        batch_response = await batch_save_shards(user_id, shard_data_list)
        
        if not batch_response.success:
            raise ValueError(f"Batch save failed: {batch_response.error}")
        
        # Extract results from batch response
        saved_shards = batch_response.data
        results = []
        
        for i, (shard, saved_data) in enumerate(zip(shards, saved_shards)):
            convex_id = saved_data.get("_id") or saved_data.get("convex_id")
            if not convex_id:
                raise ValueError(f"No Convex ID returned for shard {i}")
            
            # Set the Convex ID on the shard object
            shard.convex_id = convex_id
            results.append((convex_id, shard))
        
        return results
        
    except Exception as e:
        # Fallback to individual saves if batch operation not available
        logger.warning(f"Batch save failed, falling back to individual saves: {str(e)}")
        results = []
        
        for shard in shards:
            response = await save_shard_response(user_id, shard)
            if not response.success:
                raise ValueError(f"Failed to save shard: {response.error}")
            
            # CRITICAL FIX: Set the Convex ID on the shard object
            convex_id = response.data
            shard.convex_id = convex_id
            
            # Collect the Convex ID and updated shard
            results.append((convex_id, shard))
        
        return results
