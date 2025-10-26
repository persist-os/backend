"""
Crystal Formation Module

This module provides sophisticated shard clustering and crystal formation capabilities.

Main entry points:
- complete_crystal_formation_pipeline: End-to-end crystal formation orchestrator
- form_crystals_from_clusters: LLM-powered crystal synthesis from clusters
- cluster_shards_for_crystal_formation: Multi-stage clustering pipeline
- check_formation_eligibility: Eligibility checking for crystal formation

Available functions:
- Clustering: cluster_shards_for_crystal_formation
- Embedding: semantic_split_cluster, refine_cluster_with_constraints, calculate_cluster_coherence
- Crystal processing: prepare_cluster_for_llm, save_crystal_with_embedding
- Eligibility: check_formation_eligibility, EligibilityResponse
"""

from .shard_clustering import (
    cluster_shards_for_crystal_formation
)

from .shard_embedding import (
    semantic_split_cluster,
    refine_cluster_with_constraints,
    calculate_cluster_coherence
)

from .crystal_formation import (
    complete_crystal_formation_pipeline,
    prepare_cluster_for_llm,
    process_user_shards_to_crystals
)

from .crystal_processor import (
    form_crystals_from_clusters,
    save_crystal_with_embedding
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
