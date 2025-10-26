"""
Semantic embedding-based clustering for shards.

This module uses pre-computed embeddings from the content_embeddings table.
Embeddings are generated when shards are created and stored in the database.
"""

import asyncio
import gc
import logging
from typing import List, Dict, Any
from collections import defaultdict
import numpy as np
from sklearn.cluster import KMeans
from sklearn.metrics.pairwise import cosine_similarity
from app.agents.shared_services.embedding_service import EmbeddingRequest, embedding_service
from app.convex_toolkit.api.vector_search_convex import get_embeddings_by_content_ids
from .memory_manager import get_embedding_manager, get_resource_manager, setup_memory_callbacks

logger = logging.getLogger(__name__)


async def _fetch_embeddings_from_db(user_id: str, shard_ids: List[str]) -> Dict[str, List[float]]:
    """
    Fetch pre-computed embeddings from content_embeddings table.
    
    Args:
        user_id: User ID
        shard_ids: List of shard Convex IDs
        
    Returns:
        Dict mapping shard_id -> embedding vector
    """
    try:
        # DEBUG: Log the exact shard IDs being requested
        logger.info(f"[SHARD EMBEDDING] Requesting embeddings for {len(shard_ids)} shards")
        logger.info(f"[SHARD EMBEDDING] Shard IDs: {shard_ids[:5]}{'...' if len(shard_ids) > 5 else ''}")
        
        # Use updated vector_search_convex function
        response = await get_embeddings_by_content_ids(
            user_id=user_id,
            content_type="shard",
            content_ids=shard_ids
        )
        
        if not response.success:
            logger.warning(f"[SHARD EMBEDDING] Failed to fetch embeddings from DB: {response.error}")
            return {}
        
        # Build mapping of content_id -> embedding
        embeddings_map = {}
        data = response.data or []
        
        # DEBUG: Log what we actually got back
        logger.info(f"[SHARD EMBEDDING] Raw response data: {len(data)} items")
        if data:
            sample_item = data[0]
            logger.info(f"[SHARD EMBEDDING] Sample item keys: {list(sample_item.keys())}")
            logger.info(f"[SHARD EMBEDDING] Sample contentId: {sample_item.get('contentId')}")
            logger.info(f"[SHARD EMBEDDING] Sample contentType: {sample_item.get('contentType')}")
        
        for item in data:
            content_id = item.get("contentId")
            embedding = item.get("embedding")
            if content_id and embedding:
                embeddings_map[content_id] = embedding
        
        # DEBUG: Log the mapping results
        logger.info(f"[SHARD EMBEDDING] Built embeddings map with {len(embeddings_map)} entries")
        logger.info(f"[SHARD EMBEDDING] Map keys: {list(embeddings_map.keys())[:5]}{'...' if len(embeddings_map) > 5 else ''}")
        
        # DEBUG: Check for missing IDs
        missing_ids = set(shard_ids) - set(embeddings_map.keys())
        if missing_ids:
            logger.warning(f"[SHARD EMBEDDING] Missing embeddings for {len(missing_ids)} shards: {list(missing_ids)[:3]}{'...' if len(missing_ids) > 3 else ''}")
            
            # RACE CONDITION FIX: If we're missing many embeddings, wait and retry once
            # This handles the case where embeddings are still being generated
            if len(missing_ids) > len(shard_ids) * 0.5:  # If more than 50% are missing
                logger.info(f"[SHARD EMBEDDING] ⏳ High missing rate ({len(missing_ids)}/{len(shard_ids)}) - retrying after delay...")
                await asyncio.sleep(3.0)  # Wait 3 seconds for embeddings to be stored
                
                # Retry the fetch
                retry_response = await get_embeddings_by_content_ids(
                    user_id=user_id,
                    content_type="shard",
                    content_ids=shard_ids
                )
                
                if retry_response.success and retry_response.data:
                    # Rebuild the map with retry data
                    embeddings_map = {}
                    for item in retry_response.data:
                        content_id = item.get("contentId")
                        embedding = item.get("embedding")
                        if content_id and embedding:
                            embeddings_map[content_id] = embedding
                    
                    # Log retry results
                    retry_missing = set(shard_ids) - set(embeddings_map.keys())
                    logger.info(f"[SHARD EMBEDDING] Retry result: {len(embeddings_map)}/{len(shard_ids)} embeddings found")
                    if retry_missing:
                        logger.warning(f"[SHARD EMBEDDING] Still missing after retry: {len(retry_missing)} shards")
        
        logger.info(f"[SHARD EMBEDDING] Fetched {len(embeddings_map)}/{len(shard_ids)} embeddings from database")
        return embeddings_map
        
    except Exception as e:
        logger.error(f"[SHARD EMBEDDING] Error fetching embeddings: {str(e)}")
        return {}


def _validate_shard_preservation(input_shards, output_clusters) -> bool:
    """
    Validate that all input shards are preserved in output clusters.
    
    Args:
        input_shards: Original list of shards
        output_clusters: Dict of cluster_name -> shard_list
        
    Returns:
        True if all shards are preserved, False otherwise
    """
    input_count = len(input_shards)
    output_count = sum(len(cluster) for cluster in output_clusters.values())
    
    if input_count != output_count:
        logger.error(f"[SHARD EMBEDDING] Shard preservation error: Input={input_count}, Output={output_count}")
        return False
    
    # Create sets of shard IDs for comparison
    input_shard_ids = set()
    for shard in input_shards:
        # Use a consistent ID generation method
        shard_id = getattr(shard, 'id', None) or str(hash(f"{shard.exact_quote}_{shard.created_at}"))
        input_shard_ids.add(shard_id)
    
    output_shard_ids = set()
    for cluster_shards in output_clusters.values():
        for shard in cluster_shards:
            shard_id = getattr(shard, 'id', None) or str(hash(f"{shard.exact_quote}_{shard.created_at}"))
            output_shard_ids.add(shard_id)
    
    missing_ids = input_shard_ids - output_shard_ids
    extra_ids = output_shard_ids - input_shard_ids
    
    if missing_ids:
        logger.error(f"[SHARD EMBEDDING] Missing shards: {len(missing_ids)} shards lost")
        return False
    
    if extra_ids:
        logger.error(f"[SHARD EMBEDDING] Extra shards: {len(extra_ids)} unexpected shards")
        return False
    
    return True


async def semantic_split_cluster(shards, user_id: str = "unknown") -> Dict[str, List]:
    """
    Split a large cluster using semantic embeddings.
    
    ARCHITECTURE: Fetches pre-computed embeddings from content_embeddings table.
    Embeddings are generated when shards are created and stored in the database.
    Falls back to generation only if embeddings are missing.
    
    Args:
        shards: List of shards from a single ML cluster
        user_id: User identifier
        
    Returns:
        Dict of semantic subclusters: {"semantic_cluster_0": [shard1, shard2], ...}
    """
    if len(shards) <= 3:
        # Too small to split further
        return {"semantic_cluster_0": shards}
    
    # Step 1: Fetch pre-computed embeddings from content_embeddings table
    shard_ids = [getattr(s, 'convex_id', None) for s in shards]
    shard_ids = [sid for sid in shard_ids if sid]  # Filter out None values
    
    if len(shard_ids) != len(shards):
        logger.warning(f"[SHARD EMBEDDING] {len(shards) - len(shard_ids)} shards missing convex_id, cannot fetch embeddings")
    
    # Fetch embeddings from database
    embeddings_map = await _fetch_embeddings_from_db(user_id, shard_ids)
    
    # Build embeddings list matching shards order
    embeddings = []
    missing_count = 0
    
    for shard in shards:
        shard_id = getattr(shard, 'convex_id', None)
        
        if shard_id and shard_id in embeddings_map:
            # Use pre-computed embedding from database (FAST PATH)
            embeddings.append(embeddings_map[shard_id])
        else:
            # Missing embedding - generate as fallback
            missing_count += 1
            try:
                content_parts = []
                
                if shard.exact_quote:
                    content_parts.append(f"Quote: {shard.exact_quote}")
                
                if shard.what_it_reveals:
                    content_parts.append(f"Reveals: {shard.what_it_reveals}")
                    
                if shard.situation_context:
                    content_parts.append(f"Context: {shard.situation_context}")
                
                if not content_parts and shard.dimension:
                    content_parts.append(f"Dimension: {shard.dimension}")
                
                content = " | ".join(content_parts) if content_parts else "Empty shard"
                
                # Generate embedding as fallback
                content_id = shard_id or f"shard_temp_{len(embeddings)}"
                request = EmbeddingRequest(
                    text=content,
                    content_id=content_id,
                    content_type="shard",
                    user_id=user_id,
                    title=f"Shard {content_id}"
                )
                
                embedding_result = await embedding_service.generate_embedding(request)
                if embedding_result and embedding_result.success and embedding_result.embedding:
                    embeddings.append(embedding_result.embedding)
                else:
                    logger.warning(f"[SHARD EMBEDDING] Failed to generate fallback embedding, using zero vector")
                    embeddings.append([0.0] * 768)
                    
            except Exception as e:
                logger.warning(f"[SHARD EMBEDDING] Error generating fallback embedding: {str(e)}, using zero vector")
                embeddings.append([0.0] * 768)
    
    # Log performance metrics
    if missing_count == 0:
        logger.info(f"✅ [SHARD EMBEDDING] Using {len(embeddings)} pre-computed embeddings from database (0 API calls)")
    else:
        logger.warning(f"⚠️ [SHARD EMBEDDING] {missing_count}/{len(shards)} embeddings missing, generated as fallback")
    
    # Step 3: Semantic clustering using embeddings (simplified)
    try:
        result_clusters = _cluster_by_embeddings(shards, embeddings)
        
        # Clear embeddings after use
        embeddings.clear()
        
    except Exception as e:
        logger.error(f"[SHARD EMBEDDING] Clustering operation failed: {e}")
        # Log the fallback for monitoring
        logger.warning(f"[SHARD EMBEDDING] Clustering failure fallback: {str(e)} - returning single cluster with {len(shards)} shards")
        return {"semantic_cluster_0": shards}
    
    # Step 4: Validate shard preservation
    if not _validate_shard_preservation(shards, result_clusters):
        logger.error("[SHARD EMBEDDING] Critical: Shard preservation failed, returning single cluster as fallback")
        return {"semantic_cluster_0": shards}
    
    return result_clusters


def _cluster_by_embeddings(shards, embeddings) -> Dict[str, List]:
    """
    Cluster shards based on their embeddings using KMeans.
    
    Args:
        shards: List of shard objects
        embeddings: List of embedding vectors
        
    Returns:
        Dict of clusters
    """
    try:
        # Convert to numpy array for processing - avoid storing in long-lived variables
        embeddings_array = np.array(embeddings)
        # Drop Python list reference early to reduce peak memory
        try:
            del embeddings
        except Exception:
            embeddings = None
        
        # Determine optimal number of clusters (reduced for broader crystals)
        n_shards = len(shards)
        if n_shards <= 8:
            n_clusters = 1  # Single broad cluster for small groups
        elif n_shards <= 15:
            n_clusters = 2  # Max 2 clusters for medium groups
        else:
            n_clusters = 3  # Max 3 clusters for large groups
        
        # KMeans clustering - use context manager pattern for memory efficiency
        kmeans = KMeans(n_clusters=n_clusters, random_state=42, n_init=10)
        cluster_labels = kmeans.fit_predict(embeddings_array)
        
        # Clear the embeddings array immediately after use
        try:
            del embeddings_array
        except Exception:
            embeddings_array = None
        gc.collect()
        
        # Group shards by cluster
        clusters = defaultdict(list)
        for shard, label in zip(shards, cluster_labels):
            clusters[f"semantic_cluster_{label}"].append(shard)
        
        # Clear intermediate variables
        try:
            del cluster_labels
        except Exception:
            cluster_labels = None
        try:
            del kmeans
        except Exception:
            kmeans = None
        
        # CRITICAL FIX: Handle single-shard clusters to preserve all shards
        valid_clusters = {}
        orphaned_shards = []
        
        for cluster_name, cluster_shards in clusters.items():
            if len(cluster_shards) >= 2:
                valid_clusters[cluster_name] = cluster_shards
            else:
                # Collect single shards instead of dropping them
                orphaned_shards.extend(cluster_shards)
        
        # If we have orphaned shards, add them to the largest cluster
        if orphaned_shards:
            if valid_clusters:
                # Find the largest cluster and add orphaned shards to it
                largest_cluster_name = max(valid_clusters.keys(), key=lambda k: len(valid_clusters[k]))
                valid_clusters[largest_cluster_name].extend(orphaned_shards)
            else:
                # If no valid clusters exist, create one with all shards
                valid_clusters["semantic_cluster_0"] = shards
        
        # Clear intermediate structures
        try:
            del clusters
        except Exception:
            clusters = None
        try:
            del orphaned_shards
        except Exception:
            orphaned_shards = None
        gc.collect()
        
        # Final validation: ensure all shards are preserved
        total_preserved = sum(len(cluster) for cluster in valid_clusters.values())
        if total_preserved != len(shards):
            # Fallback: if shard count doesn't match, return all as single cluster
            logger.warning(f"[SHARD EMBEDDING] Shard preservation failed ({total_preserved}/{len(shards)}), falling back to single cluster")
            try:
                del valid_clusters
            except Exception:
                valid_clusters = None
            gc.collect()
            return {"semantic_cluster_0": shards}
        
        return valid_clusters
        
    except Exception as e:
        logger.error(f"[SHARD EMBEDDING] Semantic clustering failed: {e}")
        # Clean up any partial state on error
        try:
            del embeddings_array
        except Exception:
            embeddings_array = None
        try:
            del cluster_labels
        except Exception:
            cluster_labels = None
        try:
            del kmeans
        except Exception:
            kmeans = None
        try:
            del clusters
        except Exception:
            clusters = None
        try:
            del valid_clusters
        except Exception:
            valid_clusters = None
        try:
            del orphaned_shards
        except Exception:
            orphaned_shards = None
        gc.collect()
        return {"semantic_cluster_0": shards}


def calculate_cluster_coherence(shards, embeddings) -> float:
    """
    Calculate how semantically coherent a cluster is.
    
    Higher values indicate better semantic clustering.
    
    Args:
        shards: List of shards in the cluster
        embeddings: Corresponding embedding vectors
        
    Returns:
        Coherence score (0-1, higher is better)
    """
    if len(embeddings) < 2:
        return 1.0
    
    try:
        embeddings_array = np.array(embeddings)
        # Drop Python list reference early
        try:
            del embeddings
        except Exception:
            embeddings = None
        similarity_matrix = cosine_similarity(embeddings_array)
        
        # Clear embeddings array after use
        try:
            del embeddings_array
        except Exception:
            embeddings_array = None
        
        # Calculate average pairwise similarity (excluding self-similarity)
        n = similarity_matrix.shape[0]
        total_similarity = 0
        count = 0
        
        for i in range(n):
            for j in range(i + 1, n):
                total_similarity += similarity_matrix[i, j]
                count += 1
        
        # Clear similarity matrix after use
        try:
            del similarity_matrix
        except Exception:
            similarity_matrix = None
        gc.collect()
        
        if count == 0:
            return 1.0
        
        average_similarity = total_similarity / count
        return max(0.0, min(1.0, average_similarity))  # Clamp to 0-1
        
    except Exception as e:
        logger.error(f"[SHARD EMBEDDING] Coherence calculation failed: {e}")
        # Clean up on error
        try:
            del embeddings_array
        except Exception:
            embeddings_array = None
        try:
            del similarity_matrix
        except Exception:
            similarity_matrix = None
        gc.collect()
        return 0.0


async def refine_cluster_with_constraints(shards, user_id: str = "unknown", must_link_pairs=None, cannot_link_pairs=None):
    """
    Refine semantic clustering using explicit relationship constraints.
    
    Args:
        shards: List of shards to cluster
        user_id: User identifier for embeddings
        must_link_pairs: List of (shard_id1, shard_id2) that must be in same cluster
        cannot_link_pairs: List of (shard_id1, shard_id2) that cannot be in same cluster
        
    Returns:
        Dict of refined clusters
    """
    # This is where constrained clustering would go
    # For now, fall back to standard semantic clustering
    return await semantic_split_cluster(shards, user_id)


def setup_embedding_memory_management(enable_leak_alerts: bool = True, enable_pressure_alerts: bool = True):
    """
    Setup memory management for embedding operations with optional callbacks.
    
    Args:
        enable_leak_alerts: Whether to enable memory leak detection alerts
        enable_pressure_alerts: Whether to enable memory pressure alerts
    """
    def memory_leak_callback(operation_id: str, memory_growth_mb: float):
        """Handle memory leak alerts."""
        logger.warning(f"[SHARD EMBEDDING] Memory leak detected in {operation_id}: {memory_growth_mb:.1f}MB growth")
        
        # Get resource manager for cleanup
        resource_manager = get_resource_manager()
        summary = resource_manager.get_operation_summary()
        
        logger.info(f"[SHARD EMBEDDING] Memory summary: {summary['current_memory_mb']:.1f}MB current, "
                   f"{summary['pressure_level']} pressure ({summary['system_memory_percent']:.1f}%)")
        
        # Force cleanup if memory growth is significant
        if memory_growth_mb > 100.0:
            logger.info("[SHARD EMBEDDING] Forcing comprehensive cleanup due to significant memory growth")
            resource_manager.force_cleanup()
    
    def memory_pressure_callback(context: str, pressure_percent: float):
        """Handle memory pressure alerts."""
        if pressure_percent >= 90.0:
            logger.error(f"[SHARD EMBEDDING] Critical memory pressure: {pressure_percent:.1f}% - {context}")
        elif pressure_percent >= 80.0:
            logger.warning(f"[SHARD EMBEDDING] High memory pressure: {pressure_percent:.1f}% - {context}")
        
        # Get operation summary
        resource_manager = get_resource_manager()
        summary = resource_manager.get_operation_summary()
        
        logger.info(f"[SHARD EMBEDDING] Active operations: {summary['active_operations']}, "
                   f"Memory growth: {summary['memory_growth_mb']:.1f}MB")
        
        # Suggest cleanup if pressure is critical
        if pressure_percent >= 90.0:
            logger.info("[SHARD EMBEDDING] Consider calling force_cleanup() or reducing concurrent operations")
    
    # Setup callbacks based on preferences
    leak_cb = memory_leak_callback if enable_leak_alerts else None
    pressure_cb = memory_pressure_callback if enable_pressure_alerts else None
    
    setup_memory_callbacks(leak_callback=leak_cb, pressure_callback=pressure_cb)
    
    logger.info("[SHARD EMBEDDING] Memory management setup complete for embedding operations")
    
    # Log initial memory state
    resource_manager = get_resource_manager()
    summary = resource_manager.get_operation_summary()
    logger.info(f"[SHARD EMBEDDING] Initial state: {summary['current_memory_mb']:.1f}MB, "
               f"{summary['pressure_level']} pressure ({summary['system_memory_percent']:.1f}%)")


def get_memory_summary() -> Dict[str, Any]:
    """
    Get a summary of current memory usage and management state.
    
    Returns:
        Dictionary with memory statistics and operation status
    """
    resource_manager = get_resource_manager()
    return resource_manager.get_operation_summary()


def force_memory_cleanup():
    """
    Force comprehensive memory cleanup and garbage collection.
    
    Use this function when you detect memory issues or want to ensure
    clean state before intensive operations.
    """
    resource_manager = get_resource_manager()
    resource_manager.force_cleanup()
