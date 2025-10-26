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
# 🌟 STARDUST ENUMS (STRUCTURAL FIELDS)
# =========================================================================

class StardustEvidenceStrength(str, Enum):
    """Evidence strength for stardust detection (minimal guidance for LLM)"""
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
    stardust_id: str = Field(..., description="Unique stardust identifier")  # snake_case in Convex
    
    # === STARDUST DEFINITION ===
    name: str = Field(..., description="Stardust name (generated from keywords)")
    description: str = Field(..., description="Core insight about this potential")
    keywords: List[str] = Field(default_factory=list, description="Key terms defining this stardust")
    dimension: str = Field(default="unknown", description="Primary dimension (inherited from shards)")
    
    # === DETECTION METADATA ===
    detected_at: float = Field(..., description="Unix timestamp when detected")  # snake_case in Convex
    detection_method: str = Field(default="code_based", description="Detection algorithm used")  # snake_case in Convex
    confidence: float = Field(..., description="Detection confidence (0-1)")
    evidence_strength: StardustEvidenceStrength = Field(default="moderate")  # snake_case in Convex
    
    # === SOURCE TRACKING ===
    source_shard_ids: List[str] = Field(default_factory=list, description="Shards that formed this stardust")  # snake_case in Convex
    shard_count: int = Field(default=0, description="Number of shards")  # snake_case in Convex
    related_note_ids: List[str] = Field(default_factory=list, description="Notes contributing to this stardust")  # snake_case in Convex
    related_conversation_ids: List[str] = Field(default_factory=list, description="Conversations contributing")  # snake_case in Convex
    
    # === LIFECYCLE STAGE (LLM-DRIVEN, FLEXIBLE) ===
    lifecycle_stage: str = Field(default="embryo", alias="lifecycleStage", description="Current evolution stage (LLM-determined)")  # camelCase in Convex
    health: float = Field(default=0.5, description="Organism health (0-1)")
    energy: float = Field(default=0.5, description="Energy level for evolution")
    
    # === PROJECT SUGGESTIONS (FOR PROMOTION) ===
    suggested_project_name: str = Field(..., description="Suggested name when promoted")  # snake_case in Convex
    suggested_project_description: str = Field(..., description="Suggested description")  # snake_case in Convex
    suggested_domain: str = Field(default="unknown", description="Suggested project domain (LLM-determined, flexible)")  # snake_case in Convex
    suggested_complexity: int = Field(default=3, description="Complexity (0-10)")  # snake_case in Convex
    suggested_time_horizon: str = Field(default="project", description="Time horizon estimate")  # snake_case in Convex
    
    # === PROMOTION TRACKING ===
    promoted: bool = Field(default=False, description="Has been promoted to star organism/project")
    promoted_at: Optional[float] = Field(None, description="When promoted")  # snake_case in Convex
    promoted_to_project_id: Optional[str] = Field(None, description="Project ID created from this")  # snake_case in Convex
    confidence_at_promotion: Optional[float] = Field(None, description="Confidence when promoted")  # snake_case in Convex
    
    # === TEMPORAL METADATA ===
    created_at: float = Field(..., alias="createdAt", description="Creation timestamp")  # camelCase in Convex
    updated_at: float = Field(..., alias="updatedAt", description="Last update timestamp")  # camelCase in Convex
    last_evolution: Optional[float] = Field(None, alias="lastEvolution", description="Last lifecycle evolution")  # camelCase in Convex
    
    # === SYMBIOTIC RELATIONSHIPS (FUTURE) ===
    # These will be populated as we build star-crystal symbiosis
    related_crystal_ids: List[str] = Field(default_factory=list, description="Crystals providing wisdom to this star")  # snake_case in Convex
    symbiotic_pairs: List[str] = Field(default_factory=list, description="Star-crystal symbiotic relationships")  # snake_case in Convex
    
    # === EMBEDDING SUPPORT ===
    embedding: Optional[List[float]] = Field(None, description="Vector embedding for semantic search and clustering")


# =========================================================================
# 🌟 REQUEST/RESPONSE MODELS
# =========================================================================

class StardustCreate(BaseModel):
    """Request model for creating new stardust"""
    user_id: str = Field(..., alias="userId")
    stardust_id: str  # snake_case in Convex
    name: str
    description: str
    confidence: float
    source_shard_ids: List[str] = Field(default_factory=list)  # snake_case in Convex
    keywords: List[str] = Field(default_factory=list)
    dimension: str
    suggested_project_name: str  # snake_case in Convex
    suggested_project_description: str  # snake_case in Convex
    suggested_domain: str  # snake_case in Convex
    suggested_complexity: int  # snake_case in Convex
    suggested_time_horizon: str  # snake_case in Convex
    related_note_ids: List[str] = Field(default_factory=list)  # snake_case in Convex
    related_conversation_ids: List[str] = Field(default_factory=list)  # snake_case in Convex
    shard_count: int  # snake_case in Convex
    evidence_strength: str  # snake_case in Convex
    embedding: Optional[List[float]] = Field(None, description="Vector embedding for semantic search and clustering")
    
    model_config = ConfigDict(
        use_enum_values=True,
        populate_by_name=True
    )


class StardustUpdate(BaseModel):
    """Request model for updating stardust"""
    name: Optional[str] = None
    description: Optional[str] = None
    confidence: Optional[float] = None
    source_shard_ids: Optional[List[str]] = None  # snake_case in Convex
    keywords: Optional[List[str]] = None
    shard_count: Optional[int] = None  # snake_case in Convex
    evidence_strength: Optional[str] = None  # snake_case in Convex
    suggested_project_name: Optional[str] = None  # snake_case in Convex
    suggested_project_description: Optional[str] = None  # snake_case in Convex
    suggested_domain: Optional[str] = None  # snake_case in Convex
    suggested_complexity: Optional[int] = None  # snake_case in Convex
    suggested_time_horizon: Optional[str] = None  # snake_case in Convex
    lifecycle_stage: Optional[str] = Field(None, alias="lifecycleStage")  # camelCase in Convex
    health: Optional[float] = None
    energy: Optional[float] = None
    related_crystal_ids: Optional[List[str]] = None  # snake_case in Convex
    symbiotic_pairs: Optional[List[str]] = None  # snake_case in Convex
    embedding: Optional[List[float]] = Field(None, description="Vector embedding for semantic search and clustering")
    
    model_config = ConfigDict(
        use_enum_values=True,
        populate_by_name=True
    )


# =========================================================================
# 🌟 AI-GENERATED MODELS
# =========================================================================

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
