"""
Contradiction Detector - Enhanced embedding-based approach for detecting conflicting crystals.

Architecture:
1. Fast filter: Vector similarity to find related crystals
2. Embedding-based contradiction analysis: Semantic similarity with contradiction detection
3. Enhanced heuristic check: Expanded keyword-based contradiction patterns (fallback)
4. Deep analysis (optional): LLM verification for subtle contradictions

Production-ready, minimal code, reuses existing services with embedding-based improvements.
"""

import logging
import numpy as np
from typing import List, Dict, Any, Tuple, Optional
from dataclasses import dataclass

from app.agents.shared_services.vector_search_service import vector_search_service, VectorSearchRequest
from app.agents.shared_services.embedding_service import embedding_service
from app.agents.agent_factory import create_agent

logger = logging.getLogger(__name__)


# Enhanced contradiction keyword pairs (expanded from shard logic)
CONTRADICTION_PAIRS = [
    # Temporal contradictions
    ("always", "never"), ("early", "late"), ("morning", "night"), ("day", "night"),
    ("first", "last"), ("beginning", "end"), ("start", "finish"),
    
    # Preference contradictions  
    ("loves", "hates"), ("prefers", "avoids"), ("enjoys", "dislikes"), ("likes", "dislikes"),
    ("wants", "avoids"), ("seeks", "avoids"), ("craves", "avoids"),
    
    # Behavioral contradictions
    ("organized", "disorganized"), ("structured", "chaotic"), ("planned", "spontaneous"),
    ("introvert", "extrovert"), ("quiet", "loud"), ("private", "public"),
    ("cautious", "impulsive"), ("careful", "reckless"), ("patient", "impatient"),
    ("detail-oriented", "big-picture"), ("focused", "distracted"), ("concentrated", "scattered"),
    
    # Emotional contradictions
    ("happy", "sad"), ("excited", "bored"), ("confident", "insecure"), ("calm", "anxious"),
    ("optimistic", "pessimistic"), ("hopeful", "hopeless"), ("positive", "negative"),
    
    # Social contradictions
    ("social", "antisocial"), ("outgoing", "shy"), ("talkative", "quiet"), ("open", "closed"),
    ("trusting", "suspicious"), ("forgiving", "resentful"), ("generous", "selfish"),
    
    # Work style contradictions
    ("collaborative", "independent"), ("team", "solo"), ("group", "individual"),
    ("fast", "slow"), ("quick", "thorough"), ("efficient", "careful"), ("speed", "quality"),
    
    # Learning style contradictions
    ("visual", "auditory"), ("hands-on", "theoretical"), ("practical", "abstract"),
    ("concrete", "abstract"), ("specific", "general"), ("detailed", "overview")
]


@dataclass
class ContradictionResult:
    """Result of contradiction detection."""
    crystal1_id: str
    crystal2_id: str
    confidence: float  # 0-1
    reason: str
    detection_method: str  # "heuristic" or "llm"


async def detect_contradictions(
    user_id: str,
    crystals: List[Dict[str, Any]],
    analysis_depth: str = "standard"
) -> List[ContradictionResult]:
    """
    Detect contradictions between crystals using hybrid approach.
    
    Args:
        user_id: User ID
        crystals: List of crystal dicts
        analysis_depth: "standard" (heuristic) or "deep" (+ LLM)
    
    Returns:
        List of ContradictionResult objects
    """
    if len(crystals) < 2:
        return []
    
    logger.info(f"[CONTRADICTION] Detecting contradictions in {len(crystals)} crystals, depth={analysis_depth}")
    
    contradictions = []
    
    # Group crystals by dimension for efficient checking
    by_dimension = {}
    for crystal in crystals:
        dim = crystal.get("dimension", "unknown")
        if dim not in by_dimension:
            by_dimension[dim] = []
        by_dimension[dim].append(crystal)
    
    # Check each dimension independently
    for dimension, dim_crystals in by_dimension.items():
        if len(dim_crystals) < 2:
            continue
        
        logger.debug(f"[CONTRADICTION] Checking {len(dim_crystals)} crystals in dimension '{dimension}'")
        
        # Find contradictions within dimension
        dim_contradictions = await _detect_in_dimension(
            user_id, dim_crystals, analysis_depth
        )
        
        contradictions.extend(dim_contradictions)
    
    logger.info(f"[CONTRADICTION] Found {len(contradictions)} contradictions")
    
    return contradictions


async def _detect_in_dimension(
    user_id: str,
    crystals: List[Dict[str, Any]],
    analysis_depth: str
) -> List[ContradictionResult]:
    """Detect contradictions within a single dimension."""
    contradictions = []
    
    # For each crystal, find related crystals via vector similarity
    for i, crystal in enumerate(crystals):
        # Find similar crystals using vector search
        similar = await _find_similar_crystals(
            user_id, crystal, crystals, threshold=0.75, limit=5
        )
        
        # Check each similar crystal for contradictions
        for similar_crystal in similar:
            # Skip if already checked (avoid duplicates)
            similar_id = similar_crystal.get("_id")
            crystal_id = crystal.get("_id")
            
            if not crystal_id or not similar_id:
                continue
            
            # Check if pair already found (order-independent)
            if _is_pair_checked(contradictions, crystal_id, similar_id):
                continue
            
            # Embedding-based contradiction check (primary method)
            embedding_result = await _check_embedding_contradiction(crystal, similar_crystal, user_id)
            
            if embedding_result:
                contradictions.append(embedding_result)
                continue
            
            # Heuristic check (fallback method)
            heuristic_result = _check_heuristic_contradiction(crystal, similar_crystal)
            
            if heuristic_result:
                contradictions.append(heuristic_result)
                continue
            
            # LLM check (only for deep analysis on high-similarity pairs)
            if analysis_depth == "deep" and similar_crystal.get("score", 0) > 0.8:
                llm_result = await _check_llm_contradiction(crystal, similar_crystal)
                if llm_result:
                    contradictions.append(llm_result)
    
    return contradictions


async def _find_similar_crystals(
    user_id: str,
    crystal: Dict[str, Any],
    all_crystals: List[Dict[str, Any]],
    threshold: float = 0.75,
    limit: int = 5
) -> List[Dict[str, Any]]:
    """Find similar crystals using vector search."""
    try:
        # Extract searchable content
        content = _extract_crystal_content(crystal)
        if not content:
            return []
        
        # Vector search
        search_request = VectorSearchRequest(
            query=content,
            user_id=user_id,
            content_types=["crystal"],
            limit=limit + 1,  # +1 for self
            threshold=threshold
        )
        
        results = await vector_search_service.search_similar_content(search_request)
        
        # Filter out self and format
        similar = []
        crystal_id = crystal.get("_id")
        
        for result in results:
            if result.content_id != crystal_id:
                # Find full crystal data
                full_crystal = next(
                    (c for c in all_crystals if c.get("_id") == result.content_id),
                    None
                )
                if full_crystal:
                    # Add score to crystal dict
                    full_crystal_copy = full_crystal.copy()
                    full_crystal_copy["score"] = result.score
                    similar.append(full_crystal_copy)
        
        return similar[:limit]
        
    except Exception as e:
        logger.debug(f"[CONTRADICTION] Vector search failed: {e}")
        return []


def _extract_crystal_content(crystal: Dict[str, Any]) -> str:
    """Extract searchable content from crystal."""
    parts = [
        crystal.get("name", ""),
        crystal.get("core_insight", ""),
        crystal.get("description", ""),
    ]
    return " ".join(filter(None, parts)).strip()


async def _check_embedding_contradiction(
    crystal1: Dict[str, Any],
    crystal2: Dict[str, Any],
    user_id: str
) -> Optional[ContradictionResult]:
    """
    Check for contradiction using embedding-based semantic analysis.
    
    Uses vector similarity to detect semantic contradictions between crystals.
    High similarity + contradiction indicators = potential contradiction.
    """
    try:
        # Extract crystal content for embedding generation
        content1 = _extract_crystal_content(crystal1)
        content2 = _extract_crystal_content(crystal2)
        
        if not content1 or not content2:
            return None
        
        # Generate embeddings for both crystals
        from app.agents.shared_services.embedding_service import EmbeddingRequest
        
        # Create embedding requests
        request1 = EmbeddingRequest(
            text=content1,
            content_id=f"contradiction_check_{crystal1.get('_id', 'unknown')}",
            content_type="crystal",
            user_id=user_id,
            title=crystal1.get("name", "Unknown")
        )
        
        request2 = EmbeddingRequest(
            text=content2,
            content_id=f"contradiction_check_{crystal2.get('_id', 'unknown')}",
            content_type="crystal", 
            user_id=user_id,
            title=crystal2.get("name", "Unknown")
        )
        
        # Generate embeddings
        embedding1_result = await embedding_service.generate_embedding(request1)
        embedding2_result = await embedding_service.generate_embedding(request2)
        
        if not embedding1_result.success or not embedding2_result.success:
            logger.debug(f"[CONTRADICTION] Failed to generate embeddings for contradiction check")
            return None
        
        # Calculate cosine similarity
        similarity = _cosine_similarity(embedding1_result.embedding, embedding2_result.embedding)
        
        # High similarity (>0.7) suggests related content
        # Check if this related content contains contradiction indicators
        if similarity > 0.7:
            contradiction_score = _calculate_contradiction_score(content1, content2)
            
            # If contradiction score is high, this is likely a contradiction
            if contradiction_score > 0.6:
                return ContradictionResult(
                    crystal1_id=crystal1.get("_id"),
                    crystal2_id=crystal2.get("_id"),
                    confidence=min(0.9, similarity * contradiction_score),
                    reason=f"Embedding-based contradiction detected (similarity: {similarity:.2f}, contradiction score: {contradiction_score:.2f})",
                    detection_method="embedding"
                )
        
        return None
        
    except Exception as e:
        logger.debug(f"[CONTRADICTION] Embedding contradiction check failed: {e}")
        return None


def _cosine_similarity(embedding1: List[float], embedding2: List[float]) -> float:
    """Calculate cosine similarity between two embeddings."""
    try:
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
        logger.debug(f"[CONTRADICTION] Cosine similarity calculation failed: {e}")
        return 0.0


def _calculate_contradiction_score(content1: str, content2: str) -> float:
    """
    Calculate contradiction score based on keyword analysis.
    
    Returns a score between 0 and 1 indicating likelihood of contradiction.
    """
    try:
        text1 = content1.lower()
        text2 = content2.lower()
        
        if not text1 or not text2:
            return 0.0
        
        contradiction_matches = 0
        total_pairs = len(CONTRADICTION_PAIRS)
        
        # Check each contradiction pair
        for word1, word2 in CONTRADICTION_PAIRS:
            # Check both directions
            if (word1 in text1 and word2 in text2) or (word2 in text1 and word1 in text2):
                contradiction_matches += 1
        
        # Return normalized score
        return contradiction_matches / total_pairs if total_pairs > 0 else 0.0
        
    except Exception as e:
        logger.debug(f"[CONTRADICTION] Contradiction score calculation failed: {e}")
        return 0.0


def _check_heuristic_contradiction(
    crystal1: Dict[str, Any],
    crystal2: Dict[str, Any]
) -> Optional[ContradictionResult]:
    """Check for contradiction using enhanced keyword pairs (fallback method)."""
    try:
        text1 = _extract_crystal_content(crystal1).lower()
        text2 = _extract_crystal_content(crystal2).lower()
        
        if not text1 or not text2:
            return None
        
        # Check each contradiction pair
        for word1, word2 in CONTRADICTION_PAIRS:
            # Check both directions
            if (word1 in text1 and word2 in text2) or (word2 in text1 and word1 in text2):
                return ContradictionResult(
                    crystal1_id=crystal1.get("_id"),
                    crystal2_id=crystal2.get("_id"),
                    confidence=0.7,  # Moderate confidence for heuristics
                    reason=f"Contradictory keywords: '{word1}' vs '{word2}'",
                    detection_method="heuristic"
                )
        
        return None
        
    except Exception as e:
        logger.debug(f"[CONTRADICTION] Heuristic check failed: {e}")
        return None


async def _check_llm_contradiction(
    crystal1: Dict[str, Any],
    crystal2: Dict[str, Any]
) -> Optional[ContradictionResult]:
    """Check for contradiction using LLM (deep analysis only)."""
    try:
        # Extract key info
        name1 = crystal1.get("name", "Unknown")
        insight1 = crystal1.get("core_insight", "")
        name2 = crystal2.get("name", "Unknown")
        insight2 = crystal2.get("core_insight", "")
        
        if not insight1 or not insight2:
            return None
        
        # Build prompt
        prompt = f"""Analyze these two patterns for contradictions:

Pattern 1: {name1}
Insight: {insight1}

Pattern 2: {name2}
Insight: {insight2}

Do these patterns contradict each other? Consider:
- Direct contradictions (opposite behaviors/preferences)
- Temporal contradictions (mutually exclusive timing)
- Logical contradictions (incompatible beliefs)

Respond with JSON only:
{{
  "contradicts": <boolean>,
  "confidence": <0-1 float>,
  "reason": "<brief explanation if true>"
}}"""

        # Call LLM
        agent = create_agent(model_name="gpt-4o-mini", temperature=0.0)
        response = await agent.ainvoke(prompt)
        
        # Parse response
        import json
        result = json.loads(response.strip())
        
        if result.get("contradicts") and result.get("confidence", 0) > 0.6:
            return ContradictionResult(
                crystal1_id=crystal1.get("_id"),
                crystal2_id=crystal2.get("_id"),
                confidence=result["confidence"],
                reason=result.get("reason", "LLM detected contradiction"),
                detection_method="llm"
            )
        
        return None
        
    except Exception as e:
        logger.debug(f"[CONTRADICTION] LLM check failed: {e}")
        return None


def _is_pair_checked(
    contradictions: List[ContradictionResult],
    id1: str,
    id2: str
) -> bool:
    """Check if crystal pair already found (order-independent)."""
    for c in contradictions:
        if (c.crystal1_id == id1 and c.crystal2_id == id2) or \
           (c.crystal1_id == id2 and c.crystal2_id == id1):
            return True
    return False

