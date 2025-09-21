"""
Shard Lifecycle Management System

Ensures shards are consumed exactly once and tracks their lifecycle through the crystal formation process.
This prevents the shard reuse bug that causes crystal explosion.
"""

import logging
import time
from typing import List, Optional, Dict, Any
from app.models.crystal_models import CrystalShard, ShardStatus
from app.convex_toolkit.api import crystal_convex
from app.convex_toolkit.convex_response_handler import unwrap_convex_list, unwrap_convex_dict

logger = logging.getLogger(__name__)


class ShardLifecycleManager:
    """Manages shard lifecycle to prevent reuse and ensure proper consumption tracking."""
    
    def __init__(self):
        self.min_shards_for_crystal = 5
        self.max_shards_per_crystal = 15
    
    async def get_unprocessed_shards(self, user_id: str, limit: Optional[int] = None) -> List[CrystalShard]:
        """
        Get only shards that have never been used for crystal generation.
        
        Args:
            user_id: User identifier
            limit: Maximum number of shards to return
            
        Returns:
            List of unprocessed shards ready for crystal formation
        """
        try:
            logger.info(f"🔍 [SHARD LIFECYCLE] Getting unprocessed shards for user {user_id}")
            
            # Use the new dedicated API endpoint
            response = await crystal_convex.get_unprocessed_shards(user_id, limit)
            
            # Use centralized response handler to extract shards data
            shards_data = unwrap_convex_list(response, context="unprocessed_shards")
            logger.info(f"🔍 [SHARD LIFECYCLE] Retrieved {len(shards_data)} raw shard records")
            
            # Convert to CrystalShard objects
            unprocessed_shards = []
            
            for i, shard_data in enumerate(shards_data):
                try:
                    # Log data type for debugging
                    logger.debug(f"🔍 [SHARD LIFECYCLE] Processing shard {i}: type={type(shard_data)}, content={str(shard_data)[:100]}...")
                    
                    # Ensure we have a dictionary
                    if not isinstance(shard_data, dict):
                        logger.warning(f"⚠️ [SHARD LIFECYCLE] Expected dict for shard {i}, got {type(shard_data)}: {shard_data}")
                        continue
                    
                    # Ensure Convex ID is preserved
                    if '_id' in shard_data and 'convex_id' not in shard_data:
                        shard_data['convex_id'] = shard_data['_id']
                    
                    shard = CrystalShard(**shard_data)
                    unprocessed_shards.append(shard)
                    
                except Exception as e:
                    logger.warning(f"⚠️ [SHARD LIFECYCLE] Failed to process shard {i}: {str(e)}")
                    logger.debug(f"🔍 [SHARD LIFECYCLE] Problematic shard data: {shard_data}")
                    continue
            
            logger.info(f"✅ [SHARD LIFECYCLE] Found {len(unprocessed_shards)} unprocessed shards")
            return unprocessed_shards
            
        except Exception as e:
            logger.error(f"❌ [SHARD LIFECYCLE] Error getting unprocessed shards: {str(e)}")
            return []
    
    async def mark_shards_as_consumed(
        self, 
        shard_ids: List[str], 
        crystal_id: str,
        consumption_type: str = "crystal_creation"
    ) -> bool:
        """
        Mark shards as consumed by a specific crystal.
        
        Args:
            shard_ids: List of shard Convex IDs to mark as consumed
            crystal_id: Crystal ID that consumed these shards
            consumption_type: Type of consumption (crystal_creation, crystal_evolution)
            
        Returns:
            True if successful, False otherwise
        """
        try:
            logger.info(f"🔄 [SHARD LIFECYCLE] Marking {len(shard_ids)} shards as consumed by crystal {crystal_id}")
            
            # Use the new dedicated API endpoint
            response = await crystal_convex.mark_shards_as_consumed(shard_ids, crystal_id)
            
            # Use centralized response handler to extract result data
            result_data = unwrap_convex_dict(response, context="mark_shards_consumed")
            
            marked_count = result_data.get("markedCount", 0)
            failed_count = result_data.get("failedCount", 0)
            errors = result_data.get("errors", [])
            
            if errors:
                for error in errors[:3]:  # Log first 3 errors
                    logger.warning(f"⚠️ [SHARD LIFECYCLE] {error}")
            
            success_rate = marked_count / len(shard_ids) if shard_ids else 0
            logger.info(f"✅ [SHARD LIFECYCLE] Successfully marked {marked_count}/{len(shard_ids)} shards as consumed ({success_rate:.1%})")
            
            return success_rate > 0.8  # Consider successful if >80% of shards were updated
            
        except Exception as e:
            logger.error(f"❌ [SHARD LIFECYCLE] Error marking shards as consumed: {str(e)}")
            return False
    
    async def get_shard_consumption_stats(self, user_id: str) -> Dict[str, Any]:
        """
        Get statistics about shard consumption for a user.
        
        Returns:
            Dictionary with consumption statistics
        """
        try:
            response = await crystal_convex.get_shards(user_id, limit=1000)
            
            # Use centralized response handler to extract all shards
            all_shards = unwrap_convex_list(response, context="all_shards_stats")
            
            stats = {
                "total_shards": len(all_shards),
                "unprocessed": 0,
                "used_for_crystal": 0,
                "archived": 0,
                "unknown_status": 0,
                "consumption_rate": 0.0
            }
            
            for shard_data in all_shards:
                status = shard_data.get("shard_status", "unknown")
                
                if status == ShardStatus.unprocessed.value:
                    stats["unprocessed"] += 1
                elif status == ShardStatus.used_for_crystal.value:
                    stats["used_for_crystal"] += 1
                elif status == ShardStatus.archived.value:
                    stats["archived"] += 1
                else:
                    stats["unknown_status"] += 1
            
            # Calculate consumption rate
            processed_shards = stats["used_for_crystal"] + stats["archived"]
            if stats["total_shards"] > 0:
                stats["consumption_rate"] = processed_shards / stats["total_shards"]
            
            logger.info(f"📊 [SHARD LIFECYCLE] Stats for user {user_id}: {stats}")
            return stats
            
        except Exception as e:
            logger.error(f"❌ [SHARD LIFECYCLE] Error getting consumption stats: {str(e)}")
            return {"error": str(e)}
    
    async def validate_crystal_shard_allocation(
        self, 
        user_id: str, 
        proposed_shard_ids: List[str]
    ) -> Dict[str, Any]:
        """
        Validate that proposed shards can be used for crystal creation.
        
        Args:
            user_id: User identifier
            proposed_shard_ids: List of shard IDs proposed for crystal creation
            
        Returns:
            Validation result with available and unavailable shards
        """
        try:
            logger.info(f"🔍 [SHARD LIFECYCLE] Validating {len(proposed_shard_ids)} shards for crystal allocation")
            
            unprocessed_shards = await self.get_unprocessed_shards(user_id)
            unprocessed_ids = {shard.convex_id for shard in unprocessed_shards if shard.convex_id}
            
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
                logger.info(f"✅ [SHARD LIFECYCLE] All {len(proposed_shard_ids)} shards are available for crystal creation")
            else:
                logger.warning(f"⚠️ [SHARD LIFECYCLE] {len(unavailable_shards)} shards are already consumed or unavailable")
                
            return validation_result
            
        except Exception as e:
            logger.error(f"❌ [SHARD LIFECYCLE] Error validating shard allocation: {str(e)}")
            return {
                "valid": False,
                "error": str(e),
                "available_shards": [],
                "unavailable_shards": proposed_shard_ids
            }
    
    async def get_crystal_to_shard_mapping(self, user_id: str) -> Dict[str, List[str]]:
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
            
            logger.info(f"📊 [SHARD LIFECYCLE] Found {len(crystal_mapping)} crystals with shard mappings")
            return crystal_mapping
            
        except Exception as e:
            logger.error(f"❌ [SHARD LIFECYCLE] Error getting crystal-to-shard mapping: {str(e)}")
            return {}


# Global instance
shard_lifecycle_manager = ShardLifecycleManager()

# Convenience functions
async def get_unprocessed_shards(user_id: str, limit: Optional[int] = None) -> List[CrystalShard]:
    """Get unprocessed shards for a user."""
    return await shard_lifecycle_manager.get_unprocessed_shards(user_id, limit)

async def mark_shards_consumed(shard_ids: List[str], crystal_id: str) -> bool:
    """Mark shards as consumed by a crystal."""
    return await shard_lifecycle_manager.mark_shards_as_consumed(shard_ids, crystal_id)

async def validate_shard_allocation(user_id: str, shard_ids: List[str]) -> Dict[str, Any]:
    """Validate that shards can be used for crystal creation."""
    return await shard_lifecycle_manager.validate_crystal_shard_allocation(user_id, shard_ids)

async def get_consumption_stats(user_id: str) -> Dict[str, Any]:
    """Get shard consumption statistics for a user."""
    return await shard_lifecycle_manager.get_shard_consumption_stats(user_id)
