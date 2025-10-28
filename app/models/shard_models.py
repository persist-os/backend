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

from pydantic import BaseModel, Field, ConfigDict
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
    """Lifecycle status of a shard."""
    unprocessed = "unprocessed"
    reserved = "reserved"
    used_for_crystal = "used_for_crystal"
    archived = "archived"

class ShardSourceType(str, Enum):
    """Source type of a shard."""
    conversation = "conversation"
    note = "note"
    document = "document"
    behavior_observation = "behavior_observation"

class ShardExtractionMethod(str, Enum):
    """Extraction method of a shard."""
    direct_quote = "direct_quote"
    behavioral_inference = "behavioral_inference"
    pattern_synthesis = "pattern_synthesis"
    
class ShardRecencyWeight(str, Enum):
    """Recency weight of a shard."""
    recent = "recent"
    moderate = "moderate"
    old = "old"
    

# =========================================================================
# 🌟 SHARD MAIN MODEL
# =========================================================================

class CrystalShard(BaseModel):
    """
    Crystal shard model - clean and simple with proper aliases.
    
    This is the source of truth for shard data structure.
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
    
    # === CORE FIELDS ===
    user_id: str = Field(..., alias="userId", description="User ID")
    source: Optional[str] = Field(None, description="Source of the shard")
    source_ids: Optional[List[str]] = Field(None, alias="sourceIds", description="Source IDs")
    source_type: Optional[ShardSourceType] = Field(None, description="Source type")
    extraction_timestamp: Optional[float] = Field(None, description="Extraction timestamp")
    extraction_method: Optional[ShardExtractionMethod] = Field(None, description="Extraction method")
    project_id: Optional[str] = Field(None, alias="projectId", description="Project ID")
    widget_id: Optional[str] = Field(None, alias="widgetId", description="Widget ID")
    conversation_id: Optional[str] = Field(None, alias="conversationId", description="Conversation ID")
    
    # === CORE REVELATION ===
    dimension: Optional[str] = Field(None, description="Dimension of the shard")
    exact_quote: Optional[str] = Field(None, description="Exact quote of the shard")
    what_it_reveals: Optional[str] = Field(None, description="What this shard reveals")
    situation_context: Optional[str] = Field(None, description="Context in which this was said")
    why_significant: Optional[str] = Field(None, description="Why this shard is significant")
    
    # === QUALITY INDICATORS ===
    confidence_level: Optional[str] = Field(None, description="Confidence level of the shard")
    linguistic_intensity: Optional[str] = Field(None, description="Linguistic intensity of the shard")
    emotional_weight: Optional[str] = Field(None, description="Emotional weight of the shard")
    specificity: Optional[str] = Field(None, description="Specificity of the shard")
    
    # === RELATIONSHIPS ===
    connects_to: Optional[List[str]] = Field(None, description="Connects to")
    contradicts: Optional[List[str]] = Field(None, description="Contradicts")
    reinforces: Optional[List[str]] = Field(None, description="Reinforces")
    
    # === TEMPORAL DATA ===
    temporal_context: Optional[str] = Field(None, description="When this pattern applies")
    recency_weight: Optional[ShardRecencyWeight] = Field(None, description="Recency weight of the shard")
    
    # === METADATA ===
    created_at: Optional[float] = Field(None, alias="createdAt", description="Creation timestamp")
    updated_at: Optional[float] = Field(None, alias="updatedAt", description="Last update timestamp")
    last_referenced: Optional[float] = Field(None, description="Last referenced timestamp")
    reference_count: Optional[float] = Field(None, description="Reference count")
    
    # === LIFECYCLE TRACKING ===
    shard_status: Optional[ShardStatus] = Field(None, description="Status of the shard")
    used_in_crystal_id: Optional[str] = Field(None, description="ID of the crystal the shard was used in")
    date_consumed: Optional[float] = Field(None, description="Date the shard was consumed")
    reserved_by_formation: Optional[str] = Field(None, description="ID of the formation the shard was reserved by")
    reserved_at: Optional[float] = Field(None, description="Timestamp the shard was reserved")

    def to_convex_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for Convex API with proper field conversion."""
        data = self.model_dump(by_alias=True, exclude_none=True)
        
        # Ensure userId is present
        if 'userId' not in data and hasattr(self, 'user_id'):
            data['userId'] = self.user_id
            
        return data
    
    @classmethod
    def create_minimal(cls, user_id: str, **optional_data):
        """Create a minimal shard with only required fields + any optional data."""
        return cls(
            user_id=user_id,
            **optional_data
        )


# =========================================================================
# 🌟 AI-GENERATED MODELS
# =========================================================================

class CrystalShardAI(BaseModel):
    """
    AI-generated portion of a crystal shard - contains only fields that require AI analysis.
    
    This model separates AI-generated content from programmatically-inserted metadata,
    reducing AI processing load while keeping sophisticated understanding where needed.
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

