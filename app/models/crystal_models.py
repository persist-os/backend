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

from pydantic import BaseModel, Field, ConfigDict
from typing import List, Optional, Dict, Any
from enum import Enum
import time
import logging
from datetime import datetime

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
# 🌟 CRYSTAL MAIN MODEL
# =========================================================================

class Crystal(BaseModel):
    """
    Crystal model - clean and simple with proper aliases.
    
    This is the source of truth for crystal data structure.
    All aliases are properly configured for Convex compatibility.
    """
    
    model_config = ConfigDict(
        populate_by_name=True,
        use_enum_values=True,
        validate_assignment=True,
        extra="allow"
    )
    
    # === CONVEX ID FIELD ===
    convex_id: Optional[str] = Field(None, alias="_id", description="Convex database ID")
    
    # === CORE IDENTIFICATION ===
    user_id: str = Field(..., alias="userId", description="User ID")
    crystal_id: str = Field(..., description="Unique crystal identifier")
    
    # === CRYSTAL DEFINITION ===
    name: str = Field(..., description="Crystal name")
    crystal_type: str = Field(default="behavioral_pattern", description="Type of crystal")
    dimension: str = Field(..., description="Primary dimension")
    secondary_dimensions: Optional[List[str]] = Field(None, description="Other dimensions")
    
    # === PROJECT & WIDGET CONTEXT ===
    project_id: Optional[str] = Field(None, alias="projectId", description="Project ID")
    widget_id: Optional[str] = Field(None, alias="widgetId", description="Widget ID")
    
    # === CORE CONTENT (REQUIRED IN CONVEX) ===
    description: str = Field(..., description="Crystal description")
    core_insight: str = Field(..., description="Core insight")
    detailed_analysis: Optional[str] = Field(None, description="Detailed analysis")
    
    # === SUPPORTING EVIDENCE ===
    shardIds: Optional[List[str]] = Field(None, description="Supporting shard IDs")
    supporting_quotes: Optional[List[str]] = Field(None, description="Supporting quotes")
    
    # === CONFIDENCE & RELIABILITY ===
    confidence_score: Optional[str] = Field(None, description="Confidence score")
    evidence_strength: Optional[str] = Field(None, description="Evidence strength")
    consistency_rating: Optional[str] = Field(None, description="Consistency rating")
    observation_count: Optional[float] = Field(None, description="Observation count")
    time_span_days: Optional[float] = Field(None, description="Time span in days")
    
    # === LIFECYCLE MANAGEMENT ===
    lifecycle_stage: Optional[str] = Field(None, alias="lifecycleStage", description="Lifecycle stage")
    health: Optional[float] = Field(None, description="Health level")
    energy: Optional[float] = Field(None, description="Energy level")
    lastEvolution: Optional[float] = Field(None, description="Last evolution timestamp")
    
    # === PATTERN METADATA (REQUIRED IN CONVEX) ===
    tags: Optional[List[str]] = Field(None, description="Tags")
    behavioral_implications: List[str] = Field(default_factory=list, description="Behavioral implications")
    interaction_guidance: List[str] = Field(default_factory=list, description="Interaction guidance")
    
    # === CONTRADICTIONS & NUANCE ===
    contradicting_shards: Optional[List[str]] = Field(None, description="Contradicting shard IDs")
    contradiction_analysis: Optional[str] = Field(None, description="Contradiction analysis")
    
    # === EVOLUTION TRACKING ===
    evolution_history: Optional[List[Dict[str, Any]]] = Field(None, description="Evolution history")
    stability_trend: Optional[str] = Field(None, description="Stability trend")
    last_evolution: Optional[float] = Field(None, description="Last evolution timestamp")
    
    # === CROSS-CRYSTAL RELATIONSHIPS ===
    related_crystals: Optional[List[str]] = Field(None, description="Related crystal IDs")
    conflicting_crystals: Optional[List[str]] = Field(None, description="Conflicting crystal IDs")
    
    # === UTILIZATION METADATA ===
    usage_count: Optional[float] = Field(None, description="Usage count")
    usage_frequency: Optional[float] = Field(None, description="Usage frequency")
    last_used: Optional[float] = Field(None, description="Last used timestamp")
    
    # === METADATA ===
    created_at: float = Field(default_factory=lambda: time.time(), alias="createdAt", description="Creation timestamp")
    updated_at: float = Field(default_factory=lambda: time.time(), alias="updatedAt", description="Update timestamp")
    next_review_due: Optional[float] = Field(None, description="Next review due")
    review_priority: Optional[str] = Field(None, description="Review priority")
    auto_promoted: Optional[bool] = Field(None, description="Auto promoted")
    related_conversation_ids: Optional[List[str]] = Field(None, description="Related conversation IDs")
    related_note_ids: Optional[List[str]] = Field(None, description="Related note IDs")
    
    # === ARCHIVAL FIELDS ===
    archived: Optional[bool] = Field(None, description="Archived status")
    archived_at: Optional[float] = Field(None, description="Archived timestamp")

    def to_convex_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for Convex API with proper field conversion."""
        data = self.model_dump(by_alias=True, exclude_none=True)
        
        # Ensure userId is present
        if 'userId' not in data and hasattr(self, 'user_id'):
            data['userId'] = self.user_id
            
        return data
    
    @classmethod
    def create_minimal(cls, user_id: str, crystal_id: str, name: str, dimension: str, **optional_data):
        """Create a minimal crystal with required fields + any optional data."""
        return cls(
            user_id=user_id,
            crystal_id=crystal_id,
            name=name,
            dimension=dimension,
            **optional_data
        )


# =========================================================================
# 🌟 REQUEST/RESPONSE MODELS
# =========================================================================

class CrystalCreate(BaseModel):
    """Request model for creating a new crystal"""
    user_id: str = Field(..., alias="userId", description="User ID")
    crystal_id: str = Field(..., description="Crystal ID")
    name: str = Field(..., description="Crystal name")
    crystal_type: str = Field(default="behavioral_pattern", description="Crystal type")
    dimension: str = Field(..., description="Primary dimension")
    secondary_dimensions: Optional[List[str]] = Field(None, description="Secondary dimensions")
    description: str = Field(..., description="Crystal description")
    core_insight: str = Field(..., description="Core insight")
    detailed_analysis: Optional[str] = Field(None, description="Detailed analysis")
    shardIds: Optional[List[str]] = Field(None, description="Supporting shard IDs")
    supporting_quotes: Optional[List[str]] = Field(None, description="Supporting quotes")
    confidence_score: Optional[str] = Field(None, description="Confidence score")
    evidence_strength: Optional[str] = Field(None, description="Evidence strength")
    consistency_rating: Optional[str] = Field(None, description="Consistency rating")
    tags: Optional[List[str]] = Field(None, description="Tags")
    behavioral_implications: Optional[List[str]] = Field(None, description="Behavioral implications")
    interaction_guidance: Optional[List[str]] = Field(None, description="Interaction guidance")
    contradiction_analysis: Optional[str] = Field(None, description="Contradiction analysis")
    stability_trend: Optional[str] = Field(None, description="Stability trend")
    related_crystals: Optional[List[str]] = Field(None, description="Related crystal IDs")
    conflicting_crystals: Optional[List[str]] = Field(None, description="Conflicting crystal IDs")
    review_priority: Optional[str] = Field(None, description="Review priority")
    
    model_config = ConfigDict(use_enum_values=True, populate_by_name=True)


class CrystalUpdate(BaseModel):
    """Request model for updating an existing crystal"""
    name: Optional[str] = None
    crystal_type: Optional[str] = None
    secondary_dimensions: Optional[List[str]] = None
    description: Optional[str] = None
    core_insight: Optional[str] = None
    detailed_analysis: Optional[str] = None
    shardIds: Optional[List[str]] = None
    supporting_quotes: Optional[List[str]] = None
    confidence_score: Optional[str] = None
    evidence_strength: Optional[str] = None
    consistency_rating: Optional[str] = None
    tags: Optional[List[str]] = None
    behavioral_implications: Optional[List[str]] = None
    interaction_guidance: Optional[List[str]] = None
    contradiction_analysis: Optional[str] = None
    stability_trend: Optional[str] = None
    related_crystals: Optional[List[str]] = None
    conflicting_crystals: Optional[List[str]] = None
    review_priority: Optional[str] = None
    lifecycle_stage: Optional[str] = None
    health: Optional[float] = None
    energy: Optional[float] = None
    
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
