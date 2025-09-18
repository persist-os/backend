from pydantic import BaseModel, Field, validator, root_validator
from typing import List, Union, Literal, Optional, ClassVar, Dict, Any, Type
from datetime import datetime
from enum import Enum
from abc import ABC, abstractmethod
import time
from functools import partial


# === ADVANCED ENUM BASE CLASS ===

class CrystalEnum(str, Enum):
    """Enhanced enum base class with utility methods"""
    
    @classmethod
    def values(cls) -> List[str]:
        """Get all enum values as a list"""
        return [item.value for item in cls]
    
    @classmethod
    def choices(cls) -> List[tuple]:
        """Get choices as tuple pairs for forms"""
        return [(item.value, item.value.replace('_', ' ').title()) for item in cls]
    
    @classmethod
    def from_string(cls, value: str, default=None):
        """Safe enum creation from string"""
        try:
            return cls(value.lower())
        except ValueError:
            return default
    
    def is_high_intensity(self) -> bool:
        """Check if this enum represents high intensity/confidence"""
        high_values = {'high', 'very_high', 'strong', 'overwhelming', 'very_consistent', 'very_specific'}
        return self.value in high_values


# === CONSOLIDATED ENUMS WITH UTILITY METHODS ===

class IntensityLevel(CrystalEnum):
    """Unified intensity/confidence enum"""
    LOW = "low"
    MEDIUM = "medium" 
    HIGH = "high"
    VERY_HIGH = "very_high"
    
    def to_numeric(self) -> float:
        """Convert to numeric score 0-1"""
        mapping = {self.LOW: 0.25, self.MEDIUM: 0.5, self.HIGH: 0.75, self.VERY_HIGH: 1.0}
        return mapping[self]


class QualityLevel(CrystalEnum):
    """Quality/strength enum"""
    WEAK = "weak"
    MODERATE = "moderate"
    STRONG = "strong"
    OVERWHELMING = "overwhelming"


# === SPECIFIC ENUMS ===

class SourceType(CrystalEnum):
    CONVERSATION = "conversation"
    NOTE = "note"
    DOCUMENT = "document"
    BEHAVIOR_OBSERVATION = "behavior_observation"


class ExtractionMethod(CrystalEnum):
    DIRECT_QUOTE = "direct_quote"
    BEHAVIORAL_INFERENCE = "behavioral_inference"
    PATTERN_SYNTHESIS = "pattern_synthesis"


class Specificity(CrystalEnum):
    VAGUE = "vague"
    SPECIFIC = "specific"
    VERY_SPECIFIC = "very_specific"


class CrystalType(CrystalEnum):
    STABLE_TRAIT = "stable_trait"
    BEHAVIORAL_PATTERN = "behavioral_pattern"
    PREFERENCE_CLUSTER = "preference_cluster"
    VALUE_SYSTEM = "value_system"
    CONTEXTUAL_ADAPTATION = "contextual_adaptation"
    GROWTH_TRAJECTORY = "growth_trajectory"
    CONTRADICTION_RESOLUTION = "contradiction_resolution"


class ConsistencyRating(CrystalEnum):
    INCONSISTENT = "inconsistent"
    MOSTLY_CONSISTENT = "mostly_consistent"
    VERY_CONSISTENT = "very_consistent"


class ChangeType(CrystalEnum):
    STRENGTHENED = "strengthened"
    WEAKENED = "weakened"
    REFINED = "refined"
    CONTRADICTED = "contradicted"


class StabilityTrend(CrystalEnum):
    STRENGTHENING = "strengthening"
    STABLE = "stable"
    WEAKENING = "weakening"
    EVOLVING = "evolving"


# === MIXINS AND BASE CLASSES ===

class TimestampMixin(BaseModel):
    """Mixin for timestamp fields"""
    created_at: float = Field(default_factory=time.time, description="Unix timestamp when created")
    updated_at: float = Field(default_factory=time.time, description="Unix timestamp when last updated")
    
    @validator('updated_at', always=True)
    def set_updated_at(cls, v):
        """Always update timestamp on model changes"""
        return time.time()


class UserOwnedMixin(BaseModel):
    """Mixin for user-owned entities"""
    user_id: str = Field(..., description="User identifier")


class IdentifiableMixin(BaseModel):
    """Mixin for entities with IDs"""
    
    @validator('*_id')
    def validate_id_format(cls, v, field):
        """Ensure IDs are non-empty strings"""
        if not v or not isinstance(v, str) or len(v.strip()) == 0:
            raise ValueError(f"{field.name} must be a non-empty string")
        return v.strip()


class SourceMetadataMixin(BaseModel):
    """Mixin for source tracking"""
    source: str = Field(..., description="Source identifier")
    source_ids: List[str] = Field(default_factory=list, description="Multiple sources that contributed")
    source_type: SourceType = Field(..., description="Type of source")
    extraction_timestamp: float = Field(default_factory=time.time, description="Unix timestamp when extracted")
    extraction_method: ExtractionMethod = Field(..., description="Method used to extract this insight")


class QualityMetricsMixin(BaseModel):
    """Mixin for quality and confidence metrics"""
    confidence_level: IntensityLevel = Field(..., description="Confidence in this observation")
    specificity: Specificity = Field(..., description="How detailed/concrete the observation is")
    
    @property
    def quality_score(self) -> float:
        """Computed quality score from 0-1"""
        confidence_score = self.confidence_level.to_numeric()
        specificity_weights = {
            Specificity.VAGUE: 0.3,
            Specificity.SPECIFIC: 0.7, 
            Specificity.VERY_SPECIFIC: 1.0
        }
        specificity_score = specificity_weights[self.specificity]
        return (confidence_score + specificity_score) / 2


class RelationshipMixin(BaseModel):
    """Mixin for entity relationships"""
    connects_to: List[str] = Field(default_factory=list, description="Tags for connecting to other entities")
    contradicts: List[str] = Field(default_factory=list, description="Entity IDs that conflict")
    reinforces: List[str] = Field(default_factory=list, description="Entity IDs that support this")


class CrystalBaseModel(UserOwnedMixin, TimestampMixin, IdentifiableMixin):
    """Base model for all crystal-related entities"""
    
    class Config:
        use_enum_values = True
        json_encoders = {
            datetime: lambda v: v.timestamp()
        }
        allow_population_by_field_name = True
        validate_assignment = True
    
    @classmethod
    def create_factory(cls, **defaults) -> partial:
        """Create a factory function with default values"""
        return partial(cls, **defaults)
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary with enum values"""
        return self.dict(by_alias=True)
    
    @root_validator
    def validate_temporal_consistency(cls, values):
        """Ensure temporal fields are consistent"""
        created = values.get('created_at', 0)
        updated = values.get('updated_at', 0)
        if updated < created:
            values['updated_at'] = created
        return values


# === CRYSTAL SHARDS MODEL ===

class CrystalShard(CrystalBaseModel, SourceMetadataMixin, QualityMetricsMixin, RelationshipMixin):
    """
    Represents a single observation/insight shard that contributes to crystal formation.
    Maps exactly to the crystal_shards table in Convex schema.
    """
    
    # === CORE IDENTIFICATION ===
    shard_id: str = Field(..., description="Unique identifier for referencing")
    
    # === CORE REVELATION ===
    dimension: str = Field(..., description="Identity dimension this touches")
    exact_quote: str = Field(..., description="Their precise words")
    what_it_reveals: str = Field(..., description="Qualitative interpretation")
    situation_context: str = Field(..., description="What was happening")
    why_significant: str = Field(..., description="Why this matters")
    
    # === ADDITIONAL QUALITY INDICATORS ===
    linguistic_intensity: QualityLevel = Field(..., description="Language strength: 'might' vs 'always' vs 'absolutely'")
    emotional_weight: QualityLevel = Field(..., description="How much they seem to care")
    
    # === TEMPORAL DATA ===
    temporal_context: str = Field(..., description="When this applies: 'during stressful periods', 'when working on creative projects'")
    recency_weight: IntensityLevel = Field(..., description="How recent/relevant this observation is")
    
    # === USAGE METADATA ===
    last_referenced: float = Field(default_factory=time.time, description="When this shard was last used in crystal formation")
    reference_count: int = Field(default=0, description="How many crystals reference this shard")
    
    @validator('exact_quote')
    def validate_quote(cls, v):
        """Ensure quote is meaningful"""
        if not v or len(v.strip()) < 3:
            raise ValueError("Exact quote must be at least 3 characters")
        return v.strip()
    
    @property
    def relevance_score(self) -> float:
        """Calculate relevance based on recency and quality"""
        base_quality = self.quality_score
        recency_boost = self.recency_weight.to_numeric() * 0.3
        reference_boost = min(self.reference_count * 0.1, 0.3)
        return min(base_quality + recency_boost + reference_boost, 1.0)


# === EVOLUTION HISTORY NESTED MODEL ===

class EvolutionHistory(BaseModel):
    """
    Represents a single evolution event in a crystal's history.
    Maps to the evolution_history array items in the crystals table.
    """
    timestamp: float = Field(default_factory=time.time, description="Unix timestamp when this evolution occurred")
    change_type: ChangeType = Field(..., description="Type of change that occurred")
    description: str = Field(..., description="Description of what changed")
    triggering_shard_id: str = Field(..., description="ID of the shard that triggered this evolution")

    class Config:
        use_enum_values = True
    
    @classmethod
    def create(cls, change_type: ChangeType, description: str, triggering_shard_id: str) -> 'EvolutionHistory':
        """Factory method for creating evolution history entries"""
        return cls(
            change_type=change_type,
            description=description,
            triggering_shard_id=triggering_shard_id
        )


# === CRYSTALS MODEL ===

class Crystal(CrystalBaseModel, RelationshipMixin):
    """
    Represents a consolidated pattern/insight about a user formed from multiple shards.
    Maps exactly to the crystals table in Convex schema.
    """
    
    # === CORE IDENTIFICATION ===
    crystal_id: str = Field(..., description="Unique identifier")
    
    # === CRYSTAL DEFINITION ===
    name: str = Field(..., description="Crystal name like 'Morning Productivity Pattern'")
    crystal_type: CrystalType = Field(..., description="Type of crystal/pattern this represents")
    dimension: str = Field(..., description="Primary identity dimension")
    secondary_dimensions: List[str] = Field(default_factory=list, description="Other dimensions this crystal touches")
    
    # === CONSOLIDATED INSIGHT ===
    description: str = Field(..., description="Comprehensive description of the pattern")
    core_insight: str = Field(..., description="The key understanding in one sentence")
    detailed_analysis: str = Field(..., description="Deep dive into what this means")
    
    # === SUPPORTING EVIDENCE ===
    shard_ids: List[str] = Field(default_factory=list, description="All supporting shard IDs")
    supporting_quotes: List[str] = Field(default_factory=list, description="Supporting evidence quotes")
    
    # === CONFIDENCE & RELIABILITY ===
    confidence_score: IntensityLevel = Field(..., description="Overall confidence in this crystal")
    evidence_strength: QualityLevel = Field(..., description="Strength of supporting evidence")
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
    last_evolution: float = Field(default_factory=time.time, description="Unix timestamp when this crystal last changed significantly")
    
    # === CROSS-CRYSTAL RELATIONSHIPS ===
    related_crystals: List[str] = Field(default_factory=list, description="Other crystal IDs this connects to")
    conflicting_crystals: List[str] = Field(default_factory=list, description="Crystal IDs that contradict this one")
    
    # === UTILIZATION METADATA ===
    usage_count: int = Field(default=0, description="How many times this crystal has been used")
    usage_frequency: float = Field(default=0.0, description="How often this crystal is referenced")
    last_used: float = Field(default_factory=time.time, description="Unix timestamp when this was last used for AI decisions")
    next_review_due: float = Field(default_factory=lambda: time.time() + 86400 * 30, description="Review due in 30 days")
    review_priority: IntensityLevel = Field(default=IntensityLevel.MEDIUM, description="Priority level for review")
    
    @property
    def reliability_score(self) -> float:
        """Calculate overall reliability based on multiple factors"""
        confidence_weight = self.confidence_score.to_numeric() * 0.4
        evidence_weights = {
            QualityLevel.WEAK: 0.2,
            QualityLevel.MODERATE: 0.5,
            QualityLevel.STRONG: 0.8,
            QualityLevel.OVERWHELMING: 1.0
        }
        evidence_weight = evidence_weights[self.evidence_strength] * 0.3
        
        consistency_weights = {
            ConsistencyRating.INCONSISTENT: 0.1,
            ConsistencyRating.MOSTLY_CONSISTENT: 0.6,
            ConsistencyRating.VERY_CONSISTENT: 1.0
        }
        consistency_weight = consistency_weights[self.consistency_rating] * 0.3
        
        return confidence_weight + evidence_weight + consistency_weight
    
    @validator('core_insight')
    def validate_core_insight(cls, v):
        """Ensure core insight is concise but meaningful"""
        if not v or len(v.strip()) < 10:
            raise ValueError("Core insight must be at least 10 characters")
        if len(v) > 200:
            raise ValueError("Core insight should be concise (max 200 characters)")
        return v.strip()
    
    def add_evolution(self, change_type: ChangeType, description: str, triggering_shard_id: str):
        """Add an evolution event to the history"""
        evolution = EvolutionHistory.create(change_type, description, triggering_shard_id)
        self.evolution_history.append(evolution)
        self.last_evolution = evolution.timestamp
        self.updated_at = time.time()
    
    @classmethod
    def create_from_shards(cls, user_id: str, name: str, crystal_type: CrystalType, 
                          dimension: str, shards: List[CrystalShard], **kwargs) -> 'Crystal':
        """Factory method to create crystal from shards"""
        return cls(
            user_id=user_id,
            crystal_id=f"{user_id}_{int(time.time())}_{crystal_type.value}",
            name=name,
            crystal_type=crystal_type,
            dimension=dimension,
            shard_ids=[shard.shard_id for shard in shards],
            supporting_quotes=[shard.exact_quote for shard in shards[:5]],  # Limit to 5 quotes
            **kwargs
        )


# === REQUEST/RESPONSE MODELS WITH BUILDERS ===

class CreateRequestBase(BaseModel):
    """Base class for creation requests"""
    class Config:
        use_enum_values = True
        validate_assignment = True


class UpdateRequestBase(BaseModel):
    """Base class for update requests"""
    class Config:
        use_enum_values = True
        validate_assignment = True
        
    def has_updates(self) -> bool:
        """Check if any fields are set for update"""
        return any(v is not None for v in self.__dict__.values())


class CrystalShardCreate(CreateRequestBase):
    """Request model for creating a new crystal shard"""
    user_id: str
    source: str
    source_ids: List[str] = Field(default_factory=list)
    source_type: SourceType
    extraction_method: ExtractionMethod
    dimension: str
    exact_quote: str
    what_it_reveals: str
    situation_context: str
    why_significant: str
    confidence_level: IntensityLevel
    linguistic_intensity: QualityLevel
    emotional_weight: QualityLevel
    specificity: Specificity
    connects_to: List[str] = Field(default_factory=list)
    contradicts: List[str] = Field(default_factory=list)
    reinforces: List[str] = Field(default_factory=list)
    temporal_context: str
    recency_weight: IntensityLevel
    
    @classmethod
    def quick_create(cls, user_id: str, source: str, exact_quote: str, 
                    what_it_reveals: str, dimension: str = "general") -> 'CrystalShardCreate':
        """Quick factory for minimal shard creation"""
        return cls(
            user_id=user_id,
            source=source,
            source_type=SourceType.CONVERSATION,
            extraction_method=ExtractionMethod.DIRECT_QUOTE,
            dimension=dimension,
            exact_quote=exact_quote,
            what_it_reveals=what_it_reveals,
            situation_context="",
            why_significant="",
            confidence_level=IntensityLevel.MEDIUM,
            linguistic_intensity=QualityLevel.MODERATE,
            emotional_weight=QualityLevel.MODERATE,
            specificity=Specificity.SPECIFIC,
            temporal_context=""
        )


class CrystalCreate(CreateRequestBase):
    """Request model for creating a new crystal"""
    user_id: str
    name: str
    crystal_type: CrystalType
    dimension: str
    secondary_dimensions: List[str] = Field(default_factory=list)
    description: str
    core_insight: str
    detailed_analysis: str
    shard_ids: List[str] = Field(default_factory=list)
    supporting_quotes: List[str] = Field(default_factory=list)
    confidence_score: IntensityLevel
    evidence_strength: QualityLevel
    consistency_rating: ConsistencyRating
    tags: List[str] = Field(default_factory=list)
    behavioral_implications: List[str] = Field(default_factory=list)
    interaction_guidance: List[str] = Field(default_factory=list)
    contradiction_analysis: str = Field(default="")
    stability_trend: StabilityTrend
    related_crystals: List[str] = Field(default_factory=list)
    conflicting_crystals: List[str] = Field(default_factory=list)
    review_priority: IntensityLevel = Field(default=IntensityLevel.MEDIUM)


class CrystalShardUpdate(UpdateRequestBase):
    """Request model for updating an existing crystal shard"""
    what_it_reveals: Optional[str] = None
    situation_context: Optional[str] = None
    why_significant: Optional[str] = None
    confidence_level: Optional[IntensityLevel] = None
    linguistic_intensity: Optional[QualityLevel] = None
    emotional_weight: Optional[QualityLevel] = None
    specificity: Optional[Specificity] = None
    connects_to: Optional[List[str]] = None
    contradicts: Optional[List[str]] = None
    reinforces: Optional[List[str]] = None
    temporal_context: Optional[str] = None
    recency_weight: Optional[IntensityLevel] = None


class CrystalUpdate(UpdateRequestBase):
    """Request model for updating an existing crystal"""
    name: Optional[str] = None
    crystal_type: Optional[CrystalType] = None
    secondary_dimensions: Optional[List[str]] = None
    description: Optional[str] = None
    core_insight: Optional[str] = None
    detailed_analysis: Optional[str] = None
    shard_ids: Optional[List[str]] = None
    supporting_quotes: Optional[List[str]] = None
    confidence_score: Optional[IntensityLevel] = None
    evidence_strength: Optional[QualityLevel] = None
    consistency_rating: Optional[ConsistencyRating] = None
    tags: Optional[List[str]] = None
    behavioral_implications: Optional[List[str]] = None
    interaction_guidance: Optional[List[str]] = None
    contradiction_analysis: Optional[str] = None
    stability_trend: Optional[StabilityTrend] = None
    related_crystals: Optional[List[str]] = None
    conflicting_crystals: Optional[List[str]] = None
    review_priority: Optional[IntensityLevel] = None


# === BUILDER PATTERN FOR COMPLEX CREATION ===

class CrystalBuilder:
    """Builder pattern for creating crystals with validation"""
    
    def __init__(self, user_id: str, name: str, crystal_type: CrystalType):
        self._data = {
            'user_id': user_id,
            'name': name,
            'crystal_type': crystal_type,
            'dimension': 'general',
            'description': '',
            'core_insight': '',
            'detailed_analysis': '',
            'confidence_score': IntensityLevel.MEDIUM,
            'evidence_strength': QualityLevel.MODERATE,
            'consistency_rating': ConsistencyRating.MOSTLY_CONSISTENT,
            'stability_trend': StabilityTrend.STABLE
        }
    
    def dimension(self, dimension: str) -> 'CrystalBuilder':
        self._data['dimension'] = dimension
        return self
    
    def insights(self, description: str, core_insight: str, detailed_analysis: str) -> 'CrystalBuilder':
        self._data.update({
            'description': description,
            'core_insight': core_insight,
            'detailed_analysis': detailed_analysis
        })
        return self
    
    def quality(self, confidence: IntensityLevel, evidence: QualityLevel, 
               consistency: ConsistencyRating) -> 'CrystalBuilder':
        self._data.update({
            'confidence_score': confidence,
            'evidence_strength': evidence,
            'consistency_rating': consistency
        })
        return self
    
    def from_shards(self, shards: List[CrystalShard]) -> 'CrystalBuilder':
        self._data.update({
            'shard_ids': [s.shard_id for s in shards],
            'supporting_quotes': [s.exact_quote for s in shards[:5]]
        })
        return self
    
    def tags(self, *tags: str) -> 'CrystalBuilder':
        self._data['tags'] = list(tags)
        return self
    
    def build(self) -> CrystalCreate:
        """Build the final CrystalCreate object"""
        return CrystalCreate(**self._data)


# === QUERY MODELS ===

class CrystalQuery(BaseModel):
    """Advanced query model for crystals"""
    user_id: Optional[str] = None
    crystal_types: Optional[List[CrystalType]] = None
    dimensions: Optional[List[str]] = None
    min_confidence: Optional[IntensityLevel] = None
    min_reliability_score: Optional[float] = None
    tags: Optional[List[str]] = None
    created_after: Optional[float] = None
    created_before: Optional[float] = None
    limit: int = Field(default=50, le=1000)
    offset: int = Field(default=0, ge=0)
    
    class Config:
        use_enum_values = True
