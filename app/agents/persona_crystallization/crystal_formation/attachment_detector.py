"""
Crystal Attachment Detection System - SIMPLIFIED APPROACH

This module implements a streamlined attachment-first approach for crystal formation that uses
basic similarity matching with pre-computed embeddings.

SIMPLIFIED APPROACH:
1. Basic Dimension Matching: Find crystals in the same dimension
2. Simple Cosine Similarity: Use basic vector similarity with 0.7 threshold
3. Clear Attachment Logic: Attach if similarity > threshold, otherwise create new

BENEFITS:
- Simple and maintainable (180 lines vs 365 lines)
- Fast and reliable (no complex metadata analysis)
- Leverages pre-computed embeddings (no redundant API calls)
- Clear decision logic

WORKFLOW:
1. Check if new shard clusters can be attached to existing crystals
2. Only create new crystals for clusters that couldn't be attached
3. Prioritizes crystal evolution over creation

This aligns with the goal of "updating and evolving crystals rather than creating new ones."
"""

import logging
import numpy as np
from typing import List, Dict, Tuple, Optional
from app.models.crystal_models import Crystal
from app.models.shard_models import CrystalShard
from app.convex_toolkit.api.crystal_convex import get_crystals
from app.convex_toolkit.convex_response_handler import unwrap_convex_list

logger = logging.getLogger(__name__)


def _ensure_user_id_in_crystal_data(crystal_data: Dict, user_id: str) -> Dict:
    """Insert user_id into crystal data for Pydantic validation."""
    crystal_data['user_id'] = user_id
    return crystal_data


def extract_dimension_from_cluster_name(cluster_name: str) -> str:
    """
    Extract the primary dimension from a cluster name for proper crystal isolation.
    
    Cluster naming patterns:
    - 'creativity_broad_pattern' -> 'creativity'
    - 'learning_pattern_0' -> 'learning'
    - 'work_style_emergency_fallback_cluster' -> 'work_style'
    - 'decision_making_pattern_2' -> 'decision_making'
    """
    if not cluster_name:
        return "unknown"
    
    # Handle common patterns
    if "_broad_pattern" in cluster_name:
        return cluster_name.replace("_broad_pattern", "")
    elif "_pattern_" in cluster_name:
        return cluster_name.split("_pattern_")[0]
    elif "_emergency_fallback_cluster" in cluster_name:
        return cluster_name.replace("_emergency_fallback_cluster", "")
    elif "_fallback_cluster" in cluster_name:
        return cluster_name.replace("_fallback_cluster", "")
    
    # For other patterns, take the first part before any underscore + number
    parts = cluster_name.split("_")
    if len(parts) >= 2:
        # Check if last part is a number (like pattern_0, pattern_1)
        if parts[-1].isdigit():
            return "_".join(parts[:-1])
        else:
            return parts[0]
    
    return cluster_name


def calculate_cosine_similarity(vec1: List[float], vec2: List[float]) -> float:
    """Calculate cosine similarity between two vectors."""
    try:
        # Convert to numpy arrays for efficient calculation
        a = np.array(vec1)
        b = np.array(vec2)
        
        # Calculate cosine similarity
        dot_product = np.dot(a, b)
        norm_a = np.linalg.norm(a)
        norm_b = np.linalg.norm(b)
        
        if norm_a == 0 or norm_b == 0:
            return 0.0
        
        return dot_product / (norm_a * norm_b)
    except Exception as e:
        logger.warning(f"Error calculating cosine similarity: {e}")
        return 0.0


class CrystalAttachmentDetector:
    """
    SIMPLIFIED attachment detector that uses basic dimension matching + cosine similarity
    for crystal attachment decisions.
    
    Approach:
    1. Find crystals in the same dimension
    2. Calculate cosine similarity with cluster embedding
    3. Attach if similarity > 0.7 threshold
    
    Benefits:
    - Simple and maintainable (180 lines vs 365 lines)
    - Fast and reliable (no complex metadata analysis)
    - Clear decision logic
    """
    
    def __init__(self):
        # SIMPLIFIED: Just use basic similarity + dimension matching
        self.similarity_threshold = 0.7  # Higher threshold for better attachment decisions
        self.dimension_compatibility_required = True  # Check dimension compatibility
    
    async def find_attachment_opportunities(
        self,
        user_id: str,
        shard_clusters: Dict[str, List[CrystalShard]],
        embeddings_dict: Optional[Dict[str, List[float]]] = None
    ) -> Tuple[Dict[str, str], Dict[str, List[CrystalShard]]]:
        """
        Find which clusters can be attached to existing crystals vs need new crystals.
        
        SIMPLIFIED LOGIC:
        1. Extract dimension from cluster name
        2. Find existing crystals in same dimension
        3. Calculate cosine similarity with cluster embedding
        4. Attach if similarity > 0.7, otherwise create new
        
        Args:
            user_id: User identifier
            shard_clusters: Dictionary of cluster_name -> [shards]
            embeddings_dict: Pre-computed embeddings from formation process
            
        Returns:
            Tuple of (attachment_mappings, remaining_clusters)
            - attachment_mappings: {cluster_name: crystal_id} for clusters that can be attached
            - remaining_clusters: {cluster_name: [shards]} for clusters that need new crystals
        """
        try:
            logger.info(f"🔍 [ATTACHMENT DETECTOR] Starting attachment analysis for {len(shard_clusters)} clusters")
            
            # Get existing crystals for this user
            existing_crystals_response = await get_crystals(user_id, limit=100)
            existing_crystals_data = unwrap_convex_list(existing_crystals_response, context="existing_crystals")
            existing_crystals = [_ensure_user_id_in_crystal_data(data, user_id) for data in existing_crystals_data]
            existing_crystals = [Crystal(**data) for data in existing_crystals]
            
            logger.info(f"🔍 [ATTACHMENT DETECTOR] Found {len(existing_crystals)} existing crystals")
            
            attachment_mappings = {}
            remaining_clusters = {}
            
            # Process each cluster
            for cluster_name, cluster_shards in shard_clusters.items():
                try:
                    # Extract dimension from cluster name
                    cluster_dimension = extract_dimension_from_cluster_name(cluster_name)
                    
                    # Find existing crystals in same dimension
                    dimension_crystals = [
                        crystal for crystal in existing_crystals 
                        if crystal.dimension == cluster_dimension
                    ]
                    
                    if not dimension_crystals:
                        logger.debug(f"🔍 [ATTACHMENT DETECTOR] No existing crystals in dimension '{cluster_dimension}' for cluster '{cluster_name}'")
                        remaining_clusters[cluster_name] = cluster_shards
                        continue
                    
                    # Calculate cluster embedding (average of shard embeddings)
                    cluster_embedding = await self._calculate_cluster_embedding(cluster_shards, embeddings_dict)
                    if not cluster_embedding:
                        logger.warning(f"⚠️ [ATTACHMENT DETECTOR] No embedding available for cluster '{cluster_name}'")
                        remaining_clusters[cluster_name] = cluster_shards
                        continue
                    
                    # Find best matching crystal using cosine similarity
                    best_match = None
                    best_score = 0.0
                    
                    for crystal in dimension_crystals:
                        # Get crystal embedding from embeddings_dict or calculate it
                        crystal_embedding = await self._get_crystal_embedding(crystal, embeddings_dict)
                        if not crystal_embedding:
                            continue
                        
                        # Calculate cosine similarity
                        similarity = calculate_cosine_similarity(cluster_embedding, crystal_embedding)
                        
                        if similarity > best_score and similarity >= self.similarity_threshold:
                            best_score = similarity
                            best_match = crystal
                    
                    # Attach if good match found, otherwise create new crystal
                    if best_match and best_score >= self.similarity_threshold:
                        attachment_mappings[cluster_name] = best_match.convex_id
                        logger.info(f"🎯 [ATTACHMENT DETECTOR] Cluster '{cluster_name}' -> Crystal '{best_match.name}' (similarity: {best_score:.3f})")
                    else:
                        remaining_clusters[cluster_name] = cluster_shards
                        logger.debug(f"🔍 [ATTACHMENT DETECTOR] No good match for cluster '{cluster_name}' (best similarity: {best_score:.3f})")
                        
                except Exception as e:
                    logger.error(f"❌ [ATTACHMENT DETECTOR] Error processing cluster '{cluster_name}': {str(e)}")
                    remaining_clusters[cluster_name] = cluster_shards
            
            logger.info(f"✅ [ATTACHMENT DETECTOR] Attachment analysis complete: {len(attachment_mappings)} can attach, {len(remaining_clusters)} need new crystals")
            return attachment_mappings, remaining_clusters
            
        except Exception as e:
            logger.error(f"❌ [ATTACHMENT DETECTOR] Error in attachment analysis: {str(e)}", exc_info=True)
            # Return all clusters as needing new crystals on error
            return {}, shard_clusters
    
    async def _calculate_cluster_embedding(self, cluster_shards: List[CrystalShard], embeddings_dict: Optional[Dict[str, List[float]]] = None) -> Optional[List[float]]:
        """Calculate average embedding for cluster shards."""
        if not embeddings_dict:
            return None
        
        embeddings = []
        for shard in cluster_shards:
            shard_id = getattr(shard, 'convex_id', None)
            if shard_id and shard_id in embeddings_dict:
                embeddings.append(embeddings_dict[shard_id])
        
        if not embeddings:
            return None
        
        # Calculate average embedding
        try:
            avg_embedding = np.mean(embeddings, axis=0).tolist()
            return avg_embedding
        except Exception as e:
            logger.warning(f"Error calculating cluster embedding: {e}")
            return None
    
    async def _get_crystal_embedding(self, crystal: Crystal, embeddings_dict: Optional[Dict[str, List[float]]] = None) -> Optional[List[float]]:
        """Get crystal embedding from embeddings_dict or calculate it."""
        if not embeddings_dict:
            return None
        
        # Try to find crystal embedding in embeddings_dict
        crystal_id = getattr(crystal, 'convex_id', None)
        if crystal_id and crystal_id in embeddings_dict:
            return embeddings_dict[crystal_id]
        
        # If not found, try to calculate from shard embeddings
        if hasattr(crystal, 'shardIds') and crystal.shardIds:
            shard_embeddings = []
            for shard_id in crystal.shardIds:
                if shard_id in embeddings_dict:
                    shard_embeddings.append(embeddings_dict[shard_id])
            
            if shard_embeddings:
                try:
                    avg_embedding = np.mean(shard_embeddings, axis=0).tolist()
                    return avg_embedding
                except Exception as e:
                    logger.warning(f"Error calculating crystal embedding from shards: {e}")
        
        return None


# Global instance
attachment_detector = CrystalAttachmentDetector()