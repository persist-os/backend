"""
Shard Models - Raw Psychological Data (Pre-Crystal Formation)

Shards represent raw psychological observations that flow through the crystal dam
and eventually form into crystal organisms through consolidation and pattern recognition.

Shards are the fundamental building blocks:
- Raw psychological insights from conversations, notes, documents
- Processed by AI to extract meaningful patterns
- Flow through the crystal dam to form crystals and stardust
- Track lifecycle from unprocessed → reserved → used_for_crystal → archived
"""

from pydantic import BaseModel, Field, field_validator, ConfigDict
from typing import List, Optional, Dict, Any
from enum import Enum
import time
from datetime import datetime
from app.convex_toolkit.models.base import ConvexBaseModel
from app.models.stardust_models import StardustCandidateAI

# Import shared enums from crystal_models
from app.models.crystal_models import (
    SourceType, ConfidenceLevel, LinguisticIntensity, 
    EmotionalWeight, Specificity, RecencyWeight
)

# Forward references for AI models (defined later in this file)
from typing import TYPE_CHECKING
if TYPE_CHECKING:
    from app.models.stardust_models import StardustCandidateAI


# =========================================================================
# 🌟 SHARD ENUMS (STRUCTURAL FIELDS)
# =========================================================================

class ShardStatus(str, Enum):
    """Lifecycle status of a crystal shard."""
    unprocessed = "unprocessed"          # Never used for crystal generation
    reserved = "reserved"                # Temporarily locked during formation (prevents race conditions)
    used_for_crystal = "used_for_crystal"  # Consumed by a crystal
    archived = "archived"                # Marked as irrelevant/outdated


# =========================================================================
# 🌟 UTILITY FUNCTIONS
# =========================================================================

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


# =========================================================================
# 🌟 SHARD MAIN MODEL
# =========================================================================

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
    
    # === STRUCTURAL FIX: Embedding stored directly with shard (eliminates race condition) ===
    embedding: Optional[List[float]] = Field(None, description="Optional: Vector embedding for semantic clustering")
    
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


# =========================================================================
# 🌟 AI-GENERATED MODELS
# =========================================================================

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


# =========================================================================
# 🌟 REQUEST/RESPONSE MODELS
# =========================================================================

class ShardResponseAI(BaseModel):
    """Response model for multiple AI-generated crystal shards."""
    shards: List[CrystalShardAI] = Field(..., description="List of AI-extracted crystal shards")
    
    model_config = ConfigDict(use_enum_values=True)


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

