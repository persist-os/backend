"""
Shard Management System

Handles proper programmatic field management for crystal shards including:
- Extraction timestamp tracking
- Reference counting and usage tracking
- Shard relationship management (connects_to, reinforces, contradicts) using embeddings
- Source linkage preservation
- Automatic field population during shard creation and updates

Uses embedding-based similarity calculations for more accurate relationship detection:
- Cosine similarity on pre-computed embeddings for content similarity
- Semantic analysis for contradiction and reinforcement detection
- Fallback to keyword-based analysis when embeddings unavailable

Ensures all shard metadata is properly tracked programmatically.
"""

import logging
from typing import List, Dict, Optional, Set
from datetime import datetime
import numpy as np
from sklearn.metrics.pairwise import cosine_similarity

from app.models.shard_models import CrystalShard
from app.convex_toolkit.api.shard_convex import update_shard
from app.convex_toolkit.api.shard_convex import get_shards

logger = logging.getLogger(__name__)

class ShardManagementSystem:
    """
    Manages shard lifecycle and programmatic field population.
    
    Uses embedding-based similarity calculations for relationship detection:
    - Content similarity via cosine similarity on embeddings
    - Contradiction detection via semantic analysis
    - Reinforcement detection via high similarity thresholds
    - Fallback to keyword-based analysis when embeddings unavailable
    """
    
    def __init__(self):
        self.relationship_similarity_threshold = 0.6
        
    async def process_shard_with_management(
        self, 
        user_id: str, 
        shard: CrystalShard,
        source_content: str = "",
        source_id: Optional[str] = None,
        source_type: Optional[str] = None
    ) -> CrystalShard:
        """
        Process a shard with proper programmatic field management.
        """
        try:
            logger.info(f"🔧 [SHARD MGMT] Processing shard for user {user_id}")
            
            # Set programmatic fields
            managed_shard = await self._populate_programmatic_fields(
                user_id, shard, source_content, source_id, source_type
            )
            
            # Update relationships with existing shards
            await self._update_shard_relationships(user_id, managed_shard)
            
            # Update reference tracking for related shards
            await self._update_reference_tracking(user_id, managed_shard)
            
            return managed_shard
            
        except Exception as e:
            logger.error(f"❌ [SHARD MGMT] Error processing shard: {str(e)}")
            raise

    async def _populate_programmatic_fields(
        self, 
        user_id: str, 
        shard: CrystalShard,
        source_content: str,
        source_id: Optional[str],
        source_type: Optional[str]
    ) -> CrystalShard:
        """
        Populate all programmatic fields that shouldn't be AI-generated.
        """
        try:
            now = int(datetime.now().timestamp() * 1000)
            
            # Core tracking fields
            shard.extraction_timestamp = now
            shard.last_referenced = now
            shard.reference_count = 0  # Will be incremented when used
            
            # Source tracking
            if source_id:
                shard.source_ids = shard.source_ids or []
                if source_id not in shard.source_ids:
                    shard.source_ids.append(source_id)
            
            if source_type:
                shard.source_type = source_type
            
            # Extraction method determination
            shard.extraction_method = self._determine_extraction_method(source_content, shard)
            
            # Recency weight based on content age
            shard.recency_weight = self._calculate_recency_weight(source_content, now)
            
            # Linguistic intensity analysis
            shard.linguistic_intensity = self._analyze_linguistic_intensity(shard.exact_quote or "")
            
            # Specificity analysis
            shard.specificity = self._analyze_specificity(shard.what_it_reveals or "")
            
            # Initialize relationship arrays (will be populated by relationship analysis)
            shard.connects_to = shard.connects_to or []
            shard.reinforces = shard.reinforces or []
            shard.contradicts = shard.contradicts or []
            
            # Ensure shard status is properly set (critical for lifecycle tracking)
            if not shard.shard_status:
                shard.shard_status = "unprocessed"  # Explicitly set status for new shards
            
            # Timestamps
            shard.createdAt = now
            shard.updatedAt = now
            
            logger.debug(f"✅ [SHARD MGMT] Populated programmatic fields for shard")
            return shard
            
        except Exception as e:
            logger.error(f"Error populating shard fields: {str(e)}")
            raise

    def _determine_extraction_method(self, source_content: str, shard: CrystalShard) -> str:
        """
        Determine how the shard was extracted based on content analysis.
        """
        try:
            exact_quote = shard.exact_quote or ""
            
            # Check if exact quote appears in source content
            if exact_quote and exact_quote.lower() in source_content.lower():
                return "direct_quote"
            
            # Check for behavioral indicators
            behavioral_keywords = ["always", "never", "tends to", "usually", "often", "typically"]
            if any(keyword in (shard.what_it_reveals or "").lower() for keyword in behavioral_keywords):
                return "behavioral_inference"
            
            # Default to pattern synthesis
            return "pattern_synthesis"
            
        except Exception as e:
            logger.error(f"Error determining extraction method: {str(e)}")
            return "pattern_synthesis"

    def _calculate_recency_weight(self, source_content: str, extraction_time: int) -> str:
        """
        Calculate recency weight based on content indicators and extraction time.
        """
        try:
            # Look for temporal indicators in content
            recent_indicators = ["today", "recently", "now", "currently", "this week"]
            moderate_indicators = ["last month", "lately", "these days"]
            old_indicators = ["used to", "back then", "previously", "in the past"]
            
            content_lower = source_content.lower()
            
            if any(indicator in content_lower for indicator in recent_indicators):
                return "recent"
            elif any(indicator in content_lower for indicator in moderate_indicators):
                return "moderate"
            elif any(indicator in content_lower for indicator in old_indicators):
                return "old"
            
            # Default based on extraction time (within last 7 days = recent)
            days_old = (datetime.now().timestamp() * 1000 - extraction_time) / (1000 * 60 * 60 * 24)
            
            if days_old <= 7:
                return "recent"
            elif days_old <= 30:
                return "moderate"
            else:
                return "old"
                
        except Exception as e:
            logger.error(f"Error calculating recency weight: {str(e)}")
            return "moderate"

    def _analyze_linguistic_intensity(self, text: str) -> str:
        """
        Analyze linguistic intensity of the shard content using embeddings when available.
        """
        try:
            if not text:
                return "weak"
            
            # For now, we'll keep the keyword-based approach as embeddings don't directly
            # encode linguistic intensity. Future enhancement could use sentiment analysis
            # or specialized intensity embeddings.
            
            # Strong intensity indicators
            strong_words = ["absolutely", "completely", "totally", "extremely", "incredibly", "always", "never", "definitely", "certainly"]
            moderate_words = ["very", "quite", "really", "often", "usually", "typically", "pretty", "rather"]
            
            text_lower = text.lower()
            
            strong_count = sum(1 for word in strong_words if word in text_lower)
            moderate_count = sum(1 for word in moderate_words if word in text_lower)
            
            if strong_count >= 2 or (strong_count >= 1 and moderate_count >= 1):
                return "strong"
            elif strong_count >= 1 or moderate_count >= 2:
                return "moderate"
            else:
                return "weak"
                
        except Exception as e:
            logger.error(f"Error analyzing linguistic intensity: {str(e)}")
            return "weak"

    def _analyze_specificity(self, text: str) -> str:
        """
        Analyze specificity level of the shard content.
        """
        try:
            if not text:
                return "vague"
            
            # Specific indicators
            specific_indicators = ["exactly", "precisely", "specifically", "particularly", "especially"]
            vague_indicators = ["somewhat", "kind of", "sort of", "maybe", "possibly", "generally"]
            
            # Numbers, dates, specific names indicate high specificity
            import re
            has_numbers = bool(re.search(r'\d+', text))
            has_specific_times = bool(re.search(r'\b(monday|tuesday|wednesday|thursday|friday|saturday|sunday|\d{1,2}:\d{2}|\d{1,2}am|\d{1,2}pm)\b', text.lower()))
            
            text_lower = text.lower()
            
            specific_count = sum(1 for indicator in specific_indicators if indicator in text_lower)
            vague_count = sum(1 for indicator in vague_indicators if indicator in text_lower)
            
            if specific_count >= 1 or has_numbers or has_specific_times:
                return "very_specific"
            elif vague_count >= 1:
                return "vague"
            else:
                return "specific"
                
        except Exception as e:
            logger.error(f"Error analyzing specificity: {str(e)}")
            return "specific"

    async def _update_shard_relationships(self, user_id: str, new_shard: CrystalShard):
        """
        Update relationships between shards (connects_to, reinforces, contradicts).
        """
        try:
            logger.debug(f"🔗 [SHARD MGMT] Updating shard relationships for user {user_id}")
            
            # Get existing shards for comparison
            existing_shards = await self._get_existing_shards(user_id)
            
            connects_to = []
            reinforces = []
            contradicts = []
            
            for existing_shard in existing_shards:
                # Skip if it's the same shard (compare Convex IDs)
                if hasattr(existing_shard, 'convex_id') and hasattr(new_shard, 'convex_id') and existing_shard.convex_id == new_shard.convex_id:
                    continue
                
                relationship = self._analyze_shard_relationship(new_shard, existing_shard, user_id)
                
                # Use Convex document ID for relationships
                existing_shard_id = getattr(existing_shard, 'convex_id', None)
                if existing_shard_id and relationship:
                    if relationship == "connects":
                        connects_to.append(existing_shard_id)
                    elif relationship == "reinforces":
                        reinforces.append(existing_shard_id)
                    elif relationship == "contradicts":
                        contradicts.append(existing_shard_id)
            
            # Update the new shard's relationships
            new_shard.connects_to = connects_to
            new_shard.reinforces = reinforces
            new_shard.contradicts = contradicts
            
            logger.debug(f"📊 [SHARD MGMT] Relationships: {len(connects_to)} connects, {len(reinforces)} reinforces, {len(contradicts)} contradicts")
            
        except Exception as e:
            logger.error(f"Error updating shard relationships: {str(e)}")

    async def _get_existing_shards(self, user_id: str) -> List[CrystalShard]:
        """Get existing shards for relationship analysis."""
        try:
            response = await get_shards(user_id, limit=1000)
            if response.success:
                shard_data = response.data if response.data else []
                return [CrystalShard(**data) for data in shard_data if isinstance(data, dict)]
            return []
        except Exception as e:
            logger.error(f"Error fetching existing shards: {str(e)}")
            return []

    def _analyze_shard_relationship(self, shard1: CrystalShard, shard2: CrystalShard, user_id: str = None) -> Optional[str]:
        """
        Analyze relationship between two shards.
        """
        try:
            # Same dimension = potential relationship
            if shard1.dimension != shard2.dimension:
                return None
            
            # Analyze content similarity
            similarity = self._calculate_content_similarity(shard1, shard2, user_id)
            
            if similarity < self.relationship_similarity_threshold:
                return None
            
            # Check for contradiction indicators
            if self._are_shards_contradictory(shard1, shard2):
                return "contradicts"
            
            # Check for reinforcement
            if self._do_shards_reinforce(shard1, shard2):
                return "reinforces"
            
            # Default to connects
            return "connects"
            
        except Exception as e:
            logger.error(f"Error analyzing shard relationship: {str(e)}")
            return None

    def _calculate_content_similarity(self, shard1: CrystalShard, shard2: CrystalShard, user_id: str = None) -> float:
        """Calculate content similarity between shards using embeddings from contentEmbeddings table."""
        try:
            # Get embeddings from contentEmbeddings table
            import asyncio
            from app.convex_toolkit.api.vector_search_convex import get_embeddings_by_content_ids
            
            # Extract shard IDs
            shard1_id = getattr(shard1, 'convex_id', None)
            shard2_id = getattr(shard2, 'convex_id', None)
            
            if not shard1_id or not shard2_id:
                return self._fallback_text_similarity(shard1, shard2)
            
            # Fetch embeddings from contentEmbeddings table
            try:
                if not user_id:
                    return self._fallback_text_similarity(shard1, shard2)
                
                # Use asyncio.run since this is called from sync context
                loop = asyncio.get_event_loop()
                if loop.is_running():
                    # If we're already in an async context, create a task
                    task = asyncio.create_task(self._get_shard_embeddings(user_id, [shard1_id, shard2_id]))
                    embeddings_dict = loop.run_until_complete(task)
                else:
                    embeddings_dict = loop.run_until_complete(self._get_shard_embeddings(user_id, [shard1_id, shard2_id]))
                
                if shard1_id in embeddings_dict and shard2_id in embeddings_dict:
                    # Calculate cosine similarity using embeddings
                    similarity = cosine_similarity([embeddings_dict[shard1_id]], [embeddings_dict[shard2_id]])[0][0]
                    return float(similarity)
                else:
                    return self._fallback_text_similarity(shard1, shard2)
                    
            except Exception as embedding_error:
                logger.warning(f"Embedding similarity calculation failed: {str(embedding_error)} - using text similarity")
                return self._fallback_text_similarity(shard1, shard2)
            
        except Exception as e:
            logger.error(f"Error calculating content similarity: {str(e)}")
            return 0.0
    
    async def _get_shard_embeddings(self, user_id: str, shard_ids: List[str]) -> Dict[str, List[float]]:
        """Get embeddings for shards from contentEmbeddings table."""
        try:
            from app.convex_toolkit.api.vector_search_convex import get_embeddings_by_content_ids
            
            response = await get_embeddings_by_content_ids(
                user_id=user_id,
                content_type="shard",
                content_ids=shard_ids
            )
            
            if response.success and response.data:
                embeddings_dict = {}
                for item in response.data:
                    content_id = item.get("contentId")
                    embedding = item.get("embedding")
                    if content_id and embedding:
                        embeddings_dict[content_id] = embedding
                return embeddings_dict
            
            return {}
            
        except Exception as e:
            logger.error(f"Error fetching shard embeddings: {str(e)}")
            return {}
    
    def _fallback_text_similarity(self, shard1: CrystalShard, shard2: CrystalShard) -> float:
        """Fallback text-based similarity calculation."""
        text1 = f"{shard1.what_it_reveals or ''} {shard1.exact_quote or ''}"
        text2 = f"{shard2.what_it_reveals or ''} {shard2.exact_quote or ''}"
        
        if not text1.strip() or not text2.strip():
            return 0.0
        
        words1 = set(text1.lower().split())
        words2 = set(text2.lower().split())
        
        if not words1 or not words2:
            return 0.0
        
        intersection = words1.intersection(words2)
        union = words1.union(words2)
        
        return len(intersection) / len(union) if union else 0.0

    def _are_shards_contradictory(self, shard1: CrystalShard, shard2: CrystalShard) -> bool:
        """Check if shards contradict each other using text analysis."""
        try:
            # Use text-based contradiction detection
            contradiction_pairs = [
                ("always", "never"),
                ("loves", "hates"),
                ("prefers", "avoids"),
                ("enjoys", "dislikes"),
                ("early", "late"),
                ("organized", "disorganized"),
                ("yes", "no"),
                ("agree", "disagree"),
                ("support", "oppose"),
                ("like", "dislike")
            ]
            
            text1 = f"{shard1.what_it_reveals or ''} {shard1.exact_quote or ''}".lower()
            text2 = f"{shard2.what_it_reveals or ''} {shard2.exact_quote or ''}".lower()
            
            for word1, word2 in contradiction_pairs:
                if (word1 in text1 and word2 in text2) or (word2 in text1 and word1 in text2):
                    return True
            
            return False
            
        except Exception as e:
            logger.error(f"Error checking contradiction: {str(e)}")
            return False

    def _do_shards_reinforce(self, shard1: CrystalShard, shard2: CrystalShard) -> bool:
        """Check if shards reinforce each other using text analysis."""
        try:
            # Use text-based reinforcement detection
            reinforcement_words = ["consistently", "always", "repeatedly", "often", "typically", "usually", "regularly"]
            
            text1 = f"{shard1.what_it_reveals or ''} {shard1.exact_quote or ''}".lower()
            text2 = f"{shard2.what_it_reveals or ''} {shard2.exact_quote or ''}".lower()
            
            # High content similarity + reinforcement words = reinforcement
            similarity = self._fallback_text_similarity(shard1, shard2)
            
            has_reinforcement_words = any(
                word in text1 or word in text2 for word in reinforcement_words
            )
            
            return similarity > 0.7 and has_reinforcement_words
            
        except Exception as e:
            logger.error(f"Error checking reinforcement: {str(e)}")
            return False

    async def _update_reference_tracking(self, user_id: str, shard: CrystalShard):
        """
        Update reference tracking for related shards.
        """
        try:
            # When a new shard is created, increment reference counts for related shards
            # These arrays contain Convex document IDs, not shard_ids
            related_convex_ids = (shard.connects_to or []) + (shard.reinforces or []) + (shard.contradicts or [])
            
            # Use batch operation for atomicity
            if related_convex_ids:
                await self._batch_increment_shard_reference_counts(user_id, related_convex_ids)
                
        except Exception as e:
            logger.error(f"Error updating reference tracking: {str(e)}")

    async def _batch_increment_shard_reference_counts(self, user_id: str, convex_shard_ids: List[str]):
        """Batch increment reference counts for multiple shards atomically."""
        try:
            now = int(datetime.now().timestamp() * 1000)
            
            # Use existing batch_mutate_shards function for atomicity
            operations = [
                {
                    "type": "update",
                    "id": convex_shard_id,
                    "data": {
                        "reference_count": "INCREMENT",  # Special operation to increment
                        "last_referenced": now,
                        "updatedAt": now
                    }
                }
                for convex_shard_id in convex_shard_ids
            ]
            
            from app.convex_toolkit.api.shard_convex import batch_mutate_shards
            response = await batch_mutate_shards(operations)
            
            if not response.success:
                raise Exception(f"Batch operation failed: {response.error}")
                
        except Exception as e:
            logger.error(f"Error in batch reference count update: {str(e)}")
            # Fallback to individual updates if batch operation fails
            logger.warning(f"Batch operation failed, using individual updates: {str(e)}")
            for convex_shard_id in convex_shard_ids:
                try:
                    await self._increment_shard_reference_count(user_id, convex_shard_id)
                except Exception as individual_error:
                    logger.error(f"Individual reference count update failed for {convex_shard_id}: {str(individual_error)}")

    async def _increment_shard_reference_count(self, user_id: str, convex_shard_id: str):
        """Increment reference count for a shard using its Convex document ID."""
        try:
            now = int(datetime.now().timestamp() * 1000)
            
            # Update shard reference tracking using the Convex document ID directly
            response = await update_shard(
                shard_id=convex_shard_id,
                shard_data={
                    "reference_count": "INCREMENT",  # Special operation to increment
                    "last_referenced": now,
                    "updatedAt": now
                }
            )
            
            if not response.success:
                logger.warning(f"Failed to increment reference count for shard {convex_shard_id}: {response.error or 'Unknown error'}")
            else:
                logger.debug(f"✅ [SHARD MGMT] Incremented reference count for shard {convex_shard_id}")
            
        except Exception as e:
            logger.error(f"Error incrementing shard reference count: {str(e)}")

    async def update_shard_usage_on_crystal_formation(
        self, 
        user_id: str, 
        convex_shard_ids: List[str]
    ):
        """
        Update shard usage tracking when shards are used in crystal formation.
        """
        try:
            logger.info(f"📈 [SHARD MGMT] Updating usage for {len(convex_shard_ids)} shards")
            
            # Use batch operation for atomicity
            if convex_shard_ids:
                await self._batch_increment_shard_reference_counts(user_id, convex_shard_ids)
                
        except Exception as e:
            logger.error(f"Error updating shard usage: {str(e)}")


# Global instance
shard_management_system = ShardManagementSystem()


# Convenience functions
async def process_shard_with_management(
    user_id: str, 
    shard: CrystalShard,
    source_content: str = "",
    source_id: Optional[str] = None,
    source_type: Optional[str] = None
) -> CrystalShard:
    """Process shard with proper field management."""
    return await shard_management_system.process_shard_with_management(
        user_id, shard, source_content, source_id, source_type
    )

async def update_shard_usage_tracking(user_id: str, convex_shard_ids: List[str]):
    """Update shard usage when used in crystal formation."""
    return await shard_management_system.update_shard_usage_on_crystal_formation(
        user_id, convex_shard_ids
    )
