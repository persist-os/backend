"""
Crystal Helper Functions - Utility functions for Crystal operations

Extracted from crystal_models.py to keep the main model clean and focused.
Contains helper functions for confidence conversion, keyword extraction, and other utilities.
"""

import re
import time
import logging
from typing import List, Dict, Any, Optional
from app.models.entity_models import LifecycleStage
from app.models.crystal_models import Crystal

logger = logging.getLogger(__name__)


def extract_crystal_keywords(crystal) -> List[str]:
    """
    Extract keywords from crystal for consolidation matching.
    
    Args:
        crystal: Crystal instance with name, description, core_insight, etc.
    
    Returns:
        List of lowercase keywords representing this crystal
    """
    # Combine text fields
    text = " ".join([
        crystal.name,
        crystal.description or "",
        crystal.core_insight or "",
        " ".join(crystal.behavioral_implications or []),
        " ".join(crystal.interaction_guidance or [])
    ])
    
    # Extract words (4+ chars, lowercase)
    words = re.findall(r'\b[a-z]{4,}\b', text.lower())
    
    # Remove common stopwords
    stopwords = {
        "this", "that", "with", "from", "have", "been", "will",
        "user", "person", "shows", "reveals", "suggests", "indicates"
    }
    
    keywords = [w for w in words if w not in stopwords]
    
    # Return unique keywords (top 20)
    return list(dict.fromkeys(keywords))[:20]


def float_to_confidence_string(confidence: float) -> str:
    """
    Convert float confidence to string for Convex schema compatibility.
    
    Args:
        confidence: Float confidence score (0.0-1.0)
    
    Returns:
        String confidence level
    """
    if confidence >= 0.9:
        return "very_high"
    elif confidence >= 0.8:
        return "high"
    elif confidence >= 0.6:
        return "medium"
    elif confidence >= 0.3:
        return "low"
    else:
        return "very_low"


def confidence_string_to_float(confidence_str: str) -> float:
    """
    Convert string confidence to float for internal processing.
    
    Args:
        confidence_str: String confidence level
    
    Returns:
        Float confidence score (0.0-1.0)
    """
    confidence_map = {
        "low": 0.3,
        "very_low": 0.2,
        "medium": 0.6,
        "high": 0.8,
        "very_high": 0.9
    }
    return confidence_map.get(confidence_str.lower(), 0.5)


def parse_lifecycle_stage(lifecycle_raw: Any) -> LifecycleStage:
    """
    Parse lifecycle stage from various input formats.
    
    Args:
        lifecycle_raw: String, LifecycleStage enum, or other format
    
    Returns:
        LifecycleStage enum value
    """
    if isinstance(lifecycle_raw, str):
        try:
            return LifecycleStage(lifecycle_raw)
        except ValueError:
            return LifecycleStage.embryo
    elif isinstance(lifecycle_raw, LifecycleStage):
        return lifecycle_raw
    else:
        return LifecycleStage.embryo


def create_crystal_from_dict(data: Dict[str, Any]) -> 'Crystal':
    """
    Create Crystal instance from Convex data dict.
    
    Args:
        data: Dictionary containing crystal data from Convex
    
    Returns:
        Crystal instance
    """
    from app.models.crystal_models import Crystal
    
    # Handle confidence conversion from string to float
    confidence_raw = data.get("confidence_score", data.get("confidence", 0.5))
    if isinstance(confidence_raw, str):
        confidence = confidence_string_to_float(confidence_raw)
    else:
        confidence = float(confidence_raw) if confidence_raw is not None else 0.5
    
    # Handle lifecycle stage
    lifecycle_stage = parse_lifecycle_stage(
        data.get("lifecycle_stage", data.get("lifecycleStage", "embryo"))
    )
    
    return Crystal(
        entity_id=data.get("crystal_id", data.get("_id", "")),
        crystal_id=data.get("crystal_id", data.get("_id", "")),
        user_id=data.get("userId", data.get("user_id", "")),
        name=data.get("name", ""),
        description=data.get("description", ""),
        crystal_type=data.get("crystal_type", "stable_trait"),
        dimension=data.get("dimension", "unknown"),
        core_insight=data.get("core_insight", ""),
        behavioral_implications=data.get("behavioral_implications", []),
        interaction_guidance=data.get("interaction_guidance", []),
        confidence=confidence,
        lifecycle_stage=lifecycle_stage,
        evidence_strength=data.get("evidence_strength", "weak"),
        shardIds=data.get("shardIds", data.get("shard_ids", [])),
        observation_count=data.get("observation_count", 0),
        source_ids=data.get("source_ids", []),
        source_count=data.get("source_count", 0),
        created_at=data.get("createdAt", data.get("created_at", time.time())),
        updated_at=data.get("updatedAt", data.get("updated_at", time.time())),
        convex_id=data.get("_id"),
    )


def crystal_to_dict(crystal) -> Dict[str, Any]:
    """
    Convert crystal to dict for Convex storage.
    
    Args:
        crystal: Crystal instance
    
    Returns:
        Dictionary ready for Convex storage
    """
    # Convert float confidence to string for Convex schema compatibility
    confidence_str = float_to_confidence_string(crystal.confidence)
    
    return {
        "crystal_id": crystal.entity_id,
        "userId": crystal.user_id,
        "name": crystal.name,
        "description": crystal.description or "",
        "crystal_type": crystal.crystal_type or "stable_trait",
        "dimension": crystal.dimension or "",
        "core_insight": crystal.core_insight or "",
        "behavioral_implications": crystal.behavioral_implications or [],
        "interaction_guidance": crystal.interaction_guidance or [],
        "confidence_score": confidence_str,
        "evidence_strength": crystal.evidence_strength,
        "lifecycle_stage": crystal.lifecycle_stage.value if hasattr(crystal.lifecycle_stage, 'value') else crystal.lifecycle_stage,
        "shardIds": crystal.shardIds or [],
        "observation_count": crystal.observation_count or 0,
        "createdAt": crystal.created_at,
        "updatedAt": crystal.updated_at,
    }


def merge_crystal_evidence(primary_crystal, other_crystal, llm_guidance: Optional[Dict[str, Any]] = None) -> 'Crystal':
    """
    Merge evidence from another crystal into the primary crystal.
    
    Args:
        primary_crystal: Crystal to absorb evidence into
        other_crystal: Crystal to absorb evidence from
        llm_guidance: Optional LLM guidance for consolidation
    
    Returns:
        Updated primary crystal with merged evidence
    """
    if not isinstance(other_crystal, type(primary_crystal)):
        raise TypeError(f"Can only merge crystals of same type, got {type(other_crystal)}")
    
    # Use LLM guidance if provided
    if llm_guidance:
        if 'consolidated_name' in llm_guidance:
            primary_crystal.name = llm_guidance['consolidated_name']
        if 'consolidated_description' in llm_guidance:
            primary_crystal.description = llm_guidance['consolidated_description']
    
    # Merge shards (unique)
    primary_crystal.shardIds = list(set(primary_crystal.shardIds + (other_crystal.shardIds or [])))
    
    # Merge source IDs
    primary_crystal.source_ids = list(set(primary_crystal.source_ids + other_crystal.source_ids))
    primary_crystal.source_count = len(primary_crystal.source_ids)
    
    # Boost confidence (evidence of agreement)
    confidence_boost = min(0.1, other_crystal.confidence * 0.3)
    primary_crystal.confidence = min(1.0, primary_crystal.confidence + confidence_boost)
    
    # Update observation count
    primary_crystal.observation_count = (primary_crystal.observation_count or 0) + (other_crystal.observation_count or 1)
    
    # Update evidence strength based on observation count
    if primary_crystal.observation_count >= 10:
        primary_crystal.evidence_strength = "strong"
    elif primary_crystal.observation_count >= 5:
        primary_crystal.evidence_strength = "moderate"
    
    # Merge behavioral implications (unique)
    self_behavioral = primary_crystal.behavioral_implications or []
    other_behavioral = other_crystal.behavioral_implications if hasattr(other_crystal, 'behavioral_implications') else []
    primary_crystal.behavioral_implications = list(set(self_behavioral + other_behavioral))[:10]
    
    # Merge interaction guidance (unique)
    self_guidance = primary_crystal.interaction_guidance or []
    other_guidance = other_crystal.interaction_guidance if hasattr(other_crystal, 'interaction_guidance') else []
    primary_crystal.interaction_guidance = list(set(self_guidance + other_guidance))[:10]
    
    # Update timestamp
    primary_crystal.updated_at = time.time()
    
    logger.info(
        f"[CRYSTAL MERGE] '{primary_crystal.name}' merged evidence from '{other_crystal.name}' "
        f"(confidence {primary_crystal.confidence:.2f}, shards {len(primary_crystal.shardIds)}, obs {primary_crystal.observation_count})"
    )
    
    return primary_crystal


def calculate_evidence_strength(observation_count: int) -> str:
    """Calculate evidence strength based on observation count."""
    if observation_count >= 20:
        return "overwhelming"
    elif observation_count >= 10:
        return "strong"
    elif observation_count >= 5:
        return "moderate"
    else:
        return "weak"


def text_similarity(text1: str, text2: str) -> float:
    """Calculate text similarity using word overlap."""
    if not text1 or not text2:
        return 0.0
        
    words1 = set(text1.lower().split())
    words2 = set(text2.lower().split())
    
    if not words1 or not words2:
        return 0.0
        
    intersection = words1.intersection(words2)
    union = words1.union(words2)
    
    return len(intersection) / len(union) if union else 0.0


def calculate_confidence_improvement(new_crystal, existing_crystal) -> float:
    """Calculate confidence level improvement."""
    confidence_map = {"developing": 1, "moderate": 2, "high": 3, "very_high": 4}
    
    existing_score = confidence_map.get(getattr(existing_crystal, 'confidence_score', 'moderate'), 2)
    new_score = confidence_map.get(getattr(new_crystal, 'confidence_score', 'moderate'), 2)
    
    return max(0, new_score - existing_score)


def calculate_strength_improvement(new_crystal, existing_crystal) -> float:
    """Calculate evidence strength improvement."""
    strength_map = {"weak": 1, "moderate": 2, "strong": 3, "overwhelming": 4}
    
    existing_score = strength_map.get(getattr(existing_crystal, 'evidence_strength', 'moderate'), 2)
    new_score = strength_map.get(getattr(new_crystal, 'evidence_strength', 'moderate'), 2)
    
    return max(0, new_score - existing_score)


# =========================================================================
# 🧠 EMBEDDING-BASED SIMILARITY FUNCTIONS
# =========================================================================

def cosine_similarity(embedding1: List[float], embedding2: List[float]) -> float:
    """
    Calculate cosine similarity between two embeddings.
    
    Args:
        embedding1: First embedding vector
        embedding2: Second embedding vector
    
    Returns:
        Cosine similarity score (0-1)
    """
    try:
        import numpy as np
        
        vec1 = np.array(embedding1)
        vec2 = np.array(embedding2)
        
        # Calculate cosine similarity
        dot_product = np.dot(vec1, vec2)
        norm1 = np.linalg.norm(vec1)
        norm2 = np.linalg.norm(vec2)
        
        if norm1 == 0 or norm2 == 0:
            return 0.0
        
        return dot_product / (norm1 * norm2)
        
    except Exception as e:
        logger.debug(f"[CRYSTAL HELPERS] Cosine similarity calculation failed: {e}")
        return 0.0


async def calculate_crystal_similarity(
    crystal1: Crystal, 
    crystal2: Crystal, 
    user_id: str,
    embedding_service=None
) -> float:
    """
    Calculate semantic similarity between two crystals using embeddings.
    
    Args:
        crystal1: First crystal
        crystal2: Second crystal
        user_id: User ID for embedding generation
        embedding_service: Optional embedding service instance
    
    Returns:
        Similarity score (0-1)
    """
    try:
        if not embedding_service:
            from app.agents.shared_services.embedding_service import embedding_service
        
        # Extract content for both crystals
        content1 = extract_crystal_content_for_similarity(crystal1)
        content2 = extract_crystal_content_for_similarity(crystal2)
        
        if not content1 or not content2:
            return 0.0
        
        # Generate embeddings
        from app.agents.shared_services.embedding_service import EmbeddingRequest
        
        request1 = EmbeddingRequest(
            text=content1,
            content_id=f"similarity_{crystal1.crystal_id or 'unknown'}",
            content_type="crystal",
            user_id=user_id,
            title=crystal1.name or "Unknown"
        )
        
        request2 = EmbeddingRequest(
            text=content2,
            content_id=f"similarity_{crystal2.crystal_id or 'unknown'}",
            content_type="crystal",
            user_id=user_id,
            title=crystal2.name or "Unknown"
        )
        
        embedding1_result = await embedding_service.generate_embedding(request1)
        embedding2_result = await embedding_service.generate_embedding(request2)
        
        if not embedding1_result.success or not embedding2_result.success:
            logger.debug(f"[CRYSTAL HELPERS] Failed to generate embeddings for similarity calculation")
            return 0.0
        
        # Calculate cosine similarity
        return cosine_similarity(embedding1_result.embedding, embedding2_result.embedding)
        
    except Exception as e:
        logger.debug(f"[CRYSTAL HELPERS] Crystal similarity calculation failed: {e}")
        return 0.0


def extract_crystal_content_for_similarity(crystal: Crystal) -> str:
    """
    Extract comprehensive content from crystal for similarity calculations.
    
    Args:
        crystal: Crystal instance
    
    Returns:
        Combined text content for embedding generation
    """
    parts = [
        crystal.name or "",
        crystal.core_insight or "",
        crystal.description or "",
        crystal.dimension or "",
        " ".join(crystal.behavioral_implications or []),
        " ".join(crystal.interaction_guidance or []),
        " ".join(crystal.tags or [])
    ]
    return " ".join(filter(None, parts)).strip()


def calculate_semantic_distance(crystal1: Crystal, crystal2: Crystal) -> float:
    """
    Calculate semantic distance between crystals (1 - similarity).
    
    Args:
        crystal1: First crystal
        crystal2: Second crystal
    
    Returns:
        Semantic distance (0-1, where 0 = identical, 1 = completely different)
    """
    try:
        # Use text similarity as fallback
        content1 = extract_crystal_content_for_similarity(crystal1)
        content2 = extract_crystal_content_for_similarity(crystal2)
        
        similarity = text_similarity(content1, content2)
        return 1.0 - similarity
        
    except Exception as e:
        logger.debug(f"[CRYSTAL HELPERS] Semantic distance calculation failed: {e}")
        return 1.0


def are_crystals_semantically_similar(
    crystal1: Crystal, 
    crystal2: Crystal, 
    threshold: float = 0.7
) -> bool:
    """
    Check if two crystals are semantically similar based on text analysis.
    
    Args:
        crystal1: First crystal
        crystal2: Second crystal
        threshold: Similarity threshold (default 0.7)
    
    Returns:
        True if crystals are similar above threshold
    """
    try:
        content1 = extract_crystal_content_for_similarity(crystal1)
        content2 = extract_crystal_content_for_similarity(crystal2)
        
        similarity = text_similarity(content1, content2)
        return similarity >= threshold
        
    except Exception as e:
        logger.debug(f"[CRYSTAL HELPERS] Semantic similarity check failed: {e}")
        return False


def calculate_crystal_relationship_strength(
    crystal1: Crystal, 
    crystal2: Crystal,
    similarity_score: float
) -> str:
    """
    Calculate relationship strength between crystals based on similarity.
    
    Args:
        crystal1: First crystal
        crystal2: Second crystal
        similarity_score: Pre-calculated similarity score
    
    Returns:
        Relationship strength: "strong", "moderate", "weak", or "none"
    """
    try:
        # Base strength on similarity score
        if similarity_score >= 0.8:
            return "strong"
        elif similarity_score >= 0.6:
            return "moderate"
        elif similarity_score >= 0.4:
            return "weak"
        else:
            return "none"
            
    except Exception as e:
        logger.debug(f"[CRYSTAL HELPERS] Relationship strength calculation failed: {e}")
        return "none"
