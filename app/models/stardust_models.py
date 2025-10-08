"""
Stardust Models - Parallel Species (Concrete/Task-Oriented)

Stardust represents the "What You Do" species - concrete project potentials
that evolve into star organisms (task accomplishment, skill acquisition).

This is the parallel species to Crystals:
- Crystals: "Who You Are" (consciousness, emotional patterns, wisdom)
- Stardust: "What You Do" (projects, tasks, skills, concrete goals)

Both species:
- Born from shards flowing through the crystal dam
- Evolve through lifecycle stages
- Form symbiotic relationships
- Contribute to complete user understanding
"""

from pydantic import BaseModel, Field, ConfigDict
from typing import List, Optional
from enum import Enum
import time

from app.convex_toolkit.models.base import ConvexBaseModel


# =========================================================================
# 🌟 STARDUST ENUMS
# =========================================================================

class StardustLifecycleStage(str, Enum):
    """Lifecycle stages for stardust → star organism evolution"""
    embryo = "embryo"              # Just detected from content patterns
    juvenile = "juvenile"          # Gaining evidence and definition
    mature = "mature"              # Ready for promotion to project
    elder = "elder"                # Long-standing potential
    transcendent = "transcendent"  # Achieved project status (promoted)

class StardustDomain(str, Enum):
    """Project domain categories for stardust classification"""
    academic = "academic"
    creative = "creative"
    business = "business"
    skill_development = "skill_development"
    personal = "personal"
    technical = "technical"
    unknown = "unknown"

class StardustEvidenceStrength(str, Enum):
    """Evidence strength for stardust detection"""
    weak = "weak"
    moderate = "moderate"
    strong = "strong"


# =========================================================================
# 🌟 STARDUST MAIN MODEL
# =========================================================================

class Stardust(ConvexBaseModel):
    """
    Stardust: Embryonic star organism (parallel species to crystals)
    
    Represents a detected potential project/task/skill opportunity that flows
    through the crystal dam. Born from shard patterns, evolves into star organisms.
    
    Philosophy:
    - Stardust is to Stars as Shards are to Crystals
    - Continuous stream-based detection (event-driven + batch)
    - Code-based detection (non-LLM, cost-effective)
    - Evolves through lifecycle stages before promotion to projects
    - Forms symbiotic relationships with crystals for wisdom
    
    Detection Flow:
    Content → Shards → Shard Clusters → Stardust Detection → Star Organisms
    """
    
    model_config = ConfigDict(
        populate_by_name=True,
        use_enum_values=True,
        validate_assignment=True,
        extra="allow"
    )
    
    # === CONVEX ID (CRITICAL) ===
    convex_id: Optional[str] = Field(None, alias="_id", description="Convex database ID")
    
    # === CORE IDENTIFICATION ===
    user_id: str = Field(..., alias="userId", description="User who owns this stardust")
    stardust_id: str = Field(..., alias="stardustId", description="Unique stardust identifier")
    
    # === STARDUST DEFINITION ===
    name: str = Field(..., description="Stardust name (generated from keywords)")
    description: str = Field(..., description="Core insight about this potential")
    keywords: List[str] = Field(default_factory=list, description="Key terms defining this stardust")
    dimension: str = Field(default="unknown", description="Primary dimension (inherited from shards)")
    
    # === DETECTION METADATA ===
    detected_at: float = Field(..., alias="detectedAt", description="Unix timestamp when detected")
    detection_method: str = Field(default="code_based", alias="detectionMethod", description="Detection algorithm used")
    confidence: float = Field(..., description="Detection confidence (0-1)")
    evidence_strength: StardustEvidenceStrength = Field(default="moderate", alias="evidenceStrength")
    
    # === SOURCE TRACKING ===
    source_shard_ids: List[str] = Field(default_factory=list, alias="sourceShardIds", description="Shards that formed this stardust")
    shard_count: int = Field(default=0, alias="shardCount", description="Number of shards")
    related_note_ids: List[str] = Field(default_factory=list, alias="relatedNoteIds", description="Notes contributing to this stardust")
    related_conversation_ids: List[str] = Field(default_factory=list, alias="relatedConversationIds", description="Conversations contributing")
    
    # === LIFECYCLE STAGE ===
    lifecycle_stage: StardustLifecycleStage = Field(default="embryo", alias="lifecycleStage", description="Current evolution stage")
    health: float = Field(default=0.5, description="Organism health (0-1)")
    energy: float = Field(default=0.5, description="Energy level for evolution")
    
    # === PROJECT SUGGESTIONS (FOR PROMOTION) ===
    suggested_project_name: str = Field(..., alias="suggestedProjectName", description="Suggested name when promoted")
    suggested_project_description: str = Field(..., alias="suggestedProjectDescription", description="Suggested description")
    suggested_domain: StardustDomain = Field(default="unknown", alias="suggestedDomain", description="Suggested project domain")
    suggested_complexity: int = Field(default=3, alias="suggestedComplexity", description="Complexity (0-10)")
    suggested_time_horizon: str = Field(default="project", alias="suggestedTimeHorizon", description="Time horizon estimate")
    
    # === PROMOTION TRACKING ===
    promoted: bool = Field(default=False, description="Has been promoted to star organism/project")
    promoted_at: Optional[float] = Field(None, alias="promotedAt", description="When promoted")
    promoted_to_project_id: Optional[str] = Field(None, alias="promotedToProjectId", description="Project ID created from this")
    confidence_at_promotion: Optional[float] = Field(None, alias="confidenceAtPromotion", description="Confidence when promoted")
    
    # === TEMPORAL METADATA ===
    created_at: float = Field(..., alias="createdAt", description="Creation timestamp")
    updated_at: float = Field(..., alias="updatedAt", description="Last update timestamp")
    last_evolution: Optional[float] = Field(None, alias="lastEvolution", description="Last lifecycle evolution")
    
    # === SYMBIOTIC RELATIONSHIPS (FUTURE) ===
    # These will be populated as we build star-crystal symbiosis
    related_crystal_ids: List[str] = Field(default_factory=list, alias="relatedCrystalIds", description="Crystals providing wisdom to this star")
    symbiotic_pairs: List[str] = Field(default_factory=list, alias="symbioticPairs", description="Star-crystal symbiotic relationships")


# =========================================================================
# 🌟 STARDUST REQUEST/RESPONSE MODELS
# =========================================================================

class StardustCreate(BaseModel):
    """Request model for creating new stardust"""
    userId: str = Field(..., alias="user_id")
    stardustId: str = Field(..., alias="stardust_id")
    name: str
    description: str
    confidence: float
    sourceShardIds: List[str] = Field(default_factory=list, alias="source_shard_ids")
    keywords: List[str] = Field(default_factory=list)
    dimension: str
    suggestedProjectName: str = Field(..., alias="suggested_project_name")
    suggestedProjectDescription: str = Field(..., alias="suggested_project_description")
    suggestedDomain: str = Field(..., alias="suggested_domain")
    suggestedComplexity: int = Field(..., alias="suggested_complexity")
    suggestedTimeHorizon: str = Field(..., alias="suggested_time_horizon")
    relatedNoteIds: List[str] = Field(default_factory=list, alias="related_note_ids")
    relatedConversationIds: List[str] = Field(default_factory=list, alias="related_conversation_ids")
    shardCount: int = Field(..., alias="shard_count")
    evidenceStrength: str = Field(..., alias="evidence_strength")
    
    model_config = ConfigDict(
        use_enum_values=True,
        populate_by_name=True
    )


class StardustUpdate(BaseModel):
    """Request model for updating stardust"""
    name: Optional[str] = None
    description: Optional[str] = None
    confidence: Optional[float] = None
    sourceShardIds: Optional[List[str]] = None
    keywords: Optional[List[str]] = None
    shardCount: Optional[int] = None
    evidenceStrength: Optional[str] = None
    suggestedProjectName: Optional[str] = None
    suggestedProjectDescription: Optional[str] = None
    suggestedDomain: Optional[str] = None
    suggestedComplexity: Optional[int] = None
    suggestedTimeHorizon: Optional[str] = None
    lifecycleStage: Optional[str] = None
    health: Optional[float] = None
    energy: Optional[float] = None
    
    model_config = ConfigDict(use_enum_values=True)

