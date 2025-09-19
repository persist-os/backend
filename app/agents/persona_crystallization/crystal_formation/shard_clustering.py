from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.cluster import HDBSCAN, KMeans
from sklearn.decomposition import PCA
import pandas as pd
from collections import defaultdict
import numpy as np
from .shard_collector import extract_shard_features, pre_filter_shards_for_clustering
from .shard_embedding import semantic_split_cluster, refine_cluster_with_constraints

def cluster_shards_with_ml(shards):
    # Step 1: Extract features
    features_list = [extract_shard_features(s) for s in shards]
    df = pd.DataFrame(features_list)
    
    # Step 2: Encode categorical variables
    categorical_cols = ['dimension', 'confidence_level', 'emotional_weight', 
                       'linguistic_intensity', 'temporal_context']
    encoder = OneHotEncoder(sparse=False)
    categorical_encoded = encoder.fit_transform(df[categorical_cols])
    
    # Step 3: Scale numerical features
    numerical_cols = ['recency_days', 'text_length', 'connects_to_count', 'contradicts_count']
    scaler = StandardScaler()
    numerical_scaled = scaler.fit_transform(df[numerical_cols])
    
    # Step 4: Combine all features
    boolean_cols = ['has_quote', 'has_situation_context', 'is_recent', 
                   'is_high_confidence', 'is_strong_emotion']
    boolean_features = df[boolean_cols].values
    
    all_features = np.hstack([categorical_encoded, numerical_scaled, boolean_features])
    
    # Step 5: Reduce dimensions if needed (optional)
    if all_features.shape[1] > 20:
        pca = PCA(n_components=15)
        all_features = pca.fit_transform(all_features)
    
    # Step 6: Cluster
    clusterer = HDBSCAN(min_cluster_size=3, min_samples=2)
    cluster_labels = clusterer.fit_predict(all_features)
    
    # Step 7: Group shards by cluster
    clusters = defaultdict(list)
    for shard, label in zip(shards, cluster_labels):
        if label != -1:  # Ignore noise
            clusters[f"ml_cluster_{label}"].append(shard)
    
    return clusters

def should_embed_cluster(shards):
    # Only embed clusters that look promising
    if len(shards) < 3:
        return False
    
    # Must have decent confidence distribution
    high_conf_ratio = len([s for s in shards if s.confidence_level in ['medium', 'high']]) / len(shards)
    if high_conf_ratio < 0.5:
        return False
    
    # Must span some time or have emotional weight
    has_time_span = len(set(s.createdAt for s in shards if s.createdAt)) > 1
    has_strong_emotions = any(s.emotional_weight == 'strong' for s in shards)
    
    return has_time_span or has_strong_emotions

def extract_relationship_constraints(shards):
    """
    Extract must-link and cannot-link constraints from shard relationships.
    
    This uses the reinforces/contradicts relationships to create clustering constraints.
    
    Args:
        shards: List of shards to analyze
        
    Returns:
        Tuple of (must_link_pairs, cannot_link_pairs)
    """
    must_link_pairs = []
    cannot_link_pairs = []
    
    # Create shard_id -> shard mapping for quick lookup
    shard_map = {shard.id if hasattr(shard, 'id') else str(hash(shard.exact_quote or str(shard))): shard for shard in shards}
    shard_ids = list(shard_map.keys())
    
    for shard in shards:
        current_id = shard.id if hasattr(shard, 'id') else str(hash(shard.exact_quote or str(shard)))
        
        # Must-link constraints from reinforces relationships
        if hasattr(shard, 'reinforces') and shard.reinforces:
            for reinforced_id in shard.reinforces:
                if reinforced_id in shard_map:
                    must_link_pairs.append((current_id, reinforced_id))
        
        # Cannot-link constraints from contradicts relationships  
        if hasattr(shard, 'contradicts') and shard.contradicts:
            for contradicted_id in shard.contradicts:
                if contradicted_id in shard_map:
                    cannot_link_pairs.append((current_id, contradicted_id))
    
    return must_link_pairs, cannot_link_pairs

def apply_constraint_refinement(ml_clusters, shards):
    """
    Refine ML clusters using explicit relationship constraints.
    
    Args:
        ml_clusters: Dictionary of initial ML clusters
        shards: All shards being clustered
        
    Returns:
        Refined clusters that respect must-link and cannot-link constraints
    """
    must_link_pairs, cannot_link_pairs = extract_relationship_constraints(shards)
    
    if not must_link_pairs and not cannot_link_pairs:
        # No constraints to apply
        return ml_clusters
    
    # Create shard -> cluster mapping
    shard_to_cluster = {}
    for cluster_name, cluster_shards in ml_clusters.items():
        for shard in cluster_shards:
            shard_id = shard.id if hasattr(shard, 'id') else str(hash(shard.exact_quote or str(shard)))
            shard_to_cluster[shard_id] = cluster_name
    
    # Apply must-link constraints (merge clusters if needed)
    cluster_merges = {}  # cluster_a -> cluster_b (merge a into b)
    
    for shard_id1, shard_id2 in must_link_pairs:
        if shard_id1 in shard_to_cluster and shard_id2 in shard_to_cluster:
            cluster1 = shard_to_cluster[shard_id1]
            cluster2 = shard_to_cluster[shard_id2]
            
            if cluster1 != cluster2:
                # Mark for merging
                cluster_merges[cluster1] = cluster2
                
                # Update all shards in cluster1 to point to cluster2
                for shard_id, cluster in shard_to_cluster.items():
                    if cluster == cluster1:
                        shard_to_cluster[shard_id] = cluster2
    
    # Apply cannot-link constraints (split if needed)
    for shard_id1, shard_id2 in cannot_link_pairs:
        if shard_id1 in shard_to_cluster and shard_id2 in shard_to_cluster:
            cluster1 = shard_to_cluster[shard_id1]
            cluster2 = shard_to_cluster[shard_id2]
            
            if cluster1 == cluster2:
                # Need to split - move shard2 to a new cluster
                new_cluster_name = f"{cluster1}_split_{len(cluster_merges)}"
                shard_to_cluster[shard_id2] = new_cluster_name
    
    # Rebuild clusters based on refined assignments
    refined_clusters = defaultdict(list)
    shard_map = {shard.id if hasattr(shard, 'id') else str(hash(shard.exact_quote or str(shard))): shard for shard in shards}
    
    for shard_id, cluster_name in shard_to_cluster.items():
        if shard_id in shard_map:
            refined_clusters[cluster_name].append(shard_map[shard_id])
    
    return dict(refined_clusters)

async def hybrid_clustering_pipeline(shards):
    """
    Sophisticated multi-stage clustering pipeline that combines ML features, 
    relationship constraints, and semantic embeddings.
    
    Args:
        shards: List of shards to cluster
        
    Returns:
        Dict of final clusters: {"cluster_name": [shard1, shard2, ...]}
    """
    # Step 1: ML clustering on structured features (fast, no API calls)
    ml_clusters = cluster_shards_with_ml(shards)
    
    # Step 2: Apply constraint refinement using reinforces/contradicts relationships
    constrained_clusters = apply_constraint_refinement(ml_clusters, shards)
    
    # Step 3: Filter clusters worth embedding (quality gate)
    worthy_clusters = {k: v for k, v in constrained_clusters.items() if should_embed_cluster(v)}
    
    # Step 4: Semantic refinement with embeddings (expensive step)
    final_clusters = {}
    for cluster_name, cluster_shards in worthy_clusters.items():
        if len(cluster_shards) > 6:  # Large clusters get semantic splitting
            semantic_subclusters = await semantic_split_cluster(cluster_shards)
            final_clusters.update(semantic_subclusters)
        else:
            final_clusters[cluster_name] = cluster_shards
    
    # Step 5: Final validation - remove tiny clusters
    validated_clusters = {k: v for k, v in final_clusters.items() if len(v) >= 2}
    
    return validated_clusters


# Integration point for the existing crystal formation pipeline
async def cluster_shards_for_crystal_formation(user_shards):
    """
    Main entry point for shard clustering in the crystal formation process.
    
    This function takes all user shards and returns cohesive clusters that are 
    ready for crystal formation.
    
    Args:
        user_shards: List of CrystalShard objects for a user
        
    Returns:
        Dict of shard clusters ready for crystal formation
    """
    if not user_shards:
        return {}
    
    # Step 1: Pre-filter for quality and grouping
    filtered_groups = pre_filter_shards_for_clustering(user_shards)
    
    all_clusters = {}
    
    # Step 2: Process each dimension group through the full pipeline
    for dimension, dimension_shards in filtered_groups.items():
        if len(dimension_shards) >= 3:  # Minimum for meaningful clustering
            dimension_clusters = await hybrid_clustering_pipeline(dimension_shards)
            
            # Prefix cluster names with dimension for uniqueness
            for cluster_name, cluster_shards in dimension_clusters.items():
                unique_name = f"{dimension}_{cluster_name}"
                all_clusters[unique_name] = cluster_shards
    
    return all_clusters