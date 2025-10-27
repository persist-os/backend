"""
Pure Shard Utility Functions

Provides functional approach to shard lifecycle management without unnecessary class abstractions.
All functions are pure and stateless, making them easier to test and reason about.
"""

import logging
from typing import List, Optional, Dict, Any
from app.models.shard_models import CrystalShard, ShardStatus
from app.convex_toolkit.api import crystal_convex
from app.convex_toolkit.convex_response_handler import unwrap_convex_list, unwrap_convex_dict, unwrap_convex_response

logger = logging.getLogger(__name__)


async def get_unprocessed_shards(user_id: str, limit: Optional[int] = None) -> List[CrystalShard]:
    """
    Get only shards that have never been used for crystal generation.
    
    Args:
        user_id: User identifier
        limit: Maximum number of shards to return
        
    Returns:
        List of unprocessed shards ready for crystal formation
    """
    try:
        logger.info(f"🔍 [SHARD UTILS] Getting unprocessed shards for user {user_id}")
        
        # Use the dedicated API endpoint
        response = await crystal_convex.get_unprocessed_shards(user_id, limit)
        
        # Use centralized response handler to extract shards data
        shards_data = unwrap_convex_list(response, context="unprocessed_shards")
        logger.info(f"🔍 [SHARD UTILS] Retrieved {len(shards_data)} raw shard records")
        
        # Convert to CrystalShard objects
        unprocessed_shards = []
        
        for i, shard_data in enumerate(shards_data):
            try:
                # Ensure we have a dictionary
                if not isinstance(shard_data, dict):
                    logger.warning(f"⚠️ [SHARD UTILS] Expected dict for shard {i}, got {type(shard_data)}: {shard_data}")
                    continue
                
                # Ensure Convex ID is preserved
                if '_id' in shard_data and 'convex_id' not in shard_data:
                    shard_data['convex_id'] = shard_data['_id']
                
                shard = CrystalShard(**shard_data)
                unprocessed_shards.append(shard)
                
            except Exception as e:
                logger.warning(f"⚠️ [SHARD UTILS] Failed to process shard {i}: {str(e)}")
                continue
        
        logger.info(f"✅ [SHARD UTILS] Found {len(unprocessed_shards)} unprocessed shards")
        return unprocessed_shards
        
    except Exception as e:
        logger.error(f"❌ [SHARD UTILS] Error getting unprocessed shards: {str(e)}")
        return []


async def validate_shard_allocation(user_id: str, proposed_shard_ids: List[str]) -> Dict[str, Any]:
    """
    Validate that proposed shards can be used for crystal creation.
    
    Args:
        user_id: User identifier
        proposed_shard_ids: List of shard IDs proposed for crystal creation
        
    Returns:
        Validation result with available and unavailable shards
    """
    try:
        logger.info(f"🔍 [SHARD UTILS] Validating {len(proposed_shard_ids)} shards for crystal allocation")
        
        unprocessed_shards = await get_unprocessed_shards(user_id)
        unprocessed_ids = {getattr(shard, 'convex_id', None) for shard in unprocessed_shards if getattr(shard, 'convex_id', None)}
        
        available_shards = [shard_id for shard_id in proposed_shard_ids if shard_id in unprocessed_ids]
        unavailable_shards = [shard_id for shard_id in proposed_shard_ids if shard_id not in unprocessed_ids]
        
        validation_result = {
            "valid": len(unavailable_shards) == 0,
            "available_shards": available_shards,
            "unavailable_shards": unavailable_shards,
            "available_count": len(available_shards),
            "unavailable_count": len(unavailable_shards),
            "total_unprocessed": len(unprocessed_shards)
        }
        
        if validation_result["valid"]:
            logger.info(f"✅ [SHARD UTILS] All {len(proposed_shard_ids)} shards are available for crystal creation")
        else:
            logger.warning(f"⚠️ [SHARD UTILS] {len(unavailable_shards)} shards are already consumed or unavailable")
            
        return validation_result
        
    except Exception as e:
        logger.error(f"❌ [SHARD UTILS] Error validating shard allocation: {str(e)}")
        return {
            "valid": False,
            "error": str(e),
            "available_shards": [],
            "unavailable_shards": proposed_shard_ids
        }


async def get_consumption_stats(user_id: str) -> Dict[str, Any]:
    """
    Get basic shard consumption information for a user.
    
    Returns:
        Dictionary with basic consumption information
    """
    try:
        response = await crystal_convex.get_shards(user_id, limit=1000)
        
        # Use centralized response handler to extract all shards
        all_shards = unwrap_convex_list(response, context="all_shards_stats")
        
        # Simple counting without race conditions
        total_shards = len(all_shards)
        unprocessed_count = sum(1 for shard in all_shards if shard.get("shard_status") == ShardStatus.unprocessed.value)
        used_count = sum(1 for shard in all_shards if shard.get("shard_status") == ShardStatus.used_for_crystal.value)
        archived_count = sum(1 for shard in all_shards if shard.get("shard_status") == ShardStatus.archived.value)
        
        # Calculate consumption rate
        processed_shards = used_count + archived_count
        consumption_rate = processed_shards / total_shards if total_shards > 0 else 0.0
        
        stats = {
            "total_shards": total_shards,
            "unprocessed": unprocessed_count,
            "used_for_crystal": used_count,
            "archived": archived_count,
            "consumption_rate": consumption_rate
        }
        
        logger.info(f"📊 [SHARD UTILS] Basic stats for user {user_id}: {total_shards} total, {unprocessed_count} unprocessed")
        return stats
        
    except Exception as e:
        logger.error(f"❌ [SHARD UTILS] Error getting consumption stats: {str(e)}")
        return {"error": str(e)}


async def get_crystal_to_shard_mapping(user_id: str) -> Dict[str, List[str]]:
    """
    Get mapping of crystal IDs to their consumed shard IDs.
    
    Returns:
        Dictionary mapping crystal_id -> [shard_ids]
    """
    try:
        response = await crystal_convex.get_shards(user_id, limit=1000)
        
        # Use centralized response handler to extract all shards
        all_shards = unwrap_convex_list(response, context="crystal_shard_mapping")
        crystal_mapping = {}
        
        for shard_data in all_shards:
            crystal_id = shard_data.get("used_in_crystal_id")
            shard_id = shard_data.get("_id") or shard_data.get("convex_id")
            
            if crystal_id and shard_id:
                if crystal_id not in crystal_mapping:
                    crystal_mapping[crystal_id] = []
                crystal_mapping[crystal_id].append(shard_id)
        
        logger.info(f"📊 [SHARD UTILS] Found {len(crystal_mapping)} crystals with shard mappings")
        return crystal_mapping
        
    except Exception as e:
        logger.error(f"❌ [SHARD UTILS] Error getting crystal-to-shard mapping: {str(e)}")
        return {}
