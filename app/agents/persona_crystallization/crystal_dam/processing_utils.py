"""
Processing utilities for crystal dam operations.
Consolidates common patterns and helper functions.

Features: 
- Input normalization for unified processing
- Formation eligibility check
- Shard dictionary conversion
- Metrics building
- Processing status helper
"""
import asyncio
import logging
import time
from typing import Dict, Any, List, Tuple, Union, Optional
from app.models.crystal_dam_models import DamContent

logger = logging.getLogger(__name__)


class InputNormalizer:
    """
    Unified input normalization for dual species processing.
    
    Eliminates repetitive extraction logic by normalizing all input types
    (List[Dict], List[DamContent]) to a single internal format.
    """
    
    @staticmethod
    def normalize_batch_input(
        batch_content: Union[List[Dict], List[DamContent]],
        user_id: str
    ) -> Dict[str, Any]:
        """
        Normalize any batch input type to unified format.
        
        Args:
            batch_content: Either List[Dict] or List[DamContent]
            user_id: User identifier for logging
            
        Returns:
            Dict with normalized data:
            - combined_text: Formatted content string
            - context: Dict with project_id, widget_id, conversation_id
            - source_ids: List of source IDs for linkage
            - batch_metadata: Dict with processing metadata
            - content_type: "dict" or "DamContent" for debugging
        """
        if not batch_content:
            return {
                "combined_text": "",
                "context": {"project_id": None, "widget_id": None, "conversation_id": None},
                "source_ids": [],
                "batch_metadata": {"batch_size": 0, "processed_at": time.time(), "user_id": user_id},
                "content_type": "empty"
            }
        
        # Detect input type
        is_dict_content = isinstance(batch_content[0], dict)
        content_type = "dict" if is_dict_content else "DamContent"
        
        logger.debug(f"[INPUT_NORMALIZER] Normalizing {content_type} content - user: {user_id}, items: {len(batch_content)}")
        
        if is_dict_content:
            # Raw dict content - extract 'content' field or stringify entire dict
            combined_text = "\n\n".join([
                content.get('content', str(content)) 
                for content in batch_content
            ])
            
            # Extract source IDs from serialized dict content
            source_ids = [item.get('source_id') for item in batch_content if item.get('source_id')]
            
            # Extract context from serialized dict content
            context = {
                "project_id": batch_content[0].get('project_id') if batch_content else None,
                "widget_id": batch_content[0].get('widget_id') if batch_content else None,
                "conversation_id": batch_content[0].get('conversation_id') if batch_content else None
            }
            
            # Create simple metadata for raw dict content
            batch_metadata = {
                "batch_size": len(batch_content),
                "processed_at": time.time(),
                "user_id": user_id
            }
        else:
            # DamContent objects - use specialized functions for proper extraction
            from app.agents.persona_crystallization.crystal_dam.dam_storage import (
                combine_content_text,
                create_batch_metadata
            )
            from app.agents.persona_crystallization.crystal_dam.batch_processor import (
                extract_context_from_batch,
                extract_source_ids_from_batch
            )
            
            combined_text = combine_content_text(batch_content)
            batch_metadata = create_batch_metadata(batch_content)
            
            # Extract context from DamContent objects
            context = extract_context_from_batch(batch_content)
            source_ids = extract_source_ids_from_batch(batch_content)
        
        logger.info(f"[INPUT_NORMALIZER] Normalized - user: {user_id}, type: {content_type}, "
                   f"text_length: {len(combined_text)}, source_ids: {len(source_ids)}, context: {context}")
        
        return {
            "combined_text": combined_text,
            "context": context,
            "source_ids": source_ids,
            "batch_metadata": batch_metadata,
            "content_type": content_type
        }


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
            
            from app.background_jobs.job_trigger import trigger_background_job
            from app.background_jobs.types.job_types import JobType, JobPriority
            
            # Trigger cognitive field formation job
            job_id = await trigger_background_job(
                job_type=JobType.COGNITIVE_FIELD_FORMATION,
                user_id=user_id,
                payload={"trigger_source": "processing_utils"},
                priority=JobPriority.NORMAL
            )
            
            if job_id:
                logger.info(f"✅ [FORMATION CHECK] Formation triggered for user {user_id}, job_id: {job_id}")
                result = {"triggered": True, "job_id": job_id}
            else:
                logger.debug(f"ℹ️ [FORMATION CHECK] Formation not triggered for user {user_id} (queue unavailable)")
                result = {"triggered": False, "reason": "queue_unavailable"}
            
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
