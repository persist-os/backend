"""
Stardust Entity - Intelligence entity implementation for project potentials

Stardust represents "What You Do" - concrete project/task opportunities.
Created during detection, stardust tracks project patterns and consolidates evidence over time.
"""

import logging
import time
from typing import List, Dict, Any, Optional
from .base import IntelligenceEntity, LifecycleStage
from app.models.stardust_models import Stardust, StardustCreate

logger = logging.getLogger(__name__)


class StardustEntity(IntelligenceEntity):
    """
    Stardust implementation of IntelligenceEntity.
    
    Stardust are detected from shards and consolidate together like dust balls.
    When mature enough, they evolve to ghost state for user review before project creation.
    """
    
    # Stardust-specific fields
    keywords: List[str] = []
    dimension: str = "unknown"
    suggested_project_name: str = ""
    suggested_project_description: str = ""
    suggested_domain: str = "unknown"
    suggested_complexity: int = 5
    suggested_time_horizon: str = "project"
    shard_count: int = 0  # Number of shards that contributed to this stardust
    related_note_ids: List[str] = []
    related_conversation_ids: List[str] = []
    promoted: bool = False
    promoted_project_id: Optional[str] = None
    
    def __init__(self, **data):
        # Set entity_type for parent class
        data['entity_type'] = 'stardust'
        super().__init__(**data)
    
    def extract_keywords(self) -> List[str]:
        """Extract keywords from stardust for consolidation matching."""
        # Stardust already has explicit keywords list
        return [k.lower() for k in self.keywords]
    
    def absorb(self, other: IntelligenceEntity, llm_guidance: Optional[Dict[str, Any]] = None) -> 'StardustEntity':
        """
        Absorb another stardust, merging evidence like dust balls.
        
        Strategy:
        - Keep higher confidence stardust as base
        - Merge keywords (unique, top 15)
        - Boost confidence based on agreement
        - Update name/description if LLM provides guidance
        """
        if not isinstance(other, StardustEntity):
            raise TypeError(f"Can only absorb StardustEntity, got {type(other)}")
        
        # Use LLM guidance if provided
        if llm_guidance:
            if 'consolidated_name' in llm_guidance:
                self.name = llm_guidance['consolidated_name']
                self.suggested_project_name = llm_guidance['consolidated_name']
            if 'consolidated_description' in llm_guidance:
                self.description = llm_guidance['consolidated_description']
                self.suggested_project_description = llm_guidance['consolidated_description']
        
        # Merge keywords (unique, cap at 15)
        self.keywords = list(dict.fromkeys(self.keywords + other.keywords))[:15]
        
        # Merge source IDs
        self.source_ids = list(set(self.source_ids + other.source_ids))
        self.source_count = len(self.source_ids)
        
        # Merge related notes/conversations
        self.related_note_ids = list(set(self.related_note_ids + other.related_note_ids))
        self.related_conversation_ids = list(set(self.related_conversation_ids + other.related_conversation_ids))
        
        # Boost confidence (evidence of agreement)
        confidence_boost = min(0.1, other.confidence * 0.3)
        self.confidence = min(1.0, self.confidence + confidence_boost)
        
        # Update shard count
        self.shard_count += other.shard_count or 1
        
        # Update evidence strength based on shard count
        if self.shard_count >= 7:
            self.evidence_strength = "strong"
        elif self.shard_count >= 4:
            self.evidence_strength = "moderate"
        
        # Update timestamp
        self.updated_at = time.time()
        
        logger.info(
            f"[STARDUST ABSORB] '{self.name}' absorbed '{other.name}' "
            f"(confidence {self.confidence:.2f}, shards {self.shard_count}, evidence {self.evidence_strength})"
        )
        
        return self
    
    def to_stardust_create(self) -> StardustCreate:
        """Convert StardustEntity to StardustCreate model."""
        return StardustCreate(
            user_id=self.user_id,
            stardust_id=None,  # Will be set by Convex after creation
            name=self.name,
            description=self.description,
            confidence=self.confidence,
            source_shard_ids=self.source_ids,
            keywords=self.keywords,
            dimension=self.dimension,
            suggested_project_name=self.suggested_project_name,
            suggested_project_description=self.suggested_project_description,
            suggested_domain=self.suggested_domain,
            suggested_complexity=self.suggested_complexity,
            suggested_time_horizon=self.suggested_time_horizon,
            related_note_ids=self.related_note_ids,
            related_conversation_ids=self.related_conversation_ids,
            shard_count=self.shard_count,
            evidence_strength=self.evidence_strength,
            lifecycle_stage=self.lifecycle_stage,
            health=getattr(self, 'health', None),
            energy=getattr(self, 'energy', None),
            detection_method=getattr(self, 'detection_method', None),
            detected_at=getattr(self, 'detected_at', None),
            related_crystal_ids=getattr(self, 'related_crystal_ids', []),
            symbiotic_pairs=getattr(self, 'symbiotic_pairs', [])
        )
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert stardust to dict for Convex storage."""
        return {
            "stardust_id": self.entity_id,
            "userId": self.user_id,
            "name": self.name,
            "description": self.description,
            "keywords": self.keywords,
            "dimension": self.dimension,
            "confidence": self.confidence,
            "evidence_strength": self.evidence_strength,
            "lifecycleStage": self.lifecycle_stage.value if hasattr(self.lifecycle_stage, 'value') else self.lifecycle_stage,
            "suggested_project_name": self.suggested_project_name,
            "suggested_project_description": self.suggested_project_description,
            "suggested_domain": self.suggested_domain,
            "suggested_complexity": self.suggested_complexity,
            "suggested_time_horizon": self.suggested_time_horizon,
            "shard_count": self.shard_count,
            "source_shard_ids": [],  # Will be populated if needed
            "related_note_ids": self.related_note_ids,
            "related_conversation_ids": self.related_conversation_ids,
            "promoted": self.promoted,
            "promoted_to_project_id": self.promoted_project_id,
            "detected_at": self.created_at,
            "createdAt": self.created_at,
            "updatedAt": self.updated_at,
        }
    
    def can_evolve_to_ghost(self) -> bool:
        """
        Stardust can evolve to ghost state when mature with high confidence.
        
        Ghost state = ready for user review before project creation.
        """
        return (
            self.lifecycle_stage == LifecycleStage.mature and
            self.confidence >= 0.8 and
            self.evidence_strength in ["moderate", "strong"]
        )
    
    @classmethod
    def from_stardust_create(cls, stardust_create: StardustCreate) -> 'StardustEntity':
        """Create StardustEntity from StardustCreate model."""
        return cls(
            entity_id=stardust_create.stardust_id or f"temp_{int(time.time())}",  # Use temp ID if None
            user_id=stardust_create.user_id,
            name=stardust_create.name,
            description=stardust_create.description,
            keywords=stardust_create.keywords,
            dimension=stardust_create.dimension,
            confidence=stardust_create.confidence,
            lifecycle_stage=LifecycleStage.embryo,  # Default for new stardust
            evidence_strength=stardust_create.evidence_strength,
            suggested_project_name=stardust_create.suggested_project_name,
            suggested_project_description=stardust_create.suggested_project_description,
            suggested_domain=stardust_create.suggested_domain,
            suggested_complexity=stardust_create.suggested_complexity,
            suggested_time_horizon=stardust_create.suggested_time_horizon,
            shard_count=stardust_create.shard_count,
            related_note_ids=stardust_create.related_note_ids,
            related_conversation_ids=stardust_create.related_conversation_ids,
            source_ids=stardust_create.source_shard_ids,
            source_count=len(stardust_create.source_shard_ids),
            created_at=time.time(),
            updated_at=time.time()
        )
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'StardustEntity':
        """Create StardustEntity from Convex data dict."""
        return cls(
            entity_id=data.get("stardustId", data.get("_id", "")),
            user_id=data.get("userId", data.get("user_id", "")),
            name=data.get("name", ""),
            description=data.get("description", ""),
            keywords=data.get("keywords", []),
            dimension=data.get("dimension", "unknown"),
            confidence=data.get("confidence", 0.5),
            lifecycle_stage=data.get("lifecycleStage", data.get("lifecycle_stage", LifecycleStage.embryo)),
            evidence_strength=data.get("evidenceStrength", data.get("evidence_strength", "weak")),
            suggested_project_name=data.get("suggestedProjectName", data.get("name", "")),
            suggested_project_description=data.get("suggestedProjectDescription", data.get("description", "")),
            suggested_domain=data.get("suggestedDomain", "unknown"),
            suggested_complexity=data.get("suggestedComplexity", 5),
            suggested_time_horizon=data.get("suggestedTimeHorizon", "project"),
            shard_count=data.get("shardCount", 0),
            related_note_ids=data.get("relatedNoteIds", []),
            related_conversation_ids=data.get("relatedConversationIds", []),
            promoted=data.get("promoted", False),
            promoted_project_id=data.get("promotedProjectId"),
            source_ids=data.get("source_ids", []),
            source_count=data.get("source_count", 0),
            created_at=data.get("detectedAt", data.get("createdAt", data.get("created_at", time.time()))),
            updated_at=data.get("updatedAt", data.get("updated_at", time.time())),
            convex_id=data.get("_id"),
        )

