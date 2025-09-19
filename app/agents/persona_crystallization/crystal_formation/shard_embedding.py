"""
Semantic embedding-based clustering for shards.

This module handles the expensive embedding operations that come after traditional ML clustering.
Only use embeddings for clusters that pass the quality gate.
"""

import asyncio
from typing import List, Dict
from collections import defaultdict
import numpy as np
from sklearn.cluster import KMeans
from sklearn.metrics.pairwise import cosine_similarity
from app.convex_toolkit.api.vector_search_convex import generate_embedding

async def semantic_split_cluster(shards) -> Dict[str, List]:
    """
    Split a large cluster using semantic embeddings.
    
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
    
    # Step 1: Generate embeddings for each shard's content
    embeddings = []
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
    
    # Generate embeddings in parallel for efficiency
    embedding_tasks = [
        generate_embedding(content) 
        for content in embedding_content
    ]
    
    try:
        embedding_results = await asyncio.gather(*embedding_tasks)
        embeddings = [result for result in embedding_results if result is not None]
        
        if len(embeddings) != len(shards):
            # Some embeddings failed, fall back to single cluster
            return {"semantic_cluster_0": shards}
        
    except Exception as e:
        print(f"Embedding generation failed: {e}")
        return {"semantic_cluster_0": shards}
    
    # Step 2: Semantic clustering using embeddings
    return _cluster_by_embeddings(shards, embeddings)


def _cluster_by_embeddings(shards, embeddings) -> Dict[str, List]:
    """
    Cluster shards based on their embeddings using KMeans.
    
    Args:
        shards: List of shard objects
        embeddings: List of embedding vectors
        
    Returns:
        Dict of clusters
    """
    embeddings_array = np.array(embeddings)
    
    # Determine optimal number of clusters (2-4 for most cases)
    n_shards = len(shards)
    if n_shards <= 6:
        n_clusters = 2
    elif n_shards <= 12:
        n_clusters = 3
    else:
        n_clusters = 4
    
    # KMeans clustering
    try:
        kmeans = KMeans(n_clusters=n_clusters, random_state=42, n_init=10)
        cluster_labels = kmeans.fit_predict(embeddings_array)
        
        # Group shards by cluster
        clusters = defaultdict(list)
        for shard, label in zip(shards, cluster_labels):
            clusters[f"semantic_cluster_{label}"].append(shard)
        
        # Only return clusters with 2+ shards
        valid_clusters = {k: v for k, v in clusters.items() if len(v) >= 2}
        
        if not valid_clusters:
            # If all clusters are too small, return original as single cluster
            return {"semantic_cluster_0": shards}
        
        return valid_clusters
        
    except Exception as e:
        print(f"Semantic clustering failed: {e}")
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
        similarity_matrix = cosine_similarity(embeddings_array)
        
        # Calculate average pairwise similarity (excluding self-similarity)
        n = len(embeddings_array)
        total_similarity = 0
        count = 0
        
        for i in range(n):
            for j in range(i + 1, n):
                total_similarity += similarity_matrix[i, j]
                count += 1
        
        if count == 0:
            return 1.0
        
        average_similarity = total_similarity / count
        return max(0.0, min(1.0, average_similarity))  # Clamp to 0-1
        
    except Exception as e:
        print(f"Coherence calculation failed: {e}")
        return 0.0


async def refine_cluster_with_constraints(shards, must_link_pairs=None, cannot_link_pairs=None):
    """
    Refine semantic clustering using explicit relationship constraints.
    
    Args:
        shards: List of shards to cluster
        must_link_pairs: List of (shard_id1, shard_id2) that must be in same cluster
        cannot_link_pairs: List of (shard_id1, shard_id2) that cannot be in same cluster
        
    Returns:
        Dict of refined clusters
    """
    # This is where constrained clustering would go
    # For now, fall back to standard semantic clustering
    return await semantic_split_cluster(shards)
