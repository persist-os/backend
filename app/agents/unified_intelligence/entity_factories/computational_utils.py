"""
Computational utilities for entity factories.

Handles embeddings, vector space computation, and signature generation.
All computational post-processing that doesn't belong in LLM calls.
"""

import hashlib
import logging
import time
from typing import List, Dict, Any, Optional

import numpy as np

from app.agents.shared_services.embedding_service import embedding_service, EmbeddingRequest
from app.models.cognitive_field_models import FieldNode

logger = logging.getLogger(__name__)


async def generate_field_node_embeddings(
    field_nodes: List[Any],
    user_id: str,
    field_id: str
) -> List[FieldNode]:
    """
    Generate embeddings for field nodes and convert to FieldNode objects.
    
    Args:
        field_nodes: List of AI-generated field node data (with theme, description, etc.)
        user_id: User ID for embedding service
        field_id: Field ID for context
        
    Returns:
        List of FieldNode objects with embeddings
    """
    field_nodes_with_embeddings = []
    
    for idx, ai_node in enumerate(field_nodes):
        theme = getattr(ai_node, 'theme', 'unknown')
        description = getattr(ai_node, 'description', '')
        node_id = getattr(ai_node, 'node_id', f'node_{idx}')
        coherence = getattr(ai_node, 'coherence', 0.5)
        
        embedding_text = f"{theme}: {description}"
        embedding_result = await embedding_service.generate_embedding(
            EmbeddingRequest(
                text=embedding_text,
                content_type="cognitive_field_node",
                content_id=node_id,
                user_id=user_id
            )
        )
        
        embedding_vector = None
        if embedding_result and embedding_result.success:
            embedding_vector = embedding_result.embedding
        
        field_nodes_with_embeddings.append(FieldNode(
            node_id=node_id,
            coherence=coherence,
            entropy=0.5,
            temporal_drift=0.0,
            embedding_vector=embedding_vector,
            last_updated=time.time()
        ))
    
    logger.info(f"[COMPUTATIONAL_UTILS] Generated {len(field_nodes_with_embeddings)} field nodes with embeddings for field {field_id}")
    return field_nodes_with_embeddings


def compute_vector_space(field_nodes: List[FieldNode]) -> Dict[str, Any]:
    """
    Compute vector space from field node embeddings.
    
    Computes:
    - Mean vector (centroid of all embeddings)
    - Dimensionality
    - Variance (diagonal of covariance matrix)
    - Node count
    
    Args:
        field_nodes: List of FieldNode objects with embeddings
        
    Returns:
        Dictionary with vector space metadata
    """
    embeddings = [node.embedding_vector for node in field_nodes if node.embedding_vector]
    
    if not embeddings or len(embeddings) == 0:
        return {}
    
    try:
        embeddings_array = np.array(embeddings)
        vector_space = {
            "mean_vector": embeddings_array.mean(axis=0).tolist(),
            "dimensionality": len(embeddings[0]),
            "node_count": len(embeddings)
        }
        
        if len(embeddings) > 1:
            cov_matrix = np.cov(embeddings_array.T)
            vector_space["variance"] = np.diag(cov_matrix).tolist()
        
        logger.info(f"[COMPUTATIONAL_UTILS] Computed vector space: {vector_space['dimensionality']}D, {vector_space['node_count']} nodes")
        return vector_space
        
    except Exception as e:
        logger.warning(f"[COMPUTATIONAL_UTILS] Failed to compute vector space: {e}")
        return {}


def compute_update_signature(source_shard_ids: List[str], source_stardust_ids: List[str] = None) -> str:
    """
    Compute SHA256 signature from source IDs.
    
    Used to detect when a cognitive field needs updating based on source changes.
    
    Args:
        source_shard_ids: List of source shard IDs
        source_stardust_ids: Optional list of source stardust IDs
        
    Returns:
        SHA256 hex digest of sorted source IDs
    """
    all_ids = source_shard_ids + (source_stardust_ids or [])
    sorted_ids = sorted(all_ids)
    signature = hashlib.sha256("".join(sorted_ids).encode()).hexdigest()
    return signature


def compute_temporal_vector(
    field_nodes: List[FieldNode],
    source_shard_ids: List[str],
    previous_field: Optional[Dict[str, Any]] = None
) -> List[float]:
    """
    Compute temporal vector representing directional shift in cognitive field.
    
    For initial fields (no history), returns empty vector.
    For evolved fields, computes shift from previous state.
    
    Args:
        field_nodes: Current field nodes with embeddings
        source_shard_ids: Source shard IDs for this formation
        previous_field: Optional previous field state for comparison
        
    Returns:
        List of floats representing temporal drift direction
    """
    if not previous_field:
        return []
    
    try:
        current_embeddings = [node.embedding_vector for node in field_nodes if node.embedding_vector]
        if not current_embeddings or len(current_embeddings) == 0:
            return []
        
        current_mean = np.array(current_embeddings).mean(axis=0)
        
        previous_embeddings = previous_field.get("core_field", {}).get("field_nodes", [])
        if not previous_embeddings:
            return []
        
        previous_vectors = [node.get("embedding_vector") for node in previous_embeddings if node.get("embedding_vector")]
        if not previous_vectors:
            return []
        
        previous_mean = np.array(previous_vectors).mean(axis=0)
        
        temporal_vector = (current_mean - previous_mean).tolist()
        
        logger.info(f"[COMPUTATIONAL_UTILS] Computed temporal vector: magnitude {np.linalg.norm(temporal_vector):.4f}")
        return temporal_vector
        
    except Exception as e:
        logger.warning(f"[COMPUTATIONAL_UTILS] Failed to compute temporal vector: {e}")
        return []


def compute_stability_score(field_nodes: List[FieldNode], crosslinks: List[Any]) -> float:
    """
    Compute stability score for cognitive field based on node coherence and crosslink density.
    
    Higher scores indicate more stable, well-connected patterns.
    Lower scores indicate emerging or unstable patterns.
    
    Args:
        field_nodes: List of field nodes with coherence scores
        crosslinks: List of crosslinks between nodes
        
    Returns:
        Stability score between 0.0 and 1.0
    """
    if not field_nodes:
        return 0.5
    
    avg_coherence = sum(node.coherence for node in field_nodes) / len(field_nodes)
    
    expected_links = len(field_nodes) * (len(field_nodes) - 1) / 2 if len(field_nodes) > 1 else 1
    link_density = min(1.0, len(crosslinks) / expected_links) if expected_links > 0 else 0.0
    
    stability_score = (avg_coherence * 0.6) + (link_density * 0.4)
    
    logger.info(f"[COMPUTATIONAL_UTILS] Computed stability: {stability_score:.2f} (coherence: {avg_coherence:.2f}, density: {link_density:.2f})")
    return stability_score

