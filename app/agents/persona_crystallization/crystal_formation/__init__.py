"""
Crystal Formation Module

This module provides sophisticated shard clustering and crystal formation capabilities.

Main entry points:
- complete_crystal_formation_pipeline: End-to-end crystal formation orchestrator
- form_crystals_from_clusters: LLM-powered crystal synthesis from clusters
- cluster_shards_for_crystal_formation: Multi-stage clustering pipeline
- hybrid_clustering_pipeline: Core clustering algorithm
"""

from .shard_clustering import (
    cluster_shards_for_crystal_formation,
    hybrid_clustering_pipeline,
    cluster_shards_with_ml,
    should_embed_cluster,
    extract_relationship_constraints,
    apply_constraint_refinement
)

from .shard_collector import (
    pre_filter_shards_for_clustering,
    extract_shard_features,
    days_since_created
)

from .shard_embedding import (
    semantic_split_cluster,
    refine_cluster_with_constraints,
    calculate_cluster_coherence
)

from .crystal_formation import (
    complete_crystal_formation_pipeline,
    prepare_cluster_for_llm,
    save_crystal_with_embedding,
    process_user_shards_to_crystals
)

from .crystal_processor import (
    form_crystals_from_clusters
)

from .eligibility import (
    check_formation_eligibility,
    EligibilityResponse
)

__all__ = [
    # Main orchestrators
    'complete_crystal_formation_pipeline',
    'form_crystals_from_clusters',
    'process_user_shards_to_crystals',
    
    # Clustering pipeline
    'cluster_shards_for_crystal_formation',
    'hybrid_clustering_pipeline',
    'cluster_shards_with_ml',
    'should_embed_cluster',
    'extract_relationship_constraints',
    'apply_constraint_refinement',
    
    # Shard processing
    'pre_filter_shards_for_clustering',
    'extract_shard_features',
    'days_since_created',
    
    # Semantic embedding
    'semantic_split_cluster',
    'refine_cluster_with_constraints',
    'calculate_cluster_coherence',
    
    # Crystal synthesis utilities
    'prepare_cluster_for_llm',
    'save_crystal_with_embedding',
    
    # Eligibility checking
    'check_formation_eligibility',
    'EligibilityResponse'
]
