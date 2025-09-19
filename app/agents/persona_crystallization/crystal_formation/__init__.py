"""
Crystal Formation Module

This module provides sophisticated shard clustering and crystal formation capabilities.

Main entry points:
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

__all__ = [
    'cluster_shards_for_crystal_formation',
    'hybrid_clustering_pipeline',
    'cluster_shards_with_ml',
    'should_embed_cluster',
    'extract_relationship_constraints',
    'apply_constraint_refinement',
    'pre_filter_shards_for_clustering',
    'extract_shard_features',
    'days_since_created',
    'semantic_split_cluster',
    'refine_cluster_with_constraints',
    'calculate_cluster_coherence'
]
