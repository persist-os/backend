"""
Crystal Models - Psychological Species (Consciousness/Wisdom-Oriented)

Crystals represent the "Who You Are" species - consolidated psychological patterns
that evolve into crystal organisms (consciousness, emotional patterns, wisdom).

This is the parallel species to Stardust:
- Crystals: "Who You Are" (consciousness, emotional patterns, wisdom)
- Stardust: "What You Do" (projects, tasks, skills, concrete goals)

Both species:
- Born from shards flowing through the crystal dam
- Evolve through lifecycle stages
- Form symbiotic relationships
- Contribute to complete user understanding
"""

from pydantic import BaseModel, Field, field_validator, ConfigDict
from typing import List, Optional, Dict, Any
from enum import Enum
import time
import logging
from datetime import datetime
from app.agents.persona_crystallization.entities.base import IntelligenceEntity

logger = logging.getLogger(__name__)


# =========================================================================
# 🌟 CRYSTAL ENUMS (STRUCTURAL FIELDS)
# =========================================================================

class SourceType(str, Enum):
    """Source types for crystal shards"""
    conversation = "conversation"
    note = "note"
    document = "document"
    behavior_observation = "behavior_observation"


class ExtractionMethod(str, Enum):
    """Methods for extracting crystal shards"""
    direct_quote = "direct_quote"
    behavioral_inference = "behavioral_inference"
    pattern_synthesis = "pattern_synthesis"


class ConfidenceLevel(str, Enum):
    """Confidence levels for crystal analysis"""
    low = "low"
    medium = "medium"
    high = "high"


class LinguisticIntensity(str, Enum):
    """Linguistic intensity levels"""
    weak = "weak"
    moderate = "moderate"
    strong = "strong"


class EmotionalWeight(str, Enum):
    """Emotional weight levels"""
    neutral = "neutral"
    mild = "mild"
    strong = "strong"


class Specificity(str, Enum):
    """Specificity levels for observations"""
    vague = "vague"
    specific = "specific"
    very_specific = "very_specific"


class RecencyWeight(str, Enum):
    """Recency weight for temporal relevance"""
    recent = "recent"
    moderate = "moderate"
    old = "old"


class LifecycleStage(str, Enum):
    """Crystal lifecycle stages - structural field (kept as enum)"""
    embryo = "embryo"
    juvenile = "juvenile"
    mature = "mature"
    elder = "elder"


class CrystalType(str, Enum):
    """Types of crystal patterns"""
    stable_trait = "stable_trait"
    behavioral_pattern = "behavioral_pattern"
    preference_cluster = "preference_cluster"
    value_system = "value_system"
    contextual_adaptation = "contextual_adaptation"
    growth_trajectory = "growth_trajectory"
    contradiction_resolution = "contradiction_resolution"
    # 🌟 Note: project_seed removed - stardust is now a separate parallel species




# =========================================================================
# 🌟 FLEXIBLE LLM-GENERATED FIELDS (NO HARDCODED ENUMS)
# =========================================================================
# These are removed as enums to allow flexible LLM-generated values
# - CrystalConfidenceScore: Now Optional[str] (was enum)
# - EvidenceStrength: Now Optional[str] (was enum)  
# - ConsistencyRating: Now Optional[str] (was enum)
# - StabilityTrend: Now Optional[str] (was enum)
# - ReviewPriority: Now Optional[str] (was enum)
#
# Rationale: LLM outputs should not be constrained to predetermined categories.
# The frontend already uses flexible strings - backend must match.

# =========================================================================
# 🌟 NESTED MODELS
# =========================================================================



# =========================================================================
# 🌟 CRYSTAL MAIN MODEL (IntelligenceEntity Implementation)
# =========================================================================

class Crystal(IntelligenceEntity):
    """
    Crystal domain model that implements the IntelligenceEntity interface.
    
    Represents a consolidated pattern/insight about a user formed from multiple shards.
    Maps exactly to the crystals table in Convex schema.
    
    Extends IntelligenceEntity - no need for separate CrystalEntity wrapper.
    """
    
    model_config = ConfigDict(
        populate_by_name=True,
        use_enum_values=True,
        validate_assignment=True,
        extra="allow"  # Allow additional fields not defined in the model
    )
    
    # === CORE IDENTIFICATION (inherited from IntelligenceEntity) ===
    # entity_id: str - maps to crystal_id
    # entity_type: str - always "crystal"
    # user_id: str
    # name: str
    # description: str
    # confidence: float
    # lifecycle_stage: LifecycleStage
    # evidence_strength: str
    # source_ids: List[str]
    # source_count: int
    # created_at: float
    # updated_at: float
    # convex_id: Optional[str]
    
    crystal_id: str = Field(default="", description="Unique identifier (alias for entity_id)")
    
    # === REQUIRED METADATA ===
    created_at: float = Field(default_factory=lambda: time.time(), alias="createdAt", description="Creation timestamp")
    updated_at: float = Field(default_factory=lambda: time.time(), alias="updatedAt", description="Update timestamp")
    
    # === CRYSTAL DEFINITION ===
    name: str = Field(default="", description="Crystal name like 'Morning Productivity Pattern'")
    crystal_type: Optional[str] = Field(default="behavioral_pattern", description="Type of crystal/pattern this represents")
    dimension: str = Field(default="", description="Primary identity dimension")
    secondary_dimensions: Optional[List[str]] = Field(default_factory=list, description="Other dimensions this crystal touches")
    
    # === PROJECT & WIDGET CONTEXT ===
    project_id: Optional[str] = Field(None, alias="projectId", description="Optional: Project this crystal belongs to")
    widget_id: Optional[str] = Field(None, alias="widgetId", description="Optional: Widget this crystal originated from")
    
    # === CONSOLIDATED INSIGHT ===
    description: Optional[str] = Field(default="", description="Comprehensive description of the pattern")
    core_insight: Optional[str] = Field(default="", description="The key understanding in one sentence")
    detailed_analysis: Optional[str] = Field(default="", description="Deep dive into what this means")
    
    # === SUPPORTING EVIDENCE ===
    shardIds: Optional[List[str]] = Field(default_factory=list, description="All supporting shard IDs")
    supporting_quotes: Optional[List[str]] = Field(default_factory=list, description="Supporting evidence quotes")
    
    # === CONFIDENCE & RELIABILITY (FLEXIBLE LLM-GENERATED STRINGS) ===
    confidence_score: Optional[str] = Field(default=None, description="LLM-generated confidence (flexible string)")
    evidence_strength: Optional[str] = Field(default=None, description="LLM-generated evidence strength (flexible string)")
    consistency_rating: Optional[str] = Field(default=None, description="LLM-generated consistency rating (flexible string)")
    observation_count: Optional[float] = Field(default=0.0, description="Number of times we've observed this pattern")
    time_span_days: Optional[float] = Field(default=0.0, description="How long we've been observing this pattern")
    
    # === LIFECYCLE MANAGEMENT (NEW - PARALLEL TO STARDUST) ===
    lifecycle_stage: Optional[LifecycleStage] = Field(None, alias="lifecycleStage", description="Lifecycle stage (embryo|juvenile|mature|elder)")
    health: Optional[float] = Field(None, description="Organism health (0-1)")
    energy: Optional[float] = Field(None, description="Energy level for natural selection (0-1)")
    
    # === PATTERN METADATA ===
    tags: Optional[List[str]] = Field(default_factory=list, description="Semantic tags for retrieval")
    behavioral_implications: Optional[List[str]] = Field(default_factory=list, description="What this suggests they might do")
    interaction_guidance: Optional[List[str]] = Field(default_factory=list, description="How AI should adapt based on this")
    
    # === CONTRADICTIONS & NUANCE ===
    contradicting_shards: Optional[List[str]] = Field(default_factory=list, description="Shard IDs that contradict this pattern")
    contradiction_analysis: Optional[str] = Field(default="", description="How contradictions are resolved/understood")
    
    # === STABILITY TRACKING ===
    stability_trend: Optional[str] = Field(default=None, description="LLM-generated stability trend (flexible string)")
    
    # === CROSS-CRYSTAL RELATIONSHIPS ===
    related_crystals: Optional[List[str]] = Field(default_factory=list, description="Other crystal IDs this connects to")
    conflicting_crystals: Optional[List[str]] = Field(default_factory=list, description="Crystal IDs that contradict this one")
    
    # === UTILIZATION METADATA ===
    usage_count: Optional[float] = Field(default=0.0, description="How many times this crystal has been used")
    usage_frequency: Optional[float] = Field(default=0.0, description="How often this crystal is referenced")
    last_used: Optional[float] = Field(default=None, description="Unix timestamp when this was last used for AI decisions")
    next_review_due: Optional[float] = Field(default=None, description="Review due in 30 days")
    review_priority: Optional[str] = Field(default=None, description="LLM-generated review priority (flexible string)")
    
    # === ARCHIVAL FIELDS (FOR CAPACITY MANAGEMENT) ===
    archived: Optional[bool] = Field(default=None, description="Whether this crystal has been archived")
    archived_at: Optional[float] = Field(default=None, description="Unix timestamp when this crystal was archived")
   
    @field_validator('core_insight')
    @classmethod
    def validate_core_insight(cls, v):
        """Flexible validation for core insight"""
        if v is None or v == "":
            return v  # Allow empty/None values
        # Just strip whitespace - no length requirements
        return v.strip() if isinstance(v, str) else str(v)
    
    def __init__(self, **data):
        """Initialize Crystal with entity_type set to 'crystal'."""
        # Map crystal_id to entity_id if provided
        if 'crystal_id' in data and 'entity_id' not in data:
            data['entity_id'] = data['crystal_id']
        elif 'entity_id' in data and 'crystal_id' not in data:
            data['crystal_id'] = data['entity_id']
        
        # Set entity_type for IntelligenceEntity
        data['entity_type'] = 'crystal'
        
        super().__init__(**data)
    
    # =========================================================================
    # IntelligenceEntity Interface Implementation
    # =========================================================================
    
    def extract_keywords(self) -> List[str]:
        """Extract keywords from crystal for consolidation matching."""
        from app.agents.persona_crystallization.crystal_intelligence.crystal_helpers import extract_crystal_keywords
        return extract_crystal_keywords(self)
    
    def absorb(self, other: IntelligenceEntity, llm_guidance: Optional[Dict[str, Any]] = None) -> 'Crystal':
        """
        Absorb another crystal, merging evidence and metadata.
        
        Strategy:
        - Keep higher confidence crystal as base
        - Merge shard IDs
        - Boost confidence based on agreement
        - Update description if LLM provides guidance
        """
        if not isinstance(other, Crystal):
            raise TypeError(f"Can only absorb Crystal, got {type(other)}")
        
        from app.agents.persona_crystallization.crystal_intelligence.crystal_helpers import merge_crystal_evidence
        return merge_crystal_evidence(self, other, llm_guidance)
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert crystal to dict for Convex storage."""
        from app.agents.persona_crystallization.crystal_intelligence.crystal_helpers import crystal_to_dict
        return crystal_to_dict(self)
    
    def can_evolve_to_ghost(self) -> bool:
        """Crystals skip ghost state - they go directly to mature/transcendent."""
        return False
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'Crystal':
        """Create Crystal from Convex data dict."""
        from app.agents.persona_crystallization.crystal_intelligence.crystal_helpers import create_crystal_from_dict
        return create_crystal_from_dict(data)


# =========================================================================
# 🌟 REQUEST/RESPONSE MODELS
# =========================================================================

class CrystalShardCreate(BaseModel):
    """Request model for creating a new crystal shard"""
    userId: str = Field(..., alias="user_id")
    source: str
    sourceIds: List[str] = Field(default_factory=list, alias="source_ids")
    source_type: SourceType
    extraction_method: ExtractionMethod
    dimension: str
    exact_quote: str
    what_it_reveals: str
    situation_context: str
    why_significant: str
    confidence_level: ConfidenceLevel
    linguistic_intensity: LinguisticIntensity
    emotional_weight: EmotionalWeight
    specificity: Specificity
    connects_to: List[str] = Field(default_factory=list)
    contradicts: List[str] = Field(default_factory=list)
    reinforces: List[str] = Field(default_factory=list)
    temporal_context: str
    recency_weight: RecencyWeight
    
    model_config = ConfigDict(
        use_enum_values=True,
        populate_by_name=True
    )


class CrystalCreate(BaseModel):
    """Request model for creating a new crystal"""
    userId: str = Field(..., alias="user_id")
    name: str
    crystal_type: CrystalType
    dimension: str
    secondary_dimensions: List[str] = Field(default_factory=list)
    description: str
    core_insight: str
    detailed_analysis: str
    shardIds: List[str] = Field(default_factory=list, alias="shard_ids")
    supporting_quotes: List[str] = Field(default_factory=list)
    confidence_score: Optional[str] = None  # Flexible LLM-generated string
    evidence_strength: Optional[str] = None  # Flexible LLM-generated string
    consistency_rating: Optional[str] = None  # Flexible LLM-generated string
    tags: List[str] = Field(default_factory=list)
    behavioral_implications: List[str] = Field(default_factory=list)
    interaction_guidance: List[str] = Field(default_factory=list)
    contradiction_analysis: str = Field(default="")
    stability_trend: Optional[str] = None  # Flexible LLM-generated string
    related_crystals: List[str] = Field(default_factory=list)
    conflicting_crystals: List[str] = Field(default_factory=list)
    review_priority: Optional[str] = None  # Flexible LLM-generated string
    
    model_config = ConfigDict(
        use_enum_values=True,
        populate_by_name=True
    )

class CrystalUpdate(BaseModel):
    """Request model for updating an existing crystal"""
    name: Optional[str] = None
    crystal_type: Optional[CrystalType] = None
    secondary_dimensions: Optional[List[str]] = None
    description: Optional[str] = None
    core_insight: Optional[str] = None
    detailed_analysis: Optional[str] = None
    shard_ids: Optional[List[str]] = None
    supporting_quotes: Optional[List[str]] = None
    confidence_score: Optional[str] = None  # Flexible LLM-generated string
    evidence_strength: Optional[str] = None  # Flexible LLM-generated string
    consistency_rating: Optional[str] = None  # Flexible LLM-generated string
    tags: Optional[List[str]] = None
    behavioral_implications: Optional[List[str]] = None
    interaction_guidance: Optional[List[str]] = None
    contradiction_analysis: Optional[str] = None
    stability_trend: Optional[str] = None  # Flexible LLM-generated string
    related_crystals: Optional[List[str]] = None
    conflicting_crystals: Optional[List[str]] = None
    review_priority: Optional[str] = None  # Flexible LLM-generated string
    lifecycle_stage: Optional[LifecycleStage] = None  # Lifecycle evolution
    health: Optional[float] = None  # Health update (0-1)
    energy: Optional[float] = None  # Energy update (0-1)
    
    model_config = ConfigDict(use_enum_values=True)


# =========================================================================
# 🌟 AI-GENERATED MODELS
# =========================================================================

class CrystalFormationAI(BaseModel):
    """
    AI-generated crystal formation from shards.
    
    Represents a consolidated pattern/insight formed from multiple shards.
    """
    
    model_config = ConfigDict(use_enum_values=True)
    
    # === CORE IDENTITY ===
    title: str = Field(..., description="Crystal name like 'Morning Productivity Pattern'")
    description: str = Field(..., description="What this crystal represents")
    dimensions: List[str] = Field(..., description="Core dimensions this crystal spans")
    
    # === FORMATION METADATA ===
    shard_ids: List[str] = Field(..., description="Shard IDs that formed this crystal")
    confidence: float = Field(..., description="Formation confidence (0.0-1.0)")
    formation_reason: str = Field(..., description="Why these shards formed together")
    
    # === QUALITY INDICATORS ===
    coherence_score: float = Field(default=0.8, description="How coherent the pattern is (0.0-1.0)")
    evidence_strength: str = Field(default="strong", description="Evidence quality: weak|moderate|strong")
    specificity: str = Field(default="specific", description="Pattern specificity: vague|specific|very_specific")


class CrystalResponseAI(BaseModel):
    """Response model for crystal formation from shards."""
    
    crystals: List[CrystalFormationAI] = Field(..., description="List of formed crystals")
    
    model_config = ConfigDict(use_enum_values=True)
