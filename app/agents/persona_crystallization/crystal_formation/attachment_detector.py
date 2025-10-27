"""
Crystal Attachment Detection System - SIMPLIFIED EMBEDDING-BASED APPROACH

This module implements a streamlined attachment-first approach for crystal formation that uses
pre-computed embeddings for semantic similarity matching.

SIMPLIFIED APPROACH:
1. Vector Similarity Search: Find semantically similar crystals using content embeddings
2. Simple Dimension Check: Basic compatibility check using dimension field
3. Threshold-Based Decision: Attach if similarity > threshold

BENEFITS:
- Rich semantic understanding from embeddings (no complex metadata analysis needed)
- Fast and reliable (no complex scoring calculations)
- Leverages pre-computed embeddings (no redundant API calls)
- Simple and maintainable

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
    get_embeddings_by_content_ids,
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
    SIMPLIFIED attachment detector that uses embedding-based semantic similarity
    for crystal attachment decisions.
    
    Approach:
    1. Vector similarity search to find semantically similar crystals
    2. Simple dimension compatibility check
    3. Threshold-based attachment decision
    
    Benefits:
    - Fast and reliable (no complex metadata analysis)
    - Leverages pre-computed embeddings
    - Simple and maintainable
    """
    
    def __init__(self):
        # SIMPLIFIED: Just use embedding similarity + basic dimension check
        self.similarity_threshold = 0.4  # Minimum vector similarity for attachment
        self.dimension_compatibility_required = True  # Check dimension compatibility
    
    async def find_attachment_opportunities(
        self,
        user_id: str,
        shard_clusters: Dict[str, List[CrystalShard]],
        embeddings_dict: Optional[Dict[str, List[float]]] = None
    ) -> Tuple[Dict[str, str], Dict[str, List[CrystalShard]]]:
        """
        Find which clusters can be attached to existing crystals vs need new crystals.
        
        Args:
            user_id: User identifier
            shard_clusters: Dictionary of cluster_name -> [shards]
            embeddings_dict: Pre-computed embeddings from formation process (reuse instead of fetching)
            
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
                    cluster_shards, existing_crystals, user_id, embeddings_dict
                )
                
                if best_match:
                    # Use convex_id (the actual database ID) instead of crystal_id (which defaults to empty string)
                    crystal_id = getattr(best_match, 'convex_id', None) or getattr(best_match, 'crystal_id', None)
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
        existing_crystals: List[Crystal],
        user_id: str,
        embeddings_dict: Optional[Dict[str, List[float]]] = None
    ) -> Optional[Crystal]:
        """
        SIMPLIFIED: Find the best existing crystal match using embedding similarity + dimension check.
        
        Args:
            cluster_shards: Shards in the cluster
            existing_crystals: Available existing crystals
            user_id: User identifier
            embeddings_dict: Pre-computed embeddings from formation process (reuse instead of fetching)
            
        Returns:
            Best matching crystal or None if no good match found
        """
        if not cluster_shards or not existing_crystals:
            return None
        
        try:
            # SIMPLIFIED: Just use embedding similarity + dimension check
            best_match = await self._find_best_match_by_embedding(
                cluster_shards, existing_crystals, user_id, embeddings_dict
            )
            return best_match
            
        except Exception as e:
            logger.warning(f"⚠️ [ATTACHMENT DETECTOR] Embedding matching failed: {str(e)}")
            return None
    
    async def _find_best_match_by_embedding(
        self, 
        cluster_shards: List[CrystalShard], 
        existing_crystals: List[Crystal],
        user_id: str,
        embeddings_dict: Optional[Dict[str, List[float]]] = None
    ) -> Optional[Crystal]:
        """
        SIMPLIFIED: Find best match using embedding similarity + basic dimension check.
        
        Args:
            cluster_shards: Shards in the cluster
            existing_crystals: Available existing crystals
            user_id: User identifier
            embeddings_dict: Pre-computed embeddings from formation process (reuse instead of fetching)
            
        Returns:
            Best matching crystal or None if no good match found
        """
        # Step 1: Find semantically similar crystals using PRE-COMPUTED embeddings
        similar_crystals = await self._find_similar_crystals_by_vector(
            cluster_shards, user_id, existing_crystals, embeddings_dict
        )
        
        if not similar_crystals:
            logger.info("🔍 [ATTACHMENT DETECTOR] No vector-similar crystals found")
            return None
        
        # Step 2: Check dimension compatibility and find best match
        best_match = None
        best_similarity = 0.0
        
        for crystal, similarity in similar_crystals:
            # SIMPLIFIED: Just check dimension compatibility (no complex metadata analysis)
            if self.dimension_compatibility_required:
                if not self._is_dimension_compatible(cluster_shards, crystal):
                    logger.debug(f"❌ [ATTACHMENT DETECTOR] Crystal {crystal.name} failed dimension check")
                    continue
            
            # Use highest similarity score
            if similarity > best_similarity and similarity >= self.similarity_threshold:
                best_similarity = similarity
                best_match = crystal
                logger.debug(f"✅ [ATTACHMENT DETECTOR] Crystal {crystal.name}: similarity={similarity:.2f}")
        
        if best_match:
            logger.info(f"🎯 [ATTACHMENT DETECTOR] Best embedding match: {best_match.name} (similarity: {best_similarity:.2f})")
        
        return best_match
    
# REMOVED: Complex metadata-only matching - no longer needed with embedding-based approach
    
    async def _find_similar_crystals_by_vector(
        self, 
        cluster_shards: List[CrystalShard],
        user_id: str,
        existing_crystals: List[Crystal],
        embeddings_dict: Optional[Dict[str, List[float]]] = None
    ) -> List[Tuple[Crystal, float]]:
        """Find crystals similar to cluster using PRE-COMPUTED embeddings."""
        try:
            # 1. Get shard IDs from cluster
            shard_ids = []
            for shard in cluster_shards:
                shard_id = shard.shard_id if hasattr(shard, 'shard_id') and shard.shard_id else None
                if not shard_id and hasattr(shard, 'convex_id'):
                    shard_id = getattr(shard, 'convex_id', None)
                if shard_id:
                    shard_ids.append(shard_id)
            
            if not shard_ids:
                logger.warning("⚠️ [ATTACHMENT DETECTOR] No valid shard IDs found in cluster")
                return []
            
            # 2. Use PRE-COMPUTED embeddings if available (from formation process)
            if embeddings_dict:
                logger.debug(f"🔍 [ATTACHMENT DETECTOR] Using pre-computed embeddings for {len(shard_ids)} shards")
                shard_embeddings = []
                for shard_id in shard_ids:
                    if shard_id in embeddings_dict:
                        shard_embeddings.append({
                            "contentId": shard_id,
                            "embedding": embeddings_dict[shard_id]
                        })
                
                if not shard_embeddings:
                    logger.warning("⚠️ [ATTACHMENT DETECTOR] No embeddings found in pre-computed dict")
                    return []
                
                logger.debug(f"✅ [ATTACHMENT DETECTOR] Using {len(shard_embeddings)} pre-computed embeddings")
            else:
                # Fallback: fetch embeddings if not provided
                logger.debug(f"🔍 [ATTACHMENT DETECTOR] Fetching embeddings for {len(shard_ids)} shards (fallback)")
                embeddings_response = await get_embeddings_by_content_ids(
                    user_id=user_id,
                    content_type="shard",
                    content_ids=shard_ids
                )
                
                if not embeddings_response.success or not embeddings_response.data:
                    logger.warning(f"⚠️ [ATTACHMENT DETECTOR] Failed to get shard embeddings: {embeddings_response.error}")
                    return []
                
                shard_embeddings = embeddings_response.data
                logger.debug(f"✅ [ATTACHMENT DETECTOR] Got {len(shard_embeddings)} shard embeddings")
            
            # 3. Search crystals using each shard embedding and find best matches
            similar_crystals = []
            crystal_map = {getattr(crystal, 'convex_id', None) or getattr(crystal, 'crystal_id', None): crystal for crystal in existing_crystals}
            
            for embedding_data in shard_embeddings:
                shard_id = embedding_data.get("contentId")
                embedding = embedding_data.get("embedding")
                
                if not embedding:
                    continue
                
                # Search crystals using this shard's embedding
                search_response = await search_by_embedding(
                    user_id=user_id,
                    embedding=embedding,
                    content_types=["crystal"],
                    limit=len(existing_crystals),
                    threshold=self.similarity_threshold
                )
                
                if not search_response.success or not search_response.data:
                    continue
                
                # Add results to similar crystals
                for result in search_response.data:
                    crystal_id = result.get("contentId")
                    similarity_score = result.get("score", 0.0)
                    
                    if crystal_id in crystal_map and similarity_score >= self.similarity_threshold:
                        similar_crystals.append((crystal_map[crystal_id], similarity_score))
            
            # Remove duplicates and keep highest score for each crystal
            crystal_scores = {}
            for crystal, score in similar_crystals:
                crystal_id = getattr(crystal, 'convex_id', None) or getattr(crystal, 'crystal_id', None)
                if crystal_id not in crystal_scores or score > crystal_scores[crystal_id][1]:
                    crystal_scores[crystal_id] = (crystal, score)
            
            # Convert back to list and sort by similarity score (highest first)
            similar_crystals = list(crystal_scores.values())
            similar_crystals.sort(key=lambda x: x[1], reverse=True)
            
            logger.debug(f"🔍 [ATTACHMENT DETECTOR] Found {len(similar_crystals)} vector-similar crystals")
            return similar_crystals
            
        except Exception as e:
            logger.error(f"❌ [ATTACHMENT DETECTOR] Error in vector similarity search: {str(e)}", exc_info=True)
            return []
    
# REMOVED: Complex metadata validation scoring - no longer needed with embedding-based approach
    
    def _is_dimension_compatible(self, cluster_shards: List[CrystalShard], crystal: Crystal) -> bool:
        """
        SIMPLIFIED: Check if cluster dimension is compatible with crystal.
        
        Args:
            cluster_shards: Shards in the cluster
            crystal: Crystal to check compatibility with
            
        Returns:
            True if dimensions are compatible, False otherwise
        """
        if not cluster_shards or not crystal.dimension:
            return True  # No dimension data = compatible
        
        # Get cluster's primary dimension (most common dimension in cluster)
        dimension_counts = {}
        for shard in cluster_shards:
            if shard.dimension:
                dimension_counts[shard.dimension] = dimension_counts.get(shard.dimension, 0) + 1
        
        if not dimension_counts:
            return True  # No dimension data = compatible
        
        cluster_primary_dimension = max(dimension_counts, key=dimension_counts.get)
        
        # SIMPLIFIED: Just check if dimensions match (no complex secondary dimension logic)
        return cluster_primary_dimension == crystal.dimension


# Global instance
attachment_detector = CrystalAttachmentDetector()
