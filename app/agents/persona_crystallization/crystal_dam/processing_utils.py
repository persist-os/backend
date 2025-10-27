"""
Processing utilities for crystal dam operations.
Consolidates common patterns and helper functions.

Features: 
- Formation eligibility check
- Shard dictionary conversion
- Metrics building
- Processing status helper
"""
import asyncio
import logging
from typing import Dict, Any, List, Tuple

logger = logging.getLogger(__name__)


class ProcessingStatusHelper:
    """Helper for processing status and lock management."""
    
    def __init__(self, lock_manager):
        self._lock_manager = lock_manager
    
    def get_processing_status(self, user_id: str) -> Dict[str, Any]:
        """Get processing status for a user with lock information."""
        resource_key = f"dam_processing:{user_id}"
        lock_status = self._lock_manager.get_lock_status(resource_key)
        is_processing = lock_status is not None and not lock_status.get('is_expired', True)
        
        return {
            "resource_key": resource_key,
            "lock_status": lock_status,
            "is_processing": is_processing
        }


class FormationCheckUtility:
    """Utility for formation eligibility checking with consistent patterns."""
    
    @staticmethod
    async def check_formation_eligibility(user_id: str) -> Dict[str, Any]:
        """
        Consistent formation eligibility check with standard delay and import pattern.
        
        Args:
            user_id: User ID to check formation eligibility for
            
        Returns:
            Dict containing formation check result
        """
        try:
            logger.info(f"🔍 [FORMATION CHECK] Checking formation eligibility for user {user_id}")
            
            # Standard delay to ensure shards are fully saved before checking
            await asyncio.sleep(2.0)
            
            from app.agents.persona_crystallization.crystal_formation.formation_eligibility_hook import (
                trigger_formation_if_eligible
            )
            
            job_id = await trigger_formation_if_eligible(
                user_id=user_id,
                trigger_source="processing_utils"
            )
            
            if job_id:
                logger.info(f"✅ [FORMATION CHECK] Formation triggered for user {user_id}, job_id: {job_id}")
                result = {"triggered": True, "job_id": job_id}
            else:
                logger.debug(f"ℹ️ [FORMATION CHECK] Formation not triggered for user {user_id} (threshold not met)")
                result = {"triggered": False, "reason": "threshold_not_met"}
            
            return result
            
        except Exception as e:
            logger.error(f"❌ [FORMATION CHECK] Error checking formation eligibility for user {user_id}: {str(e)}")
            return {"triggered": False, "error": str(e)}


class ShardDictConverter:
    """Utility for converting shard objects to dictionary format."""
    
    @staticmethod
    def shard_to_dict(convex_id: str, shard: Any, user_id: str) -> Dict[str, Any]:
        """
        Convert a shard object to dictionary format.
        
        Args:
            convex_id: The Convex ID of the shard
            shard: The shard object
            user_id: User ID for fallback
            
        Returns:
            Dict representation of the shard
        """
        return {
            'convex_id': convex_id,
            'title': getattr(shard, 'title', 'Untitled'),
            'content': getattr(shard, 'content', ''),
            'insight_category': getattr(shard, 'insight_category', ''),
            'psychological_profile': getattr(shard, 'psychological_profile', ''),
            'user_id': getattr(shard, 'user_id', user_id)
        }
    
    @staticmethod
    def shards_to_dicts(shard_tuples: List[Tuple[str, Any]], user_id: str) -> List[Dict[str, Any]]:
        """
        Convert a list of (convex_id, shard) tuples to dictionary format.
        
        Args:
            shard_tuples: List of (convex_id, shard) tuples
            user_id: User ID for fallback
            
        Returns:
            List of shard dictionaries
        """
        return [
            ShardDictConverter.shard_to_dict(convex_id, shard, user_id)
            for convex_id, shard in shard_tuples
        ]


class MetricsBuilder:
    """Builder for consistent metrics construction."""
    
    @staticmethod
    def build_fullness_metrics(status_info: Dict[str, Any], max_tokens: int, max_words: int, max_items: int) -> Dict[str, Any]:
        """
        Build fullness metrics dictionary from status info and thresholds.
        
        Args:
            status_info: Status information containing current counts
            max_tokens: Maximum token threshold
            max_words: Maximum word threshold  
            max_items: Maximum item threshold
            
        Returns:
            Dict containing fullness metrics
        """
        return {
            "current_tokens": status_info["total_tokens"],
            "max_tokens": max_tokens,
            "current_words": status_info["total_words"],
            "max_words": max_words,
            "current_items": status_info["dam_size"],
            "max_items": max_items,
            "token_percentage": status_info.get("token_percentage", 0),
            "word_percentage": status_info.get("word_percentage", 0),
            "item_percentage": status_info.get("item_percentage", 0),
            "overall_percentage": status_info.get("overall_percentage", 0),
            "fullness_status": status_info.get("fullness_status", "unknown"),
            "token_progress": status_info.get("token_progress", "unknown"),
            "word_progress": status_info.get("word_progress", "unknown"),
            "item_progress": status_info.get("item_progress", "unknown"),
            "overall_progress": status_info.get("overall_progress", "unknown")
        }
