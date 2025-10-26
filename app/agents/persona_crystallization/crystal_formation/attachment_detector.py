"""
Crystal Attachment Detection System - Hybrid Approach

This module implements a hybrid attachment-first approach for crystal formation that combines
vector similarity with metadata validation for more reliable attachment decisions.

HYBRID APPROACH:
1. Vector Similarity Search: Find semantically similar crystals using content embeddings
2. Metadata Validation: Ensure compatibility using structured metadata (dimensions, confidence, etc.)
3. Combined Scoring: Weight both approaches for final attachment decision
4. Fallback: Use metadata-only approach if vector search fails

BENEFITS:
- Rich semantic understanding from vector similarity
- Domain-specific validation from metadata
- Reliable fallback mechanism
- More accurate attachment decisions

WORKFLOW:
1. Check if new shard clusters can be attached to existing crystals
2. Only create new crystals for clusters that couldn't be attached
3. Prioritizes crystal evolution over creation

This aligns with the goal of "updating and evolving crystals rather than creating new ones."
"""

import logging
from typing import List, Dict, Tuple, Optional
from app.models.crystal_models import Crystal
from app.models.shard_models import CrystalShard
from app.convex_toolkit.api.crystal_convex import get_crystals
from app.convex_toolkit.convex_response_handler import unwrap_convex_list
from app.convex_toolkit.api.vector_search_convex import (
    get_average_embedding,
    search_by_embedding
)
from app.agents.shared_services.embedding_service import EmbeddingRequest, embedding_service

logger = logging.getLogger(__name__)


def _ensure_user_id_in_crystal_data(crystal_data: Dict, user_id: str) -> Dict:
    """Insert user_id into crystal data for Pydantic validation."""
    crystal_data['user_id'] = user_id
    return crystal_data


class CrystalAttachmentDetector:
    """
    Hybrid attachment detector that combines vector similarity with metadata validation
    for more reliable crystal attachment decisions.
    
    Approach:
    1. Vector similarity search to find semantically similar crystals
    2. Metadata validation to ensure compatibility
    3. Combined scoring from both approaches
    4. Fallback to metadata-only approach if embeddings unavailable
    
    Uses both:
    - Vector similarity (semantic content matching)
    - Metadata validation (dimension, confidence, relationships, temporal, evidence)
    """
    
    def __init__(self):
        # Vector similarity weights
        self.vector_similarity_weight = 0.6  # Primary: semantic content similarity
        self.metadata_validation_weight = 0.4  # Secondary: metadata compatibility
        
        # Metadata validation weights (for fallback and validation)
        self.dimension_match_weight = 0.4  # Primary dimension alignment
        self.confidence_alignment_weight = 0.25  # Confidence compatibility
        self.relationship_weight = 0.2  # connects_to/contradicts analysis
        self.temporal_weight = 0.1  # Recency and temporal context
        self.evidence_weight = 0.05  # Evidence strength alignment
        
        # Attachment thresholds
        self.attachment_threshold = 0.6  # Minimum combined score for attachment
        self.vector_similarity_threshold = 0.4  # Minimum vector similarity
        self.metadata_validation_threshold = 0.5  # Minimum metadata compatibility
    
    async def find_attachment_opportunities(
        self,
        user_id: str,
        shard_clusters: Dict[str, List[CrystalShard]]
    ) -> Tuple[Dict[str, str], Dict[str, List[CrystalShard]]]:
        """
        Find which clusters can be attached to existing crystals vs need new crystals.
        
        Args:
            user_id: User identifier
            shard_clusters: Dictionary of cluster_name -> [shards]
            
        Returns:
            Tuple of (attachment_mappings, remaining_clusters)
            - attachment_mappings: {cluster_name: crystal_id} for clusters that can be attached
            - remaining_clusters: {cluster_name: [shards]} for clusters that need new crystals
        """
        try:
            logger.info(f"🔍 [ATTACHMENT DETECTOR] Analyzing {len(shard_clusters)} clusters for attachment opportunities")
            
            # Get existing crystals
            existing_crystals = await self._get_existing_crystals(user_id)
            if not existing_crystals:
                logger.info(f"🔍 [ATTACHMENT DETECTOR] No existing crystals found - all clusters will create new crystals")
                return {}, shard_clusters
            
            logger.info(f"🔍 [ATTACHMENT DETECTOR] Found {len(existing_crystals)} existing crystals to check against")
            
            attachment_mappings = {}
            remaining_clusters = {}
            
            # Check each cluster for attachment opportunities
            for cluster_name, cluster_shards in shard_clusters.items():
                best_match = await self._find_best_crystal_match(
                    cluster_shards, existing_crystals
                )
                
                if best_match:
                    # Use convex_id (the actual database ID) instead of crystal_id (which defaults to empty string)
                    crystal_id = best_match.convex_id or best_match.crystal_id
                    if not crystal_id:
                        logger.warning(f"⚠️ [ATTACHMENT DETECTOR] Crystal '{best_match.name}' has no valid ID, skipping attachment")
                        remaining_clusters[cluster_name] = cluster_shards
                        continue
                    
                    attachment_mappings[cluster_name] = crystal_id
                    logger.info(f"✅ [ATTACHMENT DETECTOR] Cluster '{cluster_name}' can be attached to crystal '{best_match.name}' ({crystal_id})")
                else:
                    remaining_clusters[cluster_name] = cluster_shards
                    logger.info(f"🆕 [ATTACHMENT DETECTOR] Cluster '{cluster_name}' needs new crystal - no suitable existing match")
            
            logger.info(f"🔍 [ATTACHMENT DETECTOR] Results: {len(attachment_mappings)} attachments, {len(remaining_clusters)} new crystals needed")
            return attachment_mappings, remaining_clusters
            
        except Exception as e:
            logger.error(f"❌ [ATTACHMENT DETECTOR] Error finding attachment opportunities: {str(e)}")
            # Fallback: treat all clusters as needing new crystals
            return {}, shard_clusters
    
    async def _get_existing_crystals(self, user_id: str) -> List[Crystal]:
        """Get existing crystals for the user."""
        try:
            response = await get_crystals(user_id, limit=50)
            crystal_data = unwrap_convex_list(response, context="existing_crystals")
            # Ensure user_id is included in each crystal data dict
            crystals = []
            for data in crystal_data:
                data = _ensure_user_id_in_crystal_data(data, user_id)
                crystals.append(Crystal(**data))
            return crystals
        except Exception as e:
            logger.error(f"❌ [ATTACHMENT DETECTOR] Error fetching existing crystals: {str(e)}")
            return []
    
    async def _find_best_crystal_match(
        self, 
        cluster_shards: List[CrystalShard], 
        existing_crystals: List[Crystal]
    ) -> Optional[Crystal]:
        """
        Find the best existing crystal match using hybrid vector similarity + metadata validation.
        
        Args:
            cluster_shards: Shards in the cluster
            existing_crystals: Available existing crystals
            
        Returns:
            Best matching crystal or None if no good match found
        """
        if not cluster_shards or not existing_crystals:
            return None
        
        try:
            # Try hybrid approach first (vector similarity + metadata validation)
            # We need to get user_id from the calling context - for now, we'll extract it from crystals
            user_id = existing_crystals[0].user_id if existing_crystals else ""
            best_match = await self._find_best_match_hybrid(cluster_shards, existing_crystals, user_id)
            if best_match:
                return best_match
            
            # Fallback to metadata-only approach if hybrid fails
            logger.info("🔄 [ATTACHMENT DETECTOR] Hybrid approach failed, falling back to metadata-only")
            return self._find_best_match_metadata_only(cluster_shards, existing_crystals)
            
        except Exception as e:
            logger.warning(f"⚠️ [ATTACHMENT DETECTOR] Hybrid matching failed: {str(e)}, using metadata-only fallback")
            return self._find_best_match_metadata_only(cluster_shards, existing_crystals)
    
    async def _find_best_match_hybrid(
        self, 
        cluster_shards: List[CrystalShard], 
        existing_crystals: List[Crystal],
        user_id: str
    ) -> Optional[Crystal]:
        """Find best match using vector similarity + metadata validation."""
        # Step 1: Find semantically similar crystals using PRE-COMPUTED embeddings
        similar_crystals = await self._find_similar_crystals_by_vector(
            cluster_shards, user_id, existing_crystals
        )
        
        if not similar_crystals:
            logger.info("🔍 [ATTACHMENT DETECTOR] No vector-similar crystals found")
            return None
        
        # Step 3: Validate and score each similar crystal using metadata
        best_match = None
        best_combined_score = 0.0
        
        for crystal, vector_similarity in similar_crystals:
            # Calculate metadata validation score
            metadata_score = self._calculate_metadata_validation_score(cluster_shards, crystal)
            
            # Skip if metadata validation fails
            if metadata_score < self.metadata_validation_threshold:
                logger.debug(f"❌ [ATTACHMENT DETECTOR] Crystal {crystal.name} failed metadata validation: {metadata_score:.2f}")
                continue
            
            # Calculate combined score
            combined_score = (
                vector_similarity * self.vector_similarity_weight +
                metadata_score * self.metadata_validation_weight
            )
            
            if combined_score > best_combined_score and combined_score >= self.attachment_threshold:
                best_combined_score = combined_score
                best_match = crystal
                logger.debug(f"✅ [ATTACHMENT DETECTOR] Crystal {crystal.name}: vector={vector_similarity:.2f}, metadata={metadata_score:.2f}, combined={combined_score:.2f}")
        
        if best_match:
            logger.info(f"🎯 [ATTACHMENT DETECTOR] Best hybrid match: {best_match.name} (combined score: {best_combined_score:.2f})")
        
        return best_match
    
    def _find_best_match_metadata_only(
        self, 
        cluster_shards: List[CrystalShard], 
        existing_crystals: List[Crystal]
    ) -> Optional[Crystal]:
        """Find best match using metadata-only approach (original method)."""
        cluster_dimension = cluster_shards[0].dimension if cluster_shards else "unknown"
        cluster_themes = self._extract_cluster_themes(cluster_shards)
        
        best_match = None
        best_score = 0.0
        
        for crystal in existing_crystals:
            # Check dimension compatibility
            if not self._is_dimension_compatible(cluster_dimension, crystal):
                continue
            
            # Calculate metadata-only similarity score
            score = self._calculate_similarity_score(cluster_shards, cluster_themes, crystal)
            
            if score > best_score and score >= self.attachment_threshold:
                best_score = score
                best_match = crystal
        
        if best_match:
            logger.debug(f"🔍 [ATTACHMENT DETECTOR] Best metadata-only match: {best_match.name} (score: {best_score:.2f})")
        
        return best_match
    
    async def _find_similar_crystals_by_vector(
        self, 
        cluster_shards: List[CrystalShard],
        user_id: str,
        existing_crystals: List[Crystal]
    ) -> List[Tuple[Crystal, float]]:
        """Find crystals similar to cluster using PRE-COMPUTED embeddings (no generation)."""
        try:
            # 1. Get shard IDs from cluster
            shard_ids = []
            for shard in cluster_shards:
                shard_id = shard.shard_id if hasattr(shard, 'shard_id') and shard.shard_id else None
                if not shard_id and hasattr(shard, 'convex_id'):
                    shard_id = shard.convex_id
                if shard_id:
                    shard_ids.append(shard_id)
            
            if not shard_ids:
                logger.warning("⚠️ [ATTACHMENT DETECTOR] No valid shard IDs found in cluster")
                return []
            
            logger.debug(f"🔍 [ATTACHMENT DETECTOR] Getting average embedding for {len(shard_ids)} shards")
            
            # 2. Get average embedding for cluster (uses existing shard embeddings)
            embedding_response = await get_average_embedding(
                user_id=user_id,
                content_type="shard",
                content_ids=shard_ids
            )
            
            if not embedding_response.success or not embedding_response.data:
                logger.warning(f"⚠️ [ATTACHMENT DETECTOR] Failed to get cluster embedding: {embedding_response.error}")
                return []
            
            cluster_embedding = embedding_response.data
            logger.debug(f"✅ [ATTACHMENT DETECTOR] Got cluster embedding (dim={len(cluster_embedding)})")
            
            # 3. Search crystals using cluster embedding (no generation needed)
            search_response = await search_by_embedding(
                user_id=user_id,
                embedding=cluster_embedding,
                content_types=["crystal"],
                limit=len(existing_crystals),
                threshold=self.vector_similarity_threshold
            )
            
            if not search_response.success or not search_response.data:
                logger.warning("⚠️ [ATTACHMENT DETECTOR] Vector search by embedding failed or returned no results")
                return []
            
            # 4. Map search results to crystals
            similar_crystals = []
            crystal_map = {crystal.convex_id or crystal.crystal_id: crystal for crystal in existing_crystals}
            
            for result in search_response.data:
                crystal_id = result.get("contentId")
                similarity_score = result.get("score", 0.0)
                
                if crystal_id in crystal_map and similarity_score >= self.vector_similarity_threshold:
                    similar_crystals.append((crystal_map[crystal_id], similarity_score))
            
            # Sort by similarity score (highest first)
            similar_crystals.sort(key=lambda x: x[1], reverse=True)
            
            logger.debug(f"🔍 [ATTACHMENT DETECTOR] Found {len(similar_crystals)} vector-similar crystals")
            return similar_crystals
            
        except Exception as e:
            logger.error(f"❌ [ATTACHMENT DETECTOR] Error in vector similarity search: {str(e)}", exc_info=True)
            return []
    
    def _calculate_metadata_validation_score(
        self, 
        cluster_shards: List[CrystalShard], 
        crystal: Crystal
    ) -> float:
        """Calculate metadata validation score (reuses existing metadata scoring logic)."""
        cluster_themes = self._extract_cluster_themes(cluster_shards)
        return self._calculate_similarity_score(cluster_shards, cluster_themes, crystal)
    
    def _extract_cluster_themes(self, cluster_shards: List[CrystalShard]) -> List[str]:
        """Extract key themes from cluster shards."""
        themes = []
        for shard in cluster_shards:
            if hasattr(shard, 'what_it_reveals') and shard.what_it_reveals:
                # Extract key words from the revelation
                words = shard.what_it_reveals.lower().split()
                themes.extend([w for w in words if len(w) > 3])  # Filter short words
        return list(set(themes))  # Remove duplicates
    
    def _is_dimension_compatible(self, cluster_dimension: str, crystal: Crystal) -> bool:
        """Check if cluster dimension is compatible with crystal."""
        if not cluster_dimension or cluster_dimension == "unknown":
            return True  # Unknown dimensions are compatible with any crystal
        
        # Check primary dimension
        if crystal.dimension == cluster_dimension:
            return True
        
        # Check secondary dimensions
        if crystal.secondary_dimensions and cluster_dimension in crystal.secondary_dimensions:
            return True
        
        return False
    
    def _calculate_similarity_score(
        self, 
        cluster_shards: List[CrystalShard], 
        cluster_themes: List[str], 
        crystal: Crystal
    ) -> float:
        """
        Calculate robust similarity score using actual metadata fields.
        
        Returns score between 0.0 and 1.0, where 1.0 is perfect match.
        Uses real data instead of hardcoded mappings.
        """
        score = 0.0
        
        # 1. Dimension matching (40% weight) - Most important
        dimension_score = self._calculate_dimension_alignment(cluster_shards, crystal)
        score += dimension_score * self.dimension_match_weight
        
        # 2. Confidence alignment (25% weight) - Use actual numeric confidence
        confidence_score = self._calculate_confidence_alignment(cluster_shards, crystal)
        score += confidence_score * self.confidence_alignment_weight
        
        # 3. Relationship analysis (20% weight) - Use connects_to/contradicts data
        relationship_score = self._calculate_relationship_alignment(cluster_shards, crystal)
        score += relationship_score * self.relationship_weight
        
        # 4. Temporal relevance (10% weight) - Use recency and temporal context
        temporal_score = self._calculate_temporal_alignment(cluster_shards, crystal)
        score += temporal_score * self.temporal_weight
        
        # 5. Evidence strength (5% weight) - Use observation_count and time_span
        evidence_score = self._calculate_evidence_alignment(cluster_shards, crystal)
        score += evidence_score * self.evidence_weight
        
        return min(1.0, score)  # Cap at 1.0
    
    def _calculate_dimension_alignment(self, cluster_shards: List[CrystalShard], crystal: Crystal) -> float:
        """Calculate dimension alignment score using actual dimension fields."""
        if not cluster_shards or not crystal.dimension:
            return 0.0
        
        # Get cluster's primary dimension (most common dimension in cluster)
        dimension_counts = {}
        for shard in cluster_shards:
            if shard.dimension:
                dimension_counts[shard.dimension] = dimension_counts.get(shard.dimension, 0) + 1
        
        if not dimension_counts:
            return 0.0
        
        cluster_primary_dimension = max(dimension_counts, key=dimension_counts.get)
        
        # Perfect match with primary dimension
        if cluster_primary_dimension == crystal.dimension:
            return 1.0
        
        # Match with secondary dimensions
        if crystal.secondary_dimensions and cluster_primary_dimension in crystal.secondary_dimensions:
            return 0.8
        
        # Partial match (dimension contains similar words)
        cluster_words = set(cluster_primary_dimension.lower().split())
        crystal_words = set(crystal.dimension.lower().split())
        if crystal.secondary_dimensions:
            for sec_dim in crystal.secondary_dimensions:
                crystal_words.update(sec_dim.lower().split())
        
        overlap = len(cluster_words & crystal_words)
        if overlap > 0:
            return min(0.6, overlap / max(len(cluster_words), len(crystal_words)))
        
        return 0.0
    
    def _calculate_confidence_alignment(self, cluster_shards: List[CrystalShard], crystal: Crystal) -> float:
        """Calculate confidence alignment using actual numeric confidence values."""
        if not cluster_shards:
            return 0.0
        
        # Calculate cluster's average confidence from shard confidence_level
        cluster_confidences = []
        for shard in cluster_shards:
            if shard.confidence_level:
                # Convert string confidence to numeric
                confidence_map = {"low": 0.3, "medium": 0.6, "high": 0.9}
                numeric_confidence = confidence_map.get(shard.confidence_level.lower(), 0.5)
                cluster_confidences.append(numeric_confidence)
        
        if not cluster_confidences:
            return 0.5  # Neutral if no confidence data
        
        cluster_avg_confidence = sum(cluster_confidences) / len(cluster_confidences)
        
        # Get crystal's numeric confidence
        if crystal.confidence_score:
            confidence_map = {"low": 0.3, "medium": 0.6, "high": 0.9}
            crystal_confidence = confidence_map.get(crystal.confidence_score.lower(), 0.5)
        else:
            crystal_confidence = 0.5  # Default if no confidence data
        
        # Calculate alignment (closer values = higher score)
        confidence_diff = abs(cluster_avg_confidence - crystal_confidence)
        return max(0, 1 - confidence_diff)
    
    def _calculate_relationship_alignment(self, cluster_shards: List[CrystalShard], crystal: Crystal) -> float:
        """Calculate relationship alignment using connects_to/contradicts/reinforces data."""
        if not cluster_shards:
            return 0.0
        
        # Collect all relationship concepts from cluster shards
        cluster_connects = set()
        cluster_contradicts = set()
        cluster_reinforces = set()
        
        for shard in cluster_shards:
            if shard.connects_to:
                cluster_connects.update(shard.connects_to)
            if shard.contradicts:
                cluster_contradicts.update(shard.contradicts)
            if shard.reinforces:
                cluster_reinforces.update(shard.reinforces)
        
        # Check for contradictions first (deal breaker)
        if cluster_contradicts and crystal.name:
            crystal_name_words = set(crystal.name.lower().split())
            for contradict_concept in cluster_contradicts:
                if any(word in contradict_concept.lower() for word in crystal_name_words):
                    return 0.0  # Strong contradiction
        
        # Check for connections (positive signal)
        connection_score = 0.0
        if cluster_connects and crystal.name:
            crystal_name_words = set(crystal.name.lower().split())
            for connect_concept in cluster_connects:
                if any(word in connect_concept.lower() for word in crystal_name_words):
                    connection_score += 0.3
        
        # Check for reinforcements (positive signal)
        reinforcement_score = 0.0
        if cluster_reinforces and crystal.name:
            crystal_name_words = set(crystal.name.lower().split())
            for reinforce_concept in cluster_reinforces:
                if any(word in reinforce_concept.lower() for word in crystal_name_words):
                    reinforcement_score += 0.4
        
        return min(1.0, connection_score + reinforcement_score)
    
    def _calculate_temporal_alignment(self, cluster_shards: List[CrystalShard], crystal: Crystal) -> float:
        """Calculate temporal alignment using recency and temporal context."""
        if not cluster_shards:
            return 0.0
        
        # Check recency alignment
        recent_shards = 0
        for shard in cluster_shards:
            if shard.recency_weight == "recent":
                recent_shards += 1
        
        recency_ratio = recent_shards / len(cluster_shards)
        
        # Check temporal context alignment
        temporal_alignment = 0.0
        if crystal.time_span_days and crystal.time_span_days > 0:
            # If crystal has been observed for a while, recent shards are good
            if recency_ratio > 0.5:
                temporal_alignment = 0.8
            elif recency_ratio > 0.2:
                temporal_alignment = 0.5
            else:
                temporal_alignment = 0.2
        else:
            # New crystal, any temporal context is fine
            temporal_alignment = 0.6
        
        return temporal_alignment
    
    def _calculate_evidence_alignment(self, cluster_shards: List[CrystalShard], crystal: Crystal) -> float:
        """Calculate evidence alignment using observation_count and time_span."""
        if not cluster_shards:
            return 0.0
        
        cluster_size = len(cluster_shards)
        
        # Check if cluster size aligns with crystal's observation patterns
        if crystal.observation_count and crystal.observation_count > 0:
            # Crystal has been observed multiple times
            if cluster_size >= 3:  # Good cluster size for established crystal
                return 0.8
            elif cluster_size >= 2:
                return 0.6
            else:
                return 0.3
        else:
            # New crystal, any cluster size is acceptable
            return 0.7


# Global instance
attachment_detector = CrystalAttachmentDetector()
