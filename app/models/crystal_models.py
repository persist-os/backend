from pydantic import BaseModel, Field
from typing import List, Union, Literal, Optional
from datetime import datetime
from enum import Enum


# === ENUMS FOR TYPE SAFETY ===

class SourceType(str, Enum):
    conversation = "conversation"
    note = "note"
    document = "document"
    behavior_observation = "behavior_observation"


class ExtractionMethod(str, Enum):
    direct_quote = "direct_quote"
    behavioral_inference = "behavioral_inference"
    pattern_synthesis = "pattern_synthesis"


class ConfidenceLevel(str, Enum):
    low = "low"
    medium = "medium"
    high = "high"


class LinguisticIntensity(str, Enum):
    weak = "weak"
    moderate = "moderate"
    strong = "strong"


class EmotionalWeight(str, Enum):
    neutral = "neutral"
    mild = "mild"
    strong = "strong"


class Specificity(str, Enum):
    vague = "vague"
    specific = "specific"
    very_specific = "very_specific"


class RecencyWeight(str, Enum):
    recent = "recent"
    moderate = "moderate"
    old = "old"


class CrystalType(str, Enum):
    stable_trait = "stable_trait"
    behavioral_pattern = "behavioral_pattern"
    preference_cluster = "preference_cluster"
    value_system = "value_system"
    contextual_adaptation = "contextual_adaptation"
    growth_trajectory = "growth_trajectory"
    contradiction_resolution = "contradiction_resolution"


class CrystalConfidenceScore(str, Enum):
    developing = "developing"
    moderate = "moderate"
    high = "high"
    very_high = "very_high"


class EvidenceStrength(str, Enum):
    weak = "weak"
    moderate = "moderate"
    strong = "strong"
    overwhelming = "overwhelming"


class ConsistencyRating(str, Enum):
    inconsistent = "inconsistent"
    mostly_consistent = "mostly_consistent"
    very_consistent = "very_consistent"


class ChangeType(str, Enum):
    strengthened = "strengthened"
    weakened = "weakened"
    refined = "refined"
    contradicted = "contradicted"


class StabilityTrend(str, Enum):
    strengthening = "strengthening"
    stable = "stable"
    weakening = "weakening"
    evolving = "evolving"


class ReviewPriority(str, Enum):
    low = "low"
    medium = "medium"
    high = "high"


# === CRYSTAL SHARDS MODEL ===

class CrystalShard(BaseModel):
    """
    Represents a single observation/insight shard that contributes to crystal formation.
    Maps exactly to the crystal_shards table in Convex schema.
    """
    
    # === CORE IDENTIFICATION ===
    userId: str = Field(..., description="User identifier")
    shard_id: str = Field(..., description="Unique identifier for referencing")
    
    # === SOURCE METADATA ===
    source: str = Field(..., description="Source identifier like 'conversation_2024_01_15' or 'note_daily_review'")
    sourceIds: List[str] = Field(default_factory=list, description="Multiple sources that contributed to this shard")
    source_type: SourceType = Field(..., description="Type of source this shard came from")
    extraction_timestamp: float = Field(..., description="Unix timestamp when this shard was extracted")
    extraction_method: ExtractionMethod = Field(..., description="Method used to extract this insight")
    
    # === CORE REVELATION ===
    dimension: str = Field(..., description="Identity dimension this touches")
    exact_quote: str = Field(..., description="Their precise words")
    what_it_reveals: str = Field(..., description="Qualitative interpretation")
    situation_context: str = Field(..., description="What was happening")
    why_significant: str = Field(..., description="Why this matters")
    
    # === QUALITY INDICATORS ===
    confidence_level: ConfidenceLevel = Field(..., description="Confidence in this observation")
    linguistic_intensity: LinguisticIntensity = Field(..., description="Language strength: 'might' vs 'always' vs 'absolutely'")
    emotional_weight: EmotionalWeight = Field(..., description="How much they seem to care")
    specificity: Specificity = Field(..., description="How detailed/concrete the observation is")
    
    # === PATTERN CONNECTIONS ===
    connects_to: List[str] = Field(default_factory=list, description="Tags for connecting to other shards")
    contradicts: List[str] = Field(default_factory=list, description="Shard IDs that conflict")
    reinforces: List[str] = Field(default_factory=list, description="Shard IDs that support this")
    
    # === TEMPORAL DATA ===
    temporal_context: str = Field(..., description="When this applies: 'during stressful periods', 'when working on creative projects'")
    recency_weight: RecencyWeight = Field(..., description="How recent/relevant this observation is")
    
    # === METADATA ===
    createdAt: float = Field(..., description="Unix timestamp when created")
    updatedAt: float = Field(..., description="Unix timestamp when last updated")
    last_referenced: float = Field(..., description="When this shard was last used in crystal formation")
    reference_count: int = Field(default=0, description="How many crystals reference this shard")

    class Config:
        use_enum_values = True
        json_encoders = {
            datetime: lambda v: v.timestamp()
        }


# === EVOLUTION HISTORY NESTED MODEL ===

class EvolutionHistory(BaseModel):
    """
    Represents a single evolution event in a crystal's history.
    Maps to the evolution_history array items in the crystals table.
    """
    timestamp: float = Field(..., description="Unix timestamp when this evolution occurred")
    change_type: ChangeType = Field(..., description="Type of change that occurred")
    description: str = Field(..., description="Description of what changed")
    triggering_shard_id: str = Field(..., description="ID of the shard that triggered this evolution")

    class Config:
        use_enum_values = True


# === CRYSTALS MODEL ===

class Crystal(BaseModel):
    """
    Represents a consolidated pattern/insight about a user formed from multiple shards.
    Maps exactly to the crystals table in Convex schema.
    """
    
    # === CORE IDENTIFICATION ===
    userId: str = Field(..., description="User identifier")
    crystal_id: str = Field(..., description="Unique identifier")
    
    # === CRYSTAL DEFINITION ===
    name: str = Field(..., description="Crystal name like 'Morning Productivity Pattern' or 'Direct Communication Preference'")
    crystal_type: CrystalType = Field(..., description="Type of crystal/pattern this represents")
    
    dimension: str = Field(..., description="Primary identity dimension")
    secondary_dimensions: List[str] = Field(default_factory=list, description="Other dimensions this crystal touches")
    
    # === CONSOLIDATED INSIGHT ===
    description: str = Field(..., description="Comprehensive description of the pattern")
    core_insight: str = Field(..., description="The key understanding in one sentence")
    detailed_analysis: str = Field(..., description="Deep dive into what this means")
    
    # === SUPPORTING EVIDENCE ===
    shardIds: List[str] = Field(default_factory=list, description="All supporting shard IDs")
    supporting_quotes: List[str] = Field(default_factory=list, description="Supporting evidence quotes")
    
    # === CONFIDENCE & RELIABILITY ===
    confidence_score: CrystalConfidenceScore = Field(..., description="Overall confidence in this crystal")
    evidence_strength: EvidenceStrength = Field(..., description="Strength of supporting evidence")
    consistency_rating: ConsistencyRating = Field(..., description="How consistent the pattern is")
    observation_count: int = Field(default=0, description="Number of times we've observed this pattern")
    time_span_days: int = Field(default=0, description="How long we've been observing this pattern")
    
    # === PATTERN METADATA ===
    tags: List[str] = Field(default_factory=list, description="Semantic tags for retrieval")
    behavioral_implications: List[str] = Field(default_factory=list, description="What this suggests they might do")
    interaction_guidance: List[str] = Field(default_factory=list, description="How AI should adapt based on this")
    
    # === CONTRADICTIONS & NUANCE ===
    contradicting_shards: List[str] = Field(default_factory=list, description="Shard IDs that contradict this pattern")
    contradiction_analysis: str = Field(default="", description="How contradictions are resolved/understood")
    
    # === EVOLUTION TRACKING ===
    evolution_history: List[EvolutionHistory] = Field(default_factory=list, description="History of how this crystal has evolved")
    stability_trend: StabilityTrend = Field(..., description="Current stability trend of this crystal")
    last_evolution: float = Field(..., description="Unix timestamp when this crystal last changed significantly")
    
    # === CROSS-CRYSTAL RELATIONSHIPS ===
    related_crystals: List[str] = Field(default_factory=list, description="Other crystal IDs this connects to")
    conflicting_crystals: List[str] = Field(default_factory=list, description="Crystal IDs that contradict this one")
    
    # === UTILIZATION METADATA ===
    usage_count: int = Field(default=0, description="How many times this crystal has been used")
    usage_frequency: float = Field(default=0.0, description="How often this crystal is referenced")
    last_used: float = Field(..., description="Unix timestamp when this was last used for AI decisions")
    
    # === METADATA ===
    createdAt: float = Field(..., description="Unix timestamp when created")
    updatedAt: float = Field(..., description="Unix timestamp when last updated")
    next_review_due: float = Field(..., description="Unix timestamp when this crystal should be reviewed/updated")
    review_priority: ReviewPriority = Field(..., description="Priority level for review")

    class Config:
        use_enum_values = True
        json_encoders = {
            datetime: lambda v: v.timestamp()
        }


# === REQUEST/RESPONSE MODELS ===

class CrystalShardCreate(BaseModel):
    """Request model for creating a new crystal shard"""
    userId: str
    source: str
    sourceIds: List[str] = Field(default_factory=list)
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

    class Config:
        use_enum_values = True


class CrystalCreate(BaseModel):
    """Request model for creating a new crystal"""
    userId: str
    name: str
    crystal_type: CrystalType
    dimension: str
    secondary_dimensions: List[str] = Field(default_factory=list)
    description: str
    core_insight: str
    detailed_analysis: str
    shardIds: List[str] = Field(default_factory=list)
    supporting_quotes: List[str] = Field(default_factory=list)
    confidence_score: CrystalConfidenceScore
    evidence_strength: EvidenceStrength
    consistency_rating: ConsistencyRating
    tags: List[str] = Field(default_factory=list)
    behavioral_implications: List[str] = Field(default_factory=list)
    interaction_guidance: List[str] = Field(default_factory=list)
    contradiction_analysis: str = Field(default="")
    stability_trend: StabilityTrend
    related_crystals: List[str] = Field(default_factory=list)
    conflicting_crystals: List[str] = Field(default_factory=list)
    review_priority: ReviewPriority

    class Config:
        use_enum_values = True


class CrystalShardUpdate(BaseModel):
    """Request model for updating an existing crystal shard"""
    what_it_reveals: Optional[str] = None
    situation_context: Optional[str] = None
    why_significant: Optional[str] = None
    confidence_level: Optional[ConfidenceLevel] = None
    linguistic_intensity: Optional[LinguisticIntensity] = None
    emotional_weight: Optional[EmotionalWeight] = None
    specificity: Optional[Specificity] = None
    connects_to: Optional[List[str]] = None
    contradicts: Optional[List[str]] = None
    reinforces: Optional[List[str]] = None
    temporal_context: Optional[str] = None
    recency_weight: Optional[RecencyWeight] = None

    class Config:
        use_enum_values = True


class CrystalUpdate(BaseModel):
    """Request model for updating an existing crystal"""
    name: Optional[str] = None
    crystal_type: Optional[CrystalType] = None
    secondary_dimensions: Optional[List[str]] = None
    description: Optional[str] = None
    core_insight: Optional[str] = None
    detailed_analysis: Optional[str] = None
    shardIds: Optional[List[str]] = None
    supporting_quotes: Optional[List[str]] = None
    confidence_score: Optional[CrystalConfidenceScore] = None
    evidence_strength: Optional[EvidenceStrength] = None
    consistency_rating: Optional[ConsistencyRating] = None
    tags: Optional[List[str]] = None
    behavioral_implications: Optional[List[str]] = None
    interaction_guidance: Optional[List[str]] = None
    contradiction_analysis: Optional[str] = None
    stability_trend: Optional[StabilityTrend] = None
    related_crystals: Optional[List[str]] = None
    conflicting_crystals: Optional[List[str]] = None
    review_priority: Optional[ReviewPriority] = None

    class Config:
        use_enum_values = True
