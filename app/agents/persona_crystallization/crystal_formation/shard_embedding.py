"""
Semantic embedding-based clustering for shards.

This module handles the expensive embedding operations that come after traditional ML clustering.
Only use embeddings for clusters that pass the quality gate.
"""

import asyncio
import gc
from typing import List, Dict, Any
from collections import defaultdict
import numpy as np
from sklearn.cluster import KMeans
from sklearn.metrics.pairwise import cosine_similarity
from app.agents.shared_services.embedding_service import EmbeddingRequest, embedding_service
from .memory_manager import get_embedding_manager, get_resource_manager, setup_memory_callbacks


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
        print(f"SHARD PRESERVATION ERROR: Input={input_count}, Output={output_count}")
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
        print(f"MISSING SHARDS: {len(missing_ids)} shards lost")
        return False
    
    if extra_ids:
        print(f"EXTRA SHARDS: {len(extra_ids)} unexpected shards")
        return False
    
    return True


async def semantic_split_cluster(shards, user_id: str = "unknown") -> Dict[str, List]:
    """
    Split a large cluster using semantic embeddings with simplified approach and timeout protection.
    
    This is the expensive step that uses API calls, so we only do it for clusters 
    that passed the ML clustering quality gate.
    
    Args:
        shards: List of shards from a single ML cluster
        
    Returns:
        Dict of semantic subclusters: {"semantic_cluster_0": [shard1, shard2], ...}
    """
    if len(shards) <= 3:
        # Too small to split further
        return {"semantic_cluster_0": shards}
    
    # Step 1: Prepare content for embedding (simplified approach)
    embedding_content = []
    
    for shard in shards:
        # Combine the most meaningful content for embedding
        content_parts = []
        
        if shard.exact_quote:
            content_parts.append(f"Quote: {shard.exact_quote}")
        
        if shard.what_it_reveals:
            content_parts.append(f"Reveals: {shard.what_it_reveals}")
            
        if shard.situation_context:
            content_parts.append(f"Context: {shard.situation_context}")
        
        # Fall back to dimension if no content
        if not content_parts and shard.dimension:
            content_parts.append(f"Dimension: {shard.dimension}")
        
        content = " | ".join(content_parts) if content_parts else "Empty shard"
        embedding_content.append(content)
    
    # Step 2: Generate embeddings with timeout protection
    try:
        # Set a reasonable timeout for the entire embedding operation
        timeout_seconds = 45  # Reduced from default to prevent hanging
        
        async def generate_all_embeddings():
            embeddings = []
            for i, content in enumerate(embedding_content):
                try:
                    # Add a small delay between requests to avoid overwhelming the API
                    if i > 0:
                        await asyncio.sleep(0.1)
                    
                    # Generate embedding with required parameters using the new service
                    shard = shards[i] if i < len(shards) else None
                    content_id = getattr(shard, 'convex_id', None) or f"shard_{i}"
                    
                    # Create embedding request
                    request = EmbeddingRequest(
                        text=content,
                        content_id=content_id,
                        content_type="crystal",  # Use crystal type for shard content
                        user_id=user_id,
                        title=f"Shard {i}"
                    )
                    
                    embedding_result = await embedding_service.generate_embedding(request)
                    if embedding_result and embedding_result.success and embedding_result.embedding:
                        embeddings.append(embedding_result.embedding)
                    else:
                        error_msg = embedding_result.error if embedding_result else "No result returned"
                        print(f"Warning: Invalid embedding response for shard {i}: {error_msg}")
                        # Use a zero vector as fallback
                        embeddings.append([0.0] * 768)  # Google embedding dimension
                except Exception as e:
                    print(f"Warning: Embedding failed for shard {i}: {e}")
                    # Use a zero vector as fallback
                    embeddings.append([0.0] * 768)  # Google embedding dimension
            return embeddings
        
        # Apply timeout to the entire embedding generation process
        embeddings = await asyncio.wait_for(generate_all_embeddings(), timeout=timeout_seconds)
        
        # Clear embedding content after successful generation
        embedding_content.clear()
        
    except asyncio.TimeoutError:
        print(f"Embedding generation timed out after {timeout_seconds}s, falling back to single cluster")
        # Log the fallback for monitoring
        import logging
        logger = logging.getLogger(__name__)
        logger.warning(f"🔄 [SHARD EMBEDDING] Embedding timeout fallback: returning single cluster with {len(shards)} shards")
        return {"semantic_cluster_0": shards}
    except Exception as e:
        print(f"Embedding generation failed: {e}")
        # Log the fallback for monitoring
        import logging
        logger = logging.getLogger(__name__)
        logger.warning(f"🔄 [SHARD EMBEDDING] Embedding failure fallback: {str(e)} - returning single cluster with {len(shards)} shards")
        return {"semantic_cluster_0": shards}
    
    # Step 3: Semantic clustering using embeddings (simplified)
    try:
        result_clusters = _cluster_by_embeddings(shards, embeddings)
        
        # Clear embeddings after use
        embeddings.clear()
        
    except Exception as e:
        print(f"Clustering operation failed: {e}")
        # Log the fallback for monitoring
        import logging
        logger = logging.getLogger(__name__)
        logger.warning(f"🔄 [SHARD EMBEDDING] Clustering failure fallback: {str(e)} - returning single cluster with {len(shards)} shards")
        return {"semantic_cluster_0": shards}
    
    # Step 4: Validate shard preservation
    if not _validate_shard_preservation(shards, result_clusters):
        print("CRITICAL: Shard preservation failed, returning single cluster as fallback")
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
            print(f"WARNING: Shard preservation failed ({total_preserved}/{len(shards)}), falling back to single cluster")
            try:
                del valid_clusters
            except Exception:
                valid_clusters = None
            gc.collect()
            return {"semantic_cluster_0": shards}
        
        return valid_clusters
        
    except Exception as e:
        print(f"Semantic clustering failed: {e}")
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
        print(f"Coherence calculation failed: {e}")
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
        print(f"🚨 MEMORY LEAK DETECTED in {operation_id}: {memory_growth_mb:.1f}MB growth")
        
        # Get resource manager for cleanup
        resource_manager = get_resource_manager()
        summary = resource_manager.get_operation_summary()
        
        print(f"📊 Memory Summary: {summary['current_memory_mb']:.1f}MB current, "
              f"{summary['pressure_level']} pressure ({summary['system_memory_percent']:.1f}%)")
        
        # Force cleanup if memory growth is significant
        if memory_growth_mb > 100.0:
            print("🧹 Forcing comprehensive cleanup due to significant memory growth...")
            resource_manager.force_cleanup()
    
    def memory_pressure_callback(context: str, pressure_percent: float):
        """Handle memory pressure alerts."""
        if pressure_percent >= 90.0:
            print(f"🔴 CRITICAL MEMORY PRESSURE: {pressure_percent:.1f}% - {context}")
        elif pressure_percent >= 80.0:
            print(f"🟡 HIGH MEMORY PRESSURE: {pressure_percent:.1f}% - {context}")
        
        # Get operation summary
        resource_manager = get_resource_manager()
        summary = resource_manager.get_operation_summary()
        
        print(f"📊 Active operations: {summary['active_operations']}, "
              f"Memory growth: {summary['memory_growth_mb']:.1f}MB")
        
        # Suggest cleanup if pressure is critical
        if pressure_percent >= 90.0:
            print("💡 Consider calling force_cleanup() or reducing concurrent operations")
    
    # Setup callbacks based on preferences
    leak_cb = memory_leak_callback if enable_leak_alerts else None
    pressure_cb = memory_pressure_callback if enable_pressure_alerts else None
    
    setup_memory_callbacks(leak_callback=leak_cb, pressure_callback=pressure_cb)
    
    print("✅ Memory management setup complete for embedding operations")
    
    # Print initial memory state
    resource_manager = get_resource_manager()
    summary = resource_manager.get_operation_summary()
    print(f"📊 Initial state: {summary['current_memory_mb']:.1f}MB, "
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
