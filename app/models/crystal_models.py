from pydantic import BaseModel, Field, field_validator, ConfigDict
from typing import List, Optional, Dict, Any
from enum import Enum
import time
from datetime import datetime
from app.convex_toolkit.models.base import ConvexBaseModel


# === ENUMS ===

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


class LifecycleStage(str, Enum):
    """Crystal lifecycle stages - structural field (kept as enum)"""
    embryo = "embryo"
    juvenile = "juvenile"
    mature = "mature"
    elder = "elder"


class ShardStatus(str, Enum):
    """Lifecycle status of a crystal shard."""
    unprocessed = "unprocessed"          # Never used for crystal generation
    reserved = "reserved"                # Temporarily locked during formation (prevents race conditions)
    used_for_crystal = "used_for_crystal"  # Consumed by a crystal
    archived = "archived"                # Marked as irrelevant/outdated


class CrystalType(str, Enum):
    stable_trait = "stable_trait"
    behavioral_pattern = "behavioral_pattern"
    preference_cluster = "preference_cluster"
    value_system = "value_system"
    contextual_adaptation = "contextual_adaptation"
    growth_trajectory = "growth_trajectory"
    contradiction_resolution = "contradiction_resolution"
    # 🌟 Note: project_seed removed - stardust is now a separate parallel species


# === FLEXIBLE LLM-GENERATED FIELDS (NO HARDCODED ENUMS) ===
# These are removed as enums to allow flexible LLM-generated values
# - CrystalConfidenceScore: Now Optional[str] (was enum)
# - EvidenceStrength: Now Optional[str] (was enum)  
# - ConsistencyRating: Now Optional[str] (was enum)
# - StabilityTrend: Now Optional[str] (was enum)
# - ReviewPriority: Now Optional[str] (was enum)
#
# Rationale: LLM outputs should not be constrained to predetermined categories.
# The frontend already uses flexible strings - backend must match.


class ChangeType(str, Enum):
    strengthened = "strengthened"
    weakened = "weakened"
    refined = "refined"
    contradicted = "contradicted"
    created = "created"  # Add 'created' for initial crystal formation


# === CRYSTAL SHARDS MODEL ===

def selective_alias_generator(field_name: str) -> str:
    """Generate aliases only for fields that need conversion."""
    # Based on the actual Convex validator, these fields need camelCase:
    field_mapping = {
        "source_ids": "sourceIds",      # ✓ Confirmed in validator
        "created_at": "createdAt",      # ✓ Confirmed in validator  
        "updated_at": "updatedAt",      # ✓ Confirmed in validator
        # All other fields stay snake_case as confirmed in the validator
    }
    return field_mapping.get(field_name, field_name)

class CrystalShard(BaseModel):
    """
    Crystal shard model with PERMISSIVE validation matching the updated Convex schema.
    
    Priority: Save data even if incomplete!
    
    REQUIRED fields:
    - userId: User identification  
    - createdAt, updatedAt: Tracking timestamps
    
    ALL OTHER FIELDS ARE OPTIONAL to allow incomplete data saves.
    """
    
    model_config = ConfigDict(
        alias_generator=selective_alias_generator,
        populate_by_name=True,
        use_enum_values=True,
        validate_assignment=True,
        extra="allow"  # Allow additional fields not defined in the model
    )
    
    # === CONVEX ID FIELD (CRITICAL FOR CRYSTAL FORMATION) ===
    convex_id: Optional[str] = Field(None, alias="_id", description="Convex database ID - CRITICAL for crystal formation")
    
    # === MINIMAL REQUIRED FIELDS ===
    user_id: str = Field(default="", alias="userId", description="User ID - loosely required")
    created_at: float = Field(default_factory=lambda: datetime.now().timestamp(), description="Creation timestamp")
    updated_at: float = Field(default_factory=lambda: datetime.now().timestamp(), description="Update timestamp")
    
    # === ALL CONTENT FIELDS ARE OPTIONAL ===
    exact_quote: Optional[str] = Field(None, description="Optional: Exact text that was captured")
    what_it_reveals: Optional[str] = Field(None, description="Optional: What this shard reveals")
    why_significant: Optional[str] = Field(None, description="Optional: Why this shard is significant")
    situation_context: Optional[str] = Field(None, description="Optional: Context in which this was said")
    
    # === ALL METADATA FIELDS ARE OPTIONAL ===
    confidence_level: Optional[str] = Field(None, description="Optional: low/medium/high")
    emotional_weight: Optional[str] = Field(None, description="Optional: neutral/mild/strong") 
    linguistic_intensity: Optional[str] = Field(None, description="Optional: weak/moderate/strong")
    specificity: Optional[str] = Field(None, description="Optional: vague/specific/very_specific")
    temporal_context: Optional[str] = Field(None, description="Optional: Temporal relevance")
    recency_weight: Optional[str] = Field(None, description="Optional: recent/moderate/old")
    reference_count: Optional[float] = Field(None, description="Optional: Reference count as float")
    last_referenced: Optional[float] = Field(None, description="Optional: When last referenced")
    
    # === ALL EXTRACTION METADATA IS OPTIONAL ===
    extraction_method: Optional[str] = Field(None, description="Optional: direct_quote/behavioral_inference/pattern_synthesis")
    extraction_timestamp: Optional[float] = Field(None, description="Optional: When extracted")
    
    # === ALL CATEGORIZATION FIELDS ARE OPTIONAL ===
    dimension: Optional[str] = Field(None, description="Optional: Dimension/category for the shard")
    source: Optional[str] = Field(None, description="Optional: Source of the shard") 
    source_type: Optional[SourceType] = Field(None, description="Optional: conversation/note/document/behavior_observation")
    
    # === PROJECT & WIDGET CONTEXT ===
    project_id: Optional[str] = Field(None, alias="projectId", description="Optional: Project this shard belongs to")
    widget_id: Optional[str] = Field(None, alias="widgetId", description="Optional: Widget this shard originated from")
    conversation_id: Optional[str] = Field(None, alias="conversationId", description="Optional: Conversation this shard came from")
    
    # === ALL RELATIONSHIP FIELDS ARE OPTIONAL ===
    connects_to: Optional[List[str]] = Field(None, description="Optional: Related concepts")
    contradicts: Optional[List[str]] = Field(None, description="Optional: Contradicting concepts")
    reinforces: Optional[List[str]] = Field(None, description="Optional: Reinforcing concepts")
    
    # === OPTIONAL SOURCE TRACKING ===
    source_ids: Optional[List[str]] = Field(None, description="Optional: Source document IDs")
    
    # === SHARD LIFECYCLE TRACKING ===
    shard_status: Optional[ShardStatus] = Field(default=ShardStatus.unprocessed, description="Lifecycle status of this shard")
    used_in_crystal_id: Optional[str] = Field(None, description="Crystal ID that consumed this shard")
    date_consumed: Optional[float] = Field(None, description="Timestamp when shard was consumed")

    def to_convex_dict(self) -> Dict[str, Any]:
        """
        Convert to dictionary for Convex API with proper field conversion.
        
        Returns the complete data object INCLUDING userId.
        ONLY includes non-None values to keep payload minimal.
        """
        # Use by_alias=True to apply field conversions, exclude_none=True for minimal payload
        data = self.model_dump(by_alias=True, exclude_none=True)
        
        # Ensure userId is present (it should be aliased from user_id)
        if 'userId' not in data and hasattr(self, 'user_id'):
            data['userId'] = self.user_id
        
        # CRITICAL: Ensure shard_status is always included for lifecycle tracking
        if hasattr(self, 'shard_status') and self.shard_status is not None:
            data['shard_status'] = self.shard_status.value if hasattr(self.shard_status, 'value') else str(self.shard_status)
            
        return data
    
    def debug_fields(self):
        """Debug method to verify field alignment with Convex validator."""
        data = self.to_convex_dict()
        
        # REQUIRED fields in the updated permissive validator
        required_fields = {
            'userId',     # Always required
            'createdAt',  # Always required
            'updatedAt'   # Always required
        }
        
        # ALL OTHER fields are now optional
        optional_fields = {
            'confidence_level', 'connects_to', 'contradicts', 'dimension', 
            'emotional_weight', 'exact_quote', 'extraction_method',
            'extraction_timestamp', 'last_referenced', 'linguistic_intensity',
            'recency_weight', 'reference_count', 'reinforces', 
            'situation_context', 'source', 'sourceIds', 'source_type',
            'specificity', 'temporal_context', 'what_it_reveals',
            'why_significant'
        }
        
        print("=== PERMISSIVE VALIDATION CHECK ===")
        
        # Check for missing REQUIRED fields only
        missing_required = required_fields - set(data.keys())
        if missing_required:
            print(f"❌ Missing REQUIRED fields: {missing_required}")
        else:
            print("✅ All REQUIRED fields present")
        
        # Show what optional fields are included
        included_optional = set(data.keys()) & optional_fields
        if included_optional:
            print(f"✅ Included optional fields: {included_optional}")
        else:
            print("ℹ️  No optional fields included (minimal save)")
        
        # Check for completely unknown fields
        all_known_fields = required_fields | optional_fields
        unknown_fields = set(data.keys()) - all_known_fields
        if unknown_fields:
            print(f"⚠️  Unknown fields (will be ignored): {unknown_fields}")
        
        # Check field types and values
        print(f"\n=== FIELD VALUES ===")
        for field, value in data.items():
            field_type = "REQUIRED" if field in required_fields else "OPTIONAL"
            print(f"{field} ({field_type}): {type(value).__name__} = {value}")
        
        print(f"\n=== SUMMARY ===")
        print(f"Total fields: {len(data)}")
        print(f"Required fields: {len(required_fields & set(data.keys()))}/{len(required_fields)}")
        print(f"Optional fields: {len(included_optional)}/{len(optional_fields)}")
        print(f"✅ Ready for permissive Convex validation!")
        
        return data
    
    @classmethod
    def create_minimal(cls, user_id: str, **optional_data):
        """
        Create a minimal shard with only required fields + any optional data.
        
        This is perfect for incomplete data saves!
        """
        return cls(
            user_id=user_id,
            **optional_data
        )
    
    @field_validator('exact_quote')
    @classmethod
    def validate_quote(cls, v):
        """Ensure quote is meaningful"""
        if not v or len(v.strip()) < 3:
            raise ValueError("Exact quote must be at least 3 characters")
        return v.strip()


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

    model_config = ConfigDict(use_enum_values=True)


# === CRYSTALS MODEL ===

class Crystal(ConvexBaseModel):
    """
    Represents a consolidated pattern/insight about a user formed from multiple shards.
    Maps exactly to the crystals table in Convex schema.
    """
    
    model_config = ConfigDict(
        alias_generator=selective_alias_generator,
        populate_by_name=True,
        use_enum_values=True,
        validate_assignment=True,
        extra="allow"  # Allow additional fields not defined in the model
    )
    
    # === CONVEX ID FIELD (for tracking, not saved) ===
    convex_id: Optional[str] = Field(None, exclude=True, description="Convex database ID - not included in payload")
    
    # === CORE IDENTIFICATION ===
    user_id: str = Field(default="", alias="userId", description="User ID - REQUIRED")
    crystal_id: str = Field(default="", description="Unique identifier")
    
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
    energy: Optional[float] = Field(None, description="Energy level for evolution (0-1)")
    last_evolution: Optional[float] = Field(None, alias="lastEvolution", description="Unix timestamp of last lifecycle evolution")
    
    # === PATTERN METADATA ===
    tags: Optional[List[str]] = Field(default_factory=list, description="Semantic tags for retrieval")
    behavioral_implications: Optional[List[str]] = Field(default_factory=list, description="What this suggests they might do")
    interaction_guidance: Optional[List[str]] = Field(default_factory=list, description="How AI should adapt based on this")
    
    # === CONTRADICTIONS & NUANCE ===
    contradicting_shards: Optional[List[str]] = Field(default_factory=list, description="Shard IDs that contradict this pattern")
    contradiction_analysis: Optional[str] = Field(default="", description="How contradictions are resolved/understood")
    
    # === EVOLUTION TRACKING ===
    evolution_history: Optional[List[Dict[str, Any]]] = Field(default_factory=list, description="History of how this crystal has evolved")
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


# === REQUEST/RESPONSE MODELS ===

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
    
    model_config = ConfigDict(use_enum_values=True)


# === AI-GENERATED SHARD MODEL ===

class CrystalShardAI(BaseModel):
    """
    AI-generated portion of a crystal shard - contains only fields that require AI analysis.
    
    This model separates AI-generated content from programmatically-inserted metadata,
    reducing AI processing load by ~40% while keeping sophisticated understanding 
    where it's actually needed.
    """
    
    model_config = ConfigDict(use_enum_values=True)
    
    # === CORE REVELATION (AI-generated) ===
    exact_quote: str = Field(..., description="Exact text that was captured")
    what_it_reveals: str = Field(..., description="What this shard reveals")
    why_significant: str = Field(..., description="Why this shard is significant")
    situation_context: str = Field(..., description="Context in which this was said")
    dimension: str = Field(..., description="Dimension/category for the shard")
    
    # === QUALITY INDICATORS (AI-generated) ===
    confidence_level: ConfidenceLevel = Field(..., description="AI's confidence in this analysis")
    emotional_weight: EmotionalWeight = Field(..., description="How much they seem to care")
    linguistic_intensity: LinguisticIntensity = Field(..., description="Strength of their language")
    specificity: Specificity = Field(..., description="How detailed the observation is")
    
    # === CONTEXTUAL UNDERSTANDING (AI-generated) ===
    temporal_context: str = Field(..., description="When this pattern applies")
    
    # === RELATIONSHIP MAPPING (AI-generated) ===
    connects_to: List[str] = Field(default_factory=list, description="Related concepts")
    contradicts: List[str] = Field(default_factory=list, description="Contradicting concepts")
    reinforces: List[str] = Field(default_factory=list, description="Reinforcing concepts")


class ShardResponseAI(BaseModel):
    """Response model for multiple AI-generated crystal shards."""
    shards: List[CrystalShardAI] = Field(..., description="List of AI-extracted crystal shards")
    
    model_config = ConfigDict(use_enum_values=True)


class StardustCandidateAI(BaseModel):
    """
    AI-generated stardust candidate - detected project/goal/task from content.
    
    This represents the "What You Do" parallel species to shards ("Who You Are").
    Lightweight detection from same LLM call that extracts shards.
    """
    
    model_config = ConfigDict(use_enum_values=True)
    
    # === PROJECT IDENTIFICATION (AI-generated) ===
    project_name: str = Field(..., description="Short, clear project name (e.g., 'Guitar Learning', 'Website Development')")
    description: str = Field(..., description="What they said about this project/goal")
    keywords: List[str] = Field(..., description="3-5 key terms defining this project")
    relevant_quote: str = Field(..., description="The exact text where they mention this project")
    
    # === CLASSIFICATION (AI-generated) ===
    domain: str = Field(..., description="Project domain: creative|technical|personal|business|academic|skill_development")
    dimension: str = Field(default="unknown", description="Related dimension (work_style, personal_growth, etc.)")
    
    # === QUALITY INDICATORS (AI-generated) ===
    confidence: float = Field(..., description="How sure we are this is a real project intent (0.0-1.0)")
    specificity: str = Field(default="specific", description="How concrete: vague|specific|very_specific")
    temporal_context: str = Field(default="future", description="When: immediate|soon|someday|ongoing")


class DualSpeciesResponseAI(BaseModel):
    """
    Dual-species response model containing BOTH psychological shards AND project candidates.
    
    This allows ONE LLM call to extract:
    - Shards: "Who You Are" (crystals) - psychological insights
    - Stardust Candidates: "What You Do" (stars) - concrete projects/goals
    
    Supports the dual-species cosmic civilization architecture.
    """
    
    shards: List[CrystalShardAI] = Field(..., description="Psychological insights for crystals")
    stardust_candidates: List[StardustCandidateAI] = Field(
        default_factory=list, 
        description="Project/goal mentions for stardust (can be empty if none detected)"
    )
    
    model_config = ConfigDict(use_enum_values=True)


class ShardResponse(BaseModel):
    """Response model for multiple crystal shards from the shard agent."""
    shards: List[CrystalShard] = Field(..., description="List of extracted crystal shards")
    
    model_config = ConfigDict(use_enum_values=True)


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


# 🌟 Note: Stardust models moved to app/models/stardust_models.py
# This keeps the parallel species cleanly separated
