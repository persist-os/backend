from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.cluster import HDBSCAN, KMeans
from sklearn.decomposition import PCA
import pandas as pd
from collections import defaultdict
import numpy as np
import logging
import time
from .shard_embedding import semantic_split_cluster, refine_cluster_with_constraints

logger = logging.getLogger(__name__)

# Integration point for crystal formation pipeline
async def cluster_shards_for_crystal_formation(user_shards, user_id: str):
    """
    Main entry point for shard clustering in the crystal formation process.
    
    This function takes all user shards and returns cohesive clusters that are 
    ready for crystal formation.
    
    Args:
        user_shards: List of CrystalShard objects for a user
        user_id: User identifier for embedding generation
        
    Returns:
        Dict of shard clusters ready for crystal formation
    """
    logger.info(f"🧩 [SHARD CLUSTERING] CLUSTERING START: Processing {len(user_shards)} shards for clustering")
    
    if not user_shards:
        logger.warning(f"🧩 [SHARD CLUSTERING] NO SHARDS: No shards provided for clustering")
        return {}
    
    clustering_start_time = time.time()
    
    # Log shard statistics
    dimension_counts = {}
    for shard in user_shards:
        dim = shard.dimension or "unknown"
        dimension_counts[dim] = dimension_counts.get(dim, 0) + 1
    
    # Step 1: Pre-filter for quality and grouping
    logger.info(f"🧩 [SHARD CLUSTERING] Step 1: Pre-filtering shards for quality and grouping")
    filter_start_time = time.time()
    
    filtered_groups = pre_filter_shards_for_clustering(user_shards)
    
    filter_duration = time.time() - filter_start_time
    logger.info(f"🧩 [SHARD CLUSTERING] Pre-filtering completed in {filter_duration:.2f}s")

    all_clusters = {}
    
    for i, (dimension, dimension_shards) in enumerate(filtered_groups.items(), 1):
        if len(dimension_shards) >= 5:  # Increased minimum for broader clusters
            pipeline_start_time = time.time()
            
            dimension_clusters = await hybrid_clustering_pipeline(dimension_shards, user_id)
            
            pipeline_duration = time.time() - pipeline_start_time
     
            # CRITICAL: Validate no shard appears in multiple clusters (deduplication)
            shard_to_cluster_map = {}
            duplicate_shard_count = 0
            
            for cluster_name, cluster_shards in dimension_clusters.items():
                for shard in cluster_shards:
                    shard_id = getattr(shard, 'convex_id', None) or getattr(shard, '_id', None) or id(shard)
                    
                    if shard_id in shard_to_cluster_map:
                        logger.warning(f"⚠️ [SHARD DEDUP] DUPLICATE SHARD DETECTED: Shard {shard_id} appears in both '{shard_to_cluster_map[shard_id]}' and '{cluster_name}'")
                        duplicate_shard_count += 1
                        # Remove from current cluster (keep in first cluster found)
                        cluster_shards.remove(shard)
                    else:
                        shard_to_cluster_map[shard_id] = cluster_name
            
            if duplicate_shard_count > 0:
                logger.warning(f"⚠️ [SHARD DEDUP] Removed {duplicate_shard_count} duplicate shard assignments within dimension '{dimension}'")
            
            # Prefix cluster names with dimension for uniqueness
            for cluster_name, cluster_shards in dimension_clusters.items():
                unique_name = f"{dimension}_{cluster_name}"
                all_clusters[unique_name] = cluster_shards
                logger.info(f"  • Cluster '{unique_name}': {len(cluster_shards)} shards")
        else:
            # For small groups, create one broad cluster per dimension
            cluster_name = f"{dimension}_broad_pattern"
            all_clusters[cluster_name] = dimension_shards
    
    # CRITICAL: Final cross-cluster validation to ensure NO shard appears in multiple clusters
    logger.info(f"🧩 [SHARD CLUSTERING] Step 3: Final cross-cluster shard deduplication")
    global_shard_map = {}
    global_duplicates = 0
    
    # ENHANCED: Check for clusters with identical shard sets (duplicate clusters)
    cluster_shard_sets = {}
    duplicate_cluster_count = 0
    
    for cluster_name, cluster_shards in list(all_clusters.items()):
        # Create a frozen set of shard IDs for comparison
        shard_ids = frozenset(getattr(s, 'convex_id', None) or getattr(s, '_id', None) or id(s) for s in cluster_shards)
        
        if shard_ids in cluster_shard_sets:
            existing_cluster = cluster_shard_sets[shard_ids]
            logger.error(f"🚨 [DUPLICATE CLUSTER] CRITICAL: Cluster '{cluster_name}' has IDENTICAL shards to '{existing_cluster}'!")
            logger.error(f"  • '{existing_cluster}': {len(all_clusters[existing_cluster])} shards")
            logger.error(f"  • '{cluster_name}': {len(cluster_shards)} shards")
            logger.error(f"  • Shared shard IDs: {list(shard_ids)[:5]}...")
            duplicate_cluster_count += 1
            # Remove the duplicate cluster
            del all_clusters[cluster_name]
        else:
            cluster_shard_sets[shard_ids] = cluster_name
    
    if duplicate_cluster_count > 0:
        logger.error(f"🚨 [DUPLICATE CLUSTER] Removed {duplicate_cluster_count} duplicate clusters!")
    
    # Original deduplication logic (individual shard level)
    for cluster_name, cluster_shards in all_clusters.items():
        shards_to_remove = []
        for shard in cluster_shards:
            shard_id = getattr(shard, 'convex_id', None) or getattr(shard, '_id', None) or id(shard)
            
            if shard_id in global_shard_map:
                logger.error(f"🚨 [GLOBAL DEDUP] CRITICAL: Shard {shard_id} appears in BOTH '{global_shard_map[shard_id]}' AND '{cluster_name}'")
                global_duplicates += 1
                shards_to_remove.append(shard)
            else:
                global_shard_map[shard_id] = cluster_name
        
        # Remove duplicates
        for shard in shards_to_remove:
            cluster_shards.remove(shard)
    
    if global_duplicates > 0:
        logger.error(f"🚨 [GLOBAL DEDUP] CRITICAL: Found and removed {global_duplicates} duplicate shard assignments across clusters!")
    else:
        logger.info(f"✅ [GLOBAL DEDUP] Validation passed: No duplicate shards across {len(all_clusters)} clusters")
    
    clustering_duration = time.time() - clustering_start_time
    logger.info(f"🧩 [SHARD CLUSTERING] CLUSTERING COMPLETE:")
    logger.info(f"  • Input shards: {len(user_shards)}")
    logger.info(f"  • Dimension groups: {len(filtered_groups)}")
    logger.info(f"  • Final clusters: {len(all_clusters)}")
    logger.info(f"  • Total clustering time: {clustering_duration:.2f}s")
    logger.info(f"  • Average time per dimension: {clustering_duration/max(1, len(filtered_groups)):.2f}s")
    
    return all_clusters

def cluster_shards_with_ml(shards):
    # Step 1: Extract features
    features_list = [extract_shard_features(s) for s in shards]
    df = pd.DataFrame(features_list)
    
    # Step 2: Encode categorical variables
    categorical_cols = ['dimension', 'confidence_level', 'emotional_weight', 
                       'linguistic_intensity', 'temporal_context']
    encoder = OneHotEncoder(sparse_output=False)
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
        # Ensure n_components doesn't exceed min(n_samples, n_features)
        max_components = min(all_features.shape[0], all_features.shape[1])
        n_components = min(15, max_components - 1)  # Leave room for at least 1 component
        if n_components > 0:
            pca = PCA(n_components=n_components)
            all_features = pca.fit_transform(all_features)
    
    # Step 6: Cluster with broader settings for fewer clusters
    clusterer = HDBSCAN(min_cluster_size=5, min_samples=3, cluster_selection_epsilon=0.2)
    cluster_labels = clusterer.fit_predict(all_features)
    
    # Step 7: Group shards by cluster
    clusters = defaultdict(list)
    noise_shards = []
    
    for shard, label in zip(shards, cluster_labels):
        if label != -1:
            clusters[f"ml_cluster_{label}"].append(shard)
        else:
            # Collect noise shards instead of dropping them
            noise_shards.append(shard)
    
    # If we have noise shards, add them to the largest cluster or create a separate cluster
    if noise_shards:
        if clusters:
            # Find the largest cluster and add noise shards to it
            largest_cluster_name = max(clusters.keys(), key=lambda k: len(clusters[k]))
            clusters[largest_cluster_name].extend(noise_shards)
            logger.info(f"Added {len(noise_shards)} noise shards to largest cluster '{largest_cluster_name}'")
        else:
            # If no clusters were created, create one with all noise shards
            # Use a more descriptive name that will be cleaned up later
            clusters["ml_cluster_uncategorized"] = noise_shards
            logger.info(f"Created uncategorized cluster with {len(noise_shards)} shards")
    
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
    has_time_span = len(set(s.created_at for s in shards if s.created_at)) > 1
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

async def hybrid_clustering_pipeline(shards, user_id: str = "unknown"):
    """
    Sophisticated multi-stage clustering pipeline that combines ML features, 
    relationship constraints, and semantic embeddings with robust fallback mechanisms.
    
    Fallback Chain (for each large cluster):
    1. Attempt semantic splitting via embeddings
    2. If semantic splitting fails -> keep original cluster intact  
    3. If semantic splitting loses shards -> keep original cluster intact
    4. Final fallback: emergency single cluster with all shards
    
    Logging Strategy:
    - INFO: Successful operations and fallback triggers
    - WARNING: Fallback activations and shard preservation issues
    - DEBUG: Detailed operation attempts
    - ERROR: Critical shard preservation failures
    
    Args:
        shards: List of shards to cluster
        
    Returns:
        Dict of final clusters: {"cluster_name": [shard1, shard2, ...]}
        All input shards are guaranteed to be preserved in output clusters.
    """
    logger.info(f"Starting hybrid clustering pipeline with {len(shards)} shards")
    
    # Step 1: ML clustering on structured features (fast, no API calls)
    try:
        ml_clusters = cluster_shards_with_ml(shards)
        logger.info(f"ML clustering completed: {len(ml_clusters)} clusters")
    except Exception as e:
        logger.error(f"ML clustering failed: {e}")
        # Ultimate fallback: single cluster with all shards
        return {"emergency_fallback_cluster": shards}
    
    # Step 2: Apply constraint refinement using reinforces/contradicts relationships
    try:
        constrained_clusters = apply_constraint_refinement(ml_clusters, shards)
        logger.info(f"Constraint refinement completed: {len(constrained_clusters)} clusters")
    except Exception as e:
        logger.warning(f"Constraint refinement failed, using ML clusters: {e}")
        constrained_clusters = ml_clusters
    
    # Step 3: Filter clusters worth embedding (quality gate) while preserving all shards
    worthy_clusters = {}
    unworthy_shards = []
    
    for cluster_name, cluster_shards in constrained_clusters.items():
        if should_embed_cluster(cluster_shards):
            worthy_clusters[cluster_name] = cluster_shards
        else:
            # Collect shards from clusters that don't pass quality gate
            unworthy_shards.extend(cluster_shards)
    
    logger.info(f"Quality gate: {len(worthy_clusters)} worthy, {len(unworthy_shards)} unworthy shards for embedding")
    
    # Step 4: Semantic refinement with embeddings (expensive step with fallback)
    final_clusters = {}
    semantic_failures = []
    
    for cluster_name, cluster_shards in worthy_clusters.items():
        # Always run semantic analysis on "noise" or "uncategorized" clusters regardless of size
        # Large clusters (>6) or poorly categorized clusters get semantic splitting
        should_run_semantic = len(cluster_shards) > 6 or any(term in cluster_name.lower() for term in ["noise", "uncategorized"])
        
        if should_run_semantic:
            try:
                logger.debug(f"Attempting semantic splitting for cluster {cluster_name} with {len(cluster_shards)} shards")
                semantic_subclusters = await semantic_split_cluster(cluster_shards, user_id)
                
                # Validate that semantic splitting preserved all shards
                input_count = len(cluster_shards)
                output_count = sum(len(subcluster) for subcluster in semantic_subclusters.values())
                
                if output_count == input_count:
                    # Rename clusters to remove confusing terminology
                    renamed_subclusters = {}
                    for subcluster_name, subcluster_shards in semantic_subclusters.items():
                        if any(term in cluster_name.lower() for term in ["noise", "uncategorized"]):
                            # Replace confusing terminology with more descriptive names
                            clean_name = subcluster_name.replace("semantic_cluster_", "pattern_")
                            renamed_subclusters[clean_name] = subcluster_shards
                        else:
                            renamed_subclusters[subcluster_name] = subcluster_shards
                    
                    final_clusters.update(renamed_subclusters)
                    logger.info(f"Semantic splitting successful for {cluster_name}: {len(renamed_subclusters)} subclusters")
                else:
                    logger.warning(f"Semantic splitting lost shards ({input_count} -> {output_count}), keeping original cluster")
                    # Rename confusing clusters even when keeping them intact
                    clean_cluster_name = cluster_name
                    for term, replacement in [("_noise", "_pattern"), ("_uncategorized", "_pattern")]:
                        clean_cluster_name = clean_cluster_name.replace(term, replacement)
                    final_clusters[clean_cluster_name] = cluster_shards
                    semantic_failures.append(cluster_name)
                    
            except Exception as e:
                logger.warning(f"Semantic splitting failed for cluster {cluster_name}: {e}")
                logger.info(f"Falling back to keeping original cluster {cluster_name} intact")
                # Rename confusing clusters even when falling back
                clean_cluster_name = cluster_name
                for term, replacement in [("_noise", "_pattern"), ("_uncategorized", "_pattern")]:
                    clean_cluster_name = clean_cluster_name.replace(term, replacement)
                final_clusters[clean_cluster_name] = cluster_shards
                semantic_failures.append(cluster_name)
        else:
            # Small clusters don't need semantic splitting, but rename if needed
            clean_cluster_name = cluster_name
            for term, replacement in [("_noise", "_pattern"), ("_uncategorized", "_pattern")]:
                clean_cluster_name = clean_cluster_name.replace(term, replacement)
            final_clusters[clean_cluster_name] = cluster_shards
    
    # Add unworthy shards to the largest cluster or create a fallback
    if unworthy_shards:
        if final_clusters:
            largest_cluster_name = max(final_clusters.keys(), key=lambda k: len(final_clusters[k]))
            final_clusters[largest_cluster_name].extend(unworthy_shards)
        else:
            # If no worthy clusters exist, create one with all unworthy shards
            final_clusters["quality_fallback_cluster"] = unworthy_shards
    
    # Step 5: Final validation - preserve all shards while removing tiny clusters
    validated_clusters = {}
    orphaned_shards = []
    
    for cluster_name, cluster_shards in final_clusters.items():
        if len(cluster_shards) >= 2:
            validated_clusters[cluster_name] = cluster_shards
        else:
            # Collect single shards instead of dropping them
            orphaned_shards.extend(cluster_shards)
    
    # Add orphaned shards to the largest cluster or create a fallback cluster
    if orphaned_shards:
        if validated_clusters:
            largest_cluster_name = max(validated_clusters.keys(), key=lambda k: len(validated_clusters[k]))
            validated_clusters[largest_cluster_name].extend(orphaned_shards)
        else:
            # If no valid clusters exist, create one with all orphaned shards
            validated_clusters["fallback_cluster"] = orphaned_shards
    
    # Final shard preservation check
    total_input_shards = len(shards)
    total_output_shards = sum(len(cluster) for cluster in validated_clusters.values())
    
    if total_input_shards != total_output_shards:
        logger.error(f"SHARD PRESERVATION FAILURE: {total_input_shards} input -> {total_output_shards} output")
        # Emergency fallback: return all shards in a single cluster
        return {"emergency_fallback_cluster": shards}
    
    logger.info(f"Pipeline completed successfully: {len(validated_clusters)} clusters, {len(semantic_failures)} semantic failures")
    return validated_clusters


# Utility function to pre-filter shards for clustering
def pre_filter_shards_for_clustering(shards):
    viable_clusters = []
    
    # Filter 1: Minimum quality threshold (relaxed for better clustering)
    high_quality_shards = [
        s for s in shards 
        if (s.confidence_level in ['low', 'medium', 'high'] or s.confidence_level is None)
        and (s.emotional_weight in ['neutral', 'mild', 'strong'] or s.emotional_weight is None)
        and (s.exact_quote or s.what_it_reveals)  # Must have some content
    ]
    
    # Filter 2: Group by dimension + connects_to tags
    dimension_groups = defaultdict(list)
    for shard in high_quality_shards:
        dimension_groups[shard.dimension].append(shard)
    
    # Filter 3: Only keep groups with 2+ shards (reduced for broader clustering)
    return {k: v for k, v in dimension_groups.items() if len(v) >= 2}

def extract_shard_features(shard):
    return {
        # Categorical features (one-hot encoded)
        'dimension': shard.dimension,  # values, creativity, relationships, etc.
        'confidence_level': shard.confidence_level,  # low, medium, high
        'emotional_weight': shard.emotional_weight,  # neutral, mild, strong
        'linguistic_intensity': shard.linguistic_intensity,  # weak, moderate, strong
        'temporal_context': shard.temporal_context,  # always, when creating, etc.
        
        # Numerical features
        'recency_days': days_since_created(shard),
        'text_length': len(shard.exact_quote or ''),
        'connects_to_count': len(shard.connects_to or []),
        'contradicts_count': len(shard.contradicts or []),
        
        # Boolean features
        'has_quote': bool(shard.exact_quote),
        'has_situation_context': bool(shard.situation_context),
        'is_recent': shard.recency_weight == 'recent',
        'is_high_confidence': shard.confidence_level == 'high',
        'is_strong_emotion': shard.emotional_weight == 'strong',
    }
    
def days_since_created(shard):
    # Handle different field name conventions
    created_at = getattr(shard, 'created_at', None) or getattr(shard, 'createdAt', None)
    if created_at is None:
        return 0
    
    # Handle both timestamp and datetime objects
    if isinstance(created_at, (int, float)):
        from datetime import datetime
        
        # Handle different timestamp formats (seconds vs milliseconds vs microseconds)
        # If timestamp is very large, it's likely in milliseconds or microseconds
        if created_at > 1e12:  # Microseconds (e.g., JavaScript Date.now() * 1000)
            created_dt = datetime.fromtimestamp(created_at / 1e6)
        elif created_at > 1e10:  # Milliseconds (e.g., JavaScript Date.now())
            created_dt = datetime.fromtimestamp(created_at / 1e3)
        else:  # Seconds (normal Unix timestamp)
            created_dt = datetime.fromtimestamp(created_at)
    else:
        created_dt = created_at
    
    return (datetime.now() - created_dt).days