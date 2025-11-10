"""
🧬 Evolution Trigger System - Natural Selection Activation

Triggers natural selection evolution based on user activity thresholds.
This system monitors crystal dam overflows and entity creation to determine
when evolution should be triggered.

The beautiful truth: We use existing activity data to trigger evolution
instead of requiring manual intervention or fixed schedules.
"""

import logging
from typing import Dict, Any, List, Optional
from datetime import datetime, timedelta

logger = logging.getLogger(__name__)


class EvolutionTrigger:
    """
    Evolution trigger system based on user activity thresholds.
    
    This class monitors user activity and determines when natural selection
    evolution should be triggered based on:
    - Crystal dam overflow frequency
    - New entity creation rate
    - Time-based triggers
    """
    
    def __init__(self):
        """Initialize evolution trigger system."""
        from app.agents.unified_intelligence.intelligence_configs import get_evolution_config
        
        self.get_evolution_config = get_evolution_config
    
    async def should_trigger_evolution(
        self, 
        user_id: str, 
        entity_type: str = "crystal"
    ) -> bool:
        """
        Check if evolution should be triggered for user.
        
        Args:
            user_id: User identifier
            entity_type: Type of entity to check triggers for
            
        Returns:
            True if evolution should be triggered
        """
        try:
            config = self.get_evolution_config(entity_type)
            thresholds = config["trigger_thresholds"]
            
            # Check dam overflow threshold
            dam_overflow_count = await self._get_dam_overflow_count(
                user_id, thresholds["time_window_days"]
            )
            if dam_overflow_count >= thresholds["dam_overflows"]:
                logger.info(f"[EVOLUTION_TRIGGER] Dam overflow threshold met: {dam_overflow_count}")
                return True
            
            # Check new entity creation threshold
            new_entities_count = await self._get_new_entities_count(
                user_id, entity_type, thresholds["time_window_days"]
            )
            if new_entities_count >= thresholds["new_entities"]:
                logger.info(f"[EVOLUTION_TRIGGER] New entity threshold met: {new_entities_count}")
                return True
            
            logger.debug(f"[EVOLUTION_TRIGGER] Thresholds not met - dam: {dam_overflow_count}, entities: {new_entities_count}")
            return False
            
        except Exception as e:
            logger.error(f"[EVOLUTION_TRIGGER] Failed to check triggers: {e}")
            return False
    
    async def _get_dam_overflow_count(
        self, 
        user_id: str, 
        time_window_days: int
    ) -> int:
        """
        Get count of crystal dam overflows in time window.
        
        Dam overflows create shards and stardust, not crystals.
        We'll count the total of shards + stardust created as a proxy for dam overflows.
        
        Args:
            user_id: User identifier
            time_window_days: Number of days to look back
            
        Returns:
            Count of dam overflows (using shards + stardust creation as proxy)
        """
        try:
            from app.convex_toolkit.api.shard_convex import get_shards
            from app.convex_toolkit.api.stardust_convex import list_stardust
            
            # Calculate timestamp for time window
            cutoff_time = int((datetime.now() - timedelta(days=time_window_days)).timestamp() * 1000)
            
            # Get shards created in time window
            shards_response = await get_shards(user_id, limit=1000)
            recent_shards = []
            if shards_response.success and shards_response.data:
                recent_shards = [
                    shard for shard in shards_response.data 
                    if shard.get("createdAt", 0) >= cutoff_time
                ]
            
            # Get stardust created in time window
            stardust_response = await list_stardust(user_id, limit=1000)
            recent_stardust = []
            if stardust_response.get("success") and stardust_response.get("data"):
                recent_stardust = [
                    stardust for stardust in stardust_response["data"] 
                    if stardust.get("createdAt", 0) >= cutoff_time
                ]
            
            # Total dam overflow activity = shards + stardust created
            total_overflow_activity = len(recent_shards) + len(recent_stardust)
            
            logger.debug(f"[EVOLUTION_TRIGGER] Dam overflow activity: {len(recent_shards)} shards + {len(recent_stardust)} stardust = {total_overflow_activity}")
            return total_overflow_activity
                
        except Exception as e:
            logger.error(f"[EVOLUTION_TRIGGER] Error getting dam overflow count: {e}")
            return 0
    
    async def _get_new_entities_count(
        self, 
        user_id: str, 
        entity_type: str, 
        time_window_days: int
    ) -> int:
        """
        Get count of new entities created in time window.
        
        Args:
            user_id: User identifier
            entity_type: Type of entities to count
            time_window_days: Number of days to look back
            
        Returns:
            Count of new entities
        """
        try:
            # Calculate timestamp for time window
            cutoff_time = int((datetime.now() - timedelta(days=time_window_days)).timestamp() * 1000)
            
            if entity_type == "crystal":
                from app.convex_toolkit.api.crystal_convex import get_crystals
                response = await get_crystals(user_id, limit=1000)
            elif entity_type == "stardust":
                from app.convex_toolkit.api.stardust_convex import list_stardust
                response = await list_stardust(user_id, limit=1000)
            else:
                logger.warning(f"[EVOLUTION_TRIGGER] Unknown entity type: {entity_type}")
                return 0
            
            if response.get("success") and response.get("data"):
                # Count entities created in time window
                recent_entities = [
                    entity for entity in response["data"] 
                    if entity.get("createdAt", 0) >= cutoff_time
                ]
                return len(recent_entities)
            else:
                logger.warning(f"[EVOLUTION_TRIGGER] Failed to get {entity_type} entities: {response.get('error')}")
                return 0
                
        except Exception as e:
            logger.error(f"[EVOLUTION_TRIGGER] Error getting new entities count: {e}")
            return 0
    
    async def get_trigger_stats(
        self, 
        user_id: str, 
        entity_type: str = "crystal"
    ) -> Dict[str, Any]:
        """
        Get trigger statistics for user.
        
        Args:
            user_id: User identifier
            entity_type: Type of entity to get stats for
            
        Returns:
            Dictionary with trigger statistics
        """
        try:
            config = self.get_evolution_config(entity_type)
            thresholds = config["trigger_thresholds"]
            
            dam_overflows = await self._get_dam_overflow_count(
                user_id, thresholds["time_window_days"]
            )
            new_entities = await self._get_new_entities_count(
                user_id, entity_type, thresholds["time_window_days"]
            )
            
            return {
                "dam_overflows": dam_overflows,
                "dam_threshold": thresholds["dam_overflows"],
                "dam_triggered": dam_overflows >= thresholds["dam_overflows"],
                "new_entities": new_entities,
                "entity_threshold": thresholds["new_entities"],
                "entity_triggered": new_entities >= thresholds["new_entities"],
                "time_window_days": thresholds["time_window_days"],
                "should_trigger": dam_overflows >= thresholds["dam_overflows"] or 
                               new_entities >= thresholds["new_entities"]
            }
            
        except Exception as e:
            logger.error(f"[EVOLUTION_TRIGGER] Failed to get trigger stats: {e}")
            return {"error": str(e)}


# Background job executor for natural selection evolution
async def execute_natural_selection_evolution(
    user_id: str, 
    payload: Dict[str, Any]
) -> Dict[str, Any]:
    """
    Background job executor for natural selection evolution.
    
    This function is registered as a background job executor and handles
    the complete natural selection evolution process for a user.
    
    Args:
        user_id: User identifier
        payload: {
            entity_types: List[str],  # Types to evolve (default: ["crystal", "stardust"])
            time_window_days: int,    # Days for fitness calculation (default: 7)
            trigger_source: str       # What triggered evolution (default: "scheduled")
        }
    
    Returns:
        Dictionary with evolution results
    """
    from .natural_selection_engine import NaturalSelectionEngine
    
    entity_types = payload.get("entity_types", ["crystal", "stardust"])
    time_window_days = payload.get("time_window_days", 7)
    trigger_source = payload.get("trigger_source", "scheduled")
    
    logger.info(f"[EXECUTOR:EVOLUTION] Starting natural selection evolution for user {user_id}")
    
    try:
        # Initialize natural selection engine
        engine = NaturalSelectionEngine()
        
        results = {}
        total_evolved = 0
        
        # Evolve each entity type
        for entity_type in entity_types:
            logger.info(f"[EXECUTOR:EVOLUTION] Evolving {entity_type} for user {user_id}")
            
            evolved_entities = await engine.evolve_user_entities(
                user_id, entity_type, time_window_days
            )
            
            results[entity_type] = {
                "evolved_count": len(evolved_entities),
                "entity_ids": [entity["_id"] for entity in evolved_entities]
            }
            total_evolved += len(evolved_entities)
        
        logger.info(f"[EXECUTOR:EVOLUTION] Evolution complete - {total_evolved} entities evolved")
        
        return {
            "success": True,
            "total_evolved": total_evolved,
            "results": results,
            "trigger_source": trigger_source,
            "time_window_days": time_window_days
        }
        
    except Exception as e:
        logger.error(f"[EXECUTOR:EVOLUTION] Evolution failed: {e}")
        return {
            "success": False,
            "error": str(e),
            "total_evolved": 0
        }
