"""
Semantic Drift Calculator - Measures knowledge graph changes over time.

Computes drift score (0-1) that indicates how much a user's cognitive field network
has changed since the last intelligence analysis. Used by MAB to decide
whether to trigger new analysis.

Drift Factors:
1. Composition drift - cognitive field ID changes (Jaccard distance)
2. Centroid drift - embedding space changes (cosine distance) 
3. Topic drift - dimension distribution changes
4. Activity drift - formation velocity

Best Practices:
- Weighted combination of multiple signals
- Handles missing data gracefully
- Returns 1.0 for first-time users (trigger analysis)
- Fast computation (no LLM calls)
"""

import logging
from typing import List, Optional, Dict, Any, Tuple
import numpy as np
from app.utility.log_sanitizer import sanitize_user_id_for_log

logger = logging.getLogger(__name__)


async def compute_semantic_drift(user_id: str) -> float:
    """
    Compute semantic drift (0-1) for user's knowledge graph.
    
    Combines multiple drift metrics:
    1. Composition drift (cognitive field ID changes)
    2. Centroid drift (embedding changes) 
    3. Topic drift (dimension changes)
    4. Activity drift (formation rate)
    
    Args:
        user_id: User ID
    
    Returns:
        float: 0 = no change, 1 = complete change
    """
    from app.convex_toolkit.api.intelligence_convex import get_user_intelligence_config
    from app.convex_toolkit.api.cognitive_convex import get_all_cognitive_fields
    
    user_hash = sanitize_user_id_for_log(user_id)
    
    # Get last analysis baseline
    config_response = await get_user_intelligence_config(user_id)
    
    if not config_response.get("success"):
        logger.info(f"[DRIFT] No config for user {user_hash}, returning max drift (first analysis)")
        return 1.0
    
    config = config_response.get("data", {})
    last_snapshot = config.get("last_analysis_snapshot")
    
    if not last_snapshot:
        logger.info(f"[DRIFT] No baseline for user {user_hash}, returning max drift (first analysis)")
        return 1.0
    
    # Get current cognitive fields
    fields_response = await get_all_cognitive_fields(user_id, limit=1000)
    
    if not fields_response.get("success"):
        logger.warning(f"[DRIFT] Failed to get cognitive fields for user {user_hash}")
        return 0.5  # Neutral drift on error
    
    current_fields = fields_response.get("data", [])
    
    if not current_fields:
        logger.info(f"[DRIFT] No cognitive fields for user {user_hash}, returning 0 drift")
        return 0.0
    
    # Extract snapshot data
    old_field_ids = last_snapshot.get("field_ids", [])
    old_centroid = last_snapshot.get("semantic_centroid")
    old_topics = last_snapshot.get("topics", [])
    old_field_count = last_snapshot.get("field_count", 0)
    
    # Compute individual drifts
    composition = compute_composition_drift(old_field_ids, current_fields)
    centroid = compute_centroid_drift(old_centroid, current_fields)
    topic = compute_topic_drift(old_topics, current_fields)
    activity = compute_activity_drift(old_field_count, len(current_fields))
    
    # Weighted combination
    # Centroid drift is most important (actual semantic change)
    # Composition comes second (structural change)
    # Topic and activity provide additional signals
    drift = (
        0.4 * centroid +
        0.3 * composition +
        0.2 * topic +
        0.1 * activity
    )
    
    logger.info(
        f"[DRIFT] User {user_hash}: comp={composition:.3f}, "
        f"cent={centroid:.3f}, topic={topic:.3f}, activity={activity:.3f}, "
        f"total={drift:.3f}"
    )
    
    return min(1.0, drift)


def compute_composition_drift(
    old_ids: List[str], 
    current_fields: List[Dict[str, Any]]
) -> float:
    """
    Jaccard distance between cognitive field sets.
    
    Measures how much the set of cognitive fields has changed.
    0 = same fields, 1 = completely different fields
    """
    current_ids = [f.get("_id") for f in current_fields if f.get("_id")]
    
    old_set = set(old_ids)
    new_set = set(current_ids)
    
    if not old_set or not new_set:
        return 0.5  # Neutral
    
    # Calculate set changes
    added = len(new_set - old_set)
    removed = len(old_set - new_set)
    unchanged = len(old_set & new_set)
    total = max(len(old_set), len(new_set))
    
    if total == 0:
        return 0.0
    
    # Jaccard distance = 1 - (intersection / union)
    intersection = len(old_set & new_set)
    union = len(old_set | new_set)
    jaccard_distance = 1 - (intersection / union) if union > 0 else 0.5
    
    logger.debug(
        f"[DRIFT:COMPOSITION] Added: {added}, Removed: {removed}, "
        f"Unchanged: {unchanged}, Jaccard distance: {jaccard_distance:.3f}"
    )
    
    return jaccard_distance


def compute_centroid_drift(
    old_centroid: Optional[List[float]],
    current_fields: List[Dict[str, Any]]
) -> float:
    """
    Cosine distance between embedding centroids.
    
    Measures semantic drift in high-dimensional space.
    Most reliable indicator of actual knowledge changes.
    
    0 = same semantic space, 1 = completely different semantics
    """
    if not old_centroid:
        logger.debug("[DRIFT:CENTROID] No old centroid, returning neutral")
        return 0.5
    
    # Extract embeddings from current cognitive fields
    embeddings = []
    for f in current_fields:
        embedding = f.get("embedding")
        if embedding and isinstance(embedding, (list, np.ndarray)):
            if isinstance(embedding, list) and len(embedding) > 0:
                embeddings.append(embedding)
    
    if not embeddings:
        logger.debug("[DRIFT:CENTROID] No embeddings in current cognitive fields")
        return 0.5
    
    # Compute current centroid
    try:
        current_centroid = np.mean(embeddings, axis=0)
        old_centroid_np = np.array(old_centroid)
        
        # Cosine similarity
        similarity = np.dot(old_centroid_np, current_centroid) / (
            np.linalg.norm(old_centroid_np) * np.linalg.norm(current_centroid)
        )
        
        # Convert to distance (0-1 range)
        # Similarity of 1.0 → distance 0.0
        # Similarity of 0.0 → distance 0.5
        # Similarity of -1.0 → distance 1.0
        distance = (1 - similarity) / 2
        
        logger.debug(
            f"[DRIFT:CENTROID] Similarity: {similarity:.3f}, "
            f"Distance: {distance:.3f}"
        )
        
        return float(distance)
        
    except Exception as e:
        logger.warning(f"[DRIFT:CENTROID] Error computing centroid drift: {e}")
        return 0.5


def compute_topic_drift(
    old_topics: List[str], 
    current_fields: List[Dict[str, Any]]
) -> float:
    """
    Topic distribution drift.
    
    Measures changes in the dimensions/topics of cognitive fields.
    0 = same topic mix, 1 = completely different topics
    """
    current_topics = []
    for f in current_fields:
        dimension = f.get("dimension")
        if dimension:
            current_topics.append(dimension)
    
    old_set = set(old_topics)
    new_set = set(current_topics)
    
    if not old_set or not new_set:
        logger.debug("[DRIFT:TOPIC] Missing topic data, returning neutral")
        return 0.5
    
    # Jaccard distance for topics
    intersection = len(old_set & new_set)
    union = len(old_set | new_set)
    
    distance = 1 - (intersection / union) if union > 0 else 0.5
    
    logger.debug(
        f"[DRIFT:TOPIC] Old topics: {len(old_set)}, "
        f"New topics: {len(new_set)}, Distance: {distance:.3f}"
    )
    
    return distance


def compute_activity_drift(
    old_count: int, 
    new_count: int
) -> float:
    """
    Activity drift based on cognitive field count changes.
    
    Rapid growth indicates high activity and potential drift.
    0 = stable count, 1 = rapid growth/shrinkage
    """
    if old_count == 0:
        return 1.0 if new_count > 0 else 0.0
    
    # Compute relative change
    change_ratio = abs(new_count - old_count) / old_count
    
    # Convert to 0-1 scale (saturates at 50% change)
    drift = min(1.0, change_ratio / 0.5)
    
    logger.debug(
        f"[DRIFT:ACTIVITY] Old: {old_count}, New: {new_count}, "
        f"Change ratio: {change_ratio:.3f}, Drift: {drift:.3f}"
    )
    
    return drift


async def create_analysis_snapshot(
    user_id: str,
    fields: List[Dict[str, Any]]
) -> Dict[str, Any]:
    """
    Create snapshot of current state for future drift calculation.
    
    Called after intelligence analysis completes.
    Stores baseline for next drift calculation.
    
    Args:
        user_id: User ID
        fields: Current cognitive fields
    
    Returns:
        Snapshot dict to store in intelligence config
    """
    import time
    
    # Extract field IDs
    field_ids = [f.get("_id") for f in fields if f.get("_id")]
    
    # Extract topics/dimensions
    topics = list(set(
        f.get("dimension") 
        for f in fields 
        if f.get("dimension")
    ))
    
    # Compute centroid if embeddings available
    embeddings = []
    for f in fields:
        embedding = f.get("embedding")
        if embedding and isinstance(embedding, (list, np.ndarray)):
            if isinstance(embedding, list) and len(embedding) > 0:
                embeddings.append(embedding)
    
    centroid = None
    if embeddings:
        try:
            centroid = np.mean(embeddings, axis=0).tolist()
        except Exception as e:
            logger.warning(f"[DRIFT] Error computing centroid for snapshot: {e}")
    
    snapshot = {
        "field_ids": field_ids,
        "field_count": len(fields),
        "topics": topics,
        "semantic_centroid": centroid,
        "snapshot_timestamp": int(time.time() * 1000),
    }
    
    user_hash = sanitize_user_id_for_log(user_id)
    logger.info(
        f"[DRIFT] Created snapshot for user {user_hash}: "
        f"{len(field_ids)} cognitive fields, {len(topics)} topics, "
        f"centroid={'yes' if centroid else 'no'}"
    )
    
    return snapshot

