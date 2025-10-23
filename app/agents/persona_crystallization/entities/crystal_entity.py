"""
Crystal Entity - Intelligence entity implementation for personality crystals

Crystals represent "Who You Are" - stable personality insights formed from shards.
"""

import logging
import time
from typing import List, Dict, Any, Optional
from .base import IntelligenceEntity, LifecycleStage

logger = logging.getLogger(__name__)


class CrystalEntity(IntelligenceEntity):
    """
    Crystal implementation of IntelligenceEntity.
    
    Crystals are formed from shard clusters and represent stable personality patterns.
    """
    
    # Crystal-specific fields
    crystal_type: str = "stable_trait"  # Type from CrystalType enum
    dimension: str = "unknown"
    core_insight: str = ""
    behavioral_implications: List[str] = []
    interaction_guidance: List[str] = []
    shard_ids: List[str] = []  # Shards that formed this crystal
    observation_count: int = 0
    
    def __init__(self, **data):
        # Set entity_type for parent class
        data['entity_type'] = 'crystal'
        super().__init__(**data)
    
    def extract_keywords(self) -> List[str]:
        """Extract keywords from crystal for consolidation matching."""
        import re
        
        # Combine text fields
        text = " ".join([
            self.name,
            self.description,
            self.core_insight,
            " ".join(self.behavioral_implications),
            " ".join(self.interaction_guidance)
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
    
    def absorb(self, other: IntelligenceEntity, llm_guidance: Optional[Dict[str, Any]] = None) -> 'CrystalEntity':
        """
        Absorb another crystal, merging evidence and metadata.
        
        Strategy:
        - Keep higher confidence crystal as base
        - Merge shard IDs
        - Boost confidence based on agreement
        - Update description if LLM provides guidance
        """
        if not isinstance(other, CrystalEntity):
            raise TypeError(f"Can only absorb CrystalEntity, got {type(other)}")
        
        # Use LLM guidance if provided
        if llm_guidance:
            if 'consolidated_name' in llm_guidance:
                self.name = llm_guidance['consolidated_name']
            if 'consolidated_description' in llm_guidance:
                self.description = llm_guidance['consolidated_description']
        
        # Merge shards (unique)
        self.shard_ids = list(set(self.shard_ids + other.shard_ids))
        
        # Merge source IDs
        self.source_ids = list(set(self.source_ids + other.source_ids))
        self.source_count = len(self.source_ids)
        
        # Boost confidence (evidence of agreement)
        confidence_boost = min(0.1, other.confidence * 0.3)
        self.confidence = min(1.0, self.confidence + confidence_boost)
        
        # Update observation count
        self.observation_count += other.observation_count or 1
        
        # Update evidence strength based on observation count
        if self.observation_count >= 10:
            self.evidence_strength = "strong"
        elif self.observation_count >= 5:
            self.evidence_strength = "moderate"
        
        # Merge behavioral implications (unique)
        self.behavioral_implications = list(set(self.behavioral_implications + other.behavioral_implications))[:10]
        
        # Merge interaction guidance (unique)
        self.interaction_guidance = list(set(self.interaction_guidance + other.interaction_guidance))[:10]
        
        # Update timestamp
        self.updated_at = time.time()
        
        logger.info(
            f"[CRYSTAL ABSORB] '{self.name}' absorbed '{other.name}' "
            f"(confidence {self.confidence:.2f}, shards {len(self.shard_ids)}, obs {self.observation_count})"
        )
        
        return self
    
    def _float_to_confidence_string(self, confidence: float) -> str:
        """Convert float confidence to string for Convex schema compatibility."""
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
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert crystal to dict for Convex storage."""
        # Convert float confidence to string for Convex schema compatibility
        confidence_str = self._float_to_confidence_string(self.confidence)
        
        return {
            "crystal_id": self.entity_id,
            "userId": self.user_id,
            "name": self.name,
            "description": self.description,
            "crystal_type": self.crystal_type,
            "dimension": self.dimension,
            "core_insight": self.core_insight,
            "behavioral_implications": self.behavioral_implications,
            "interaction_guidance": self.interaction_guidance,
            "confidence_score": confidence_str,
            "evidence_strength": self.evidence_strength,
            "lifecycle_stage": self.lifecycle_stage.value if hasattr(self.lifecycle_stage, 'value') else self.lifecycle_stage,
            "shardIds": self.shard_ids,
            "observation_count": self.observation_count,
            "createdAt": self.created_at,
            "updatedAt": self.updated_at,
        }
    
    def can_evolve_to_ghost(self) -> bool:
        """Crystals skip ghost state - they go directly to transcendent."""
        return False
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'CrystalEntity':
        """Create CrystalEntity from Convex data dict."""
        
        # Handle confidence conversion from string to float
        confidence_raw = data.get("confidence_score", data.get("confidence", 0.5))
        if isinstance(confidence_raw, str):
            # Convert string confidence to float
            confidence_map = {
                "low": 0.3,
                "medium": 0.6,
                "high": 0.8,
                "very_high": 0.9
            }
            confidence = confidence_map.get(confidence_raw.lower(), 0.5)
        else:
            confidence = float(confidence_raw) if confidence_raw is not None else 0.5
        
        return cls(
            entity_id=data.get("crystal_id", data.get("_id", "")),
            user_id=data.get("userId", data.get("user_id", "")),
            name=data.get("name", ""),
            description=data.get("description", ""),
            crystal_type=data.get("crystal_type", "stable_trait"),
            dimension=data.get("dimension", "unknown"),
            core_insight=data.get("core_insight", ""),
            behavioral_implications=data.get("behavioral_implications", []),
            interaction_guidance=data.get("interaction_guidance", []),
            confidence=confidence,
            lifecycle_stage=data.get("lifecycle_stage", LifecycleStage.embryo),
            evidence_strength=data.get("evidence_strength", "weak"),
            shard_ids=data.get("shardIds", data.get("shard_ids", [])),
            observation_count=data.get("observation_count", 0),
            source_ids=data.get("source_ids", []),
            source_count=data.get("source_count", 0),
            created_at=data.get("createdAt", data.get("created_at", time.time())),
            updated_at=data.get("updatedAt", data.get("updated_at", time.time())),
            convex_id=data.get("_id"),
        )

