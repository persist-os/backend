"""
Storage utilities for crystal shards.

This module handles saving shards to the database and collecting results.
"""

from typing import List, Tuple

from app.convex_toolkit.api.crystal_shards_convex import save_shard_response
from app.models.crystal_models import CrystalShard


async def save_shards_and_collect_results(
    user_id: str, 
    shards: List[CrystalShard]
) -> List[Tuple[str, CrystalShard]]:
    """
    Save multiple shards to the database and collect their Convex IDs.
    
    Args:
        user_id: User identifier
        shards: List of complete CrystalShard objects to save
        
    Returns:
        List of tuples containing (convex_id, shard)
        
    Raises:
        ValueError: If any shard fails to save
    """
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
    
    if not results:
        raise ValueError("No shards extracted from agent response")
    
    return results
