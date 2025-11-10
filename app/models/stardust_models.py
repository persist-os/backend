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
from typing import List, Optional, Dict, Any
from enum import Enum
import time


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

class Stardust(BaseModel):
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
    detected_at: float = Field(default_factory=lambda: time.time(), alias="detectedAt", description="Detection timestamp")
    detection_method: str = Field(default="code_based", alias="detectionMethod", description="Detection method")
    confidence: float = Field(default=0.5, description="Detection confidence")
    evidence_strength: str = Field(default="moderate", alias="evidenceStrength", description="Evidence strength")
    
    # === SOURCE TRACKING ===
    source_shard_ids: List[str] = Field(default_factory=list, alias="sourceShardIds", description="Shards that formed this stardust")
    shard_count: float = Field(default=0.0, alias="shardCount", description="Number of shards")
    related_note_ids: List[str] = Field(default_factory=list, alias="relatedNoteIds", description="Notes contributing to this stardust")
    related_conversation_ids: List[str] = Field(default_factory=list, alias="relatedConversationIds", description="Conversations contributing")
    
    # === LIFECYCLE STAGE (LLM-DRIVEN, FLEXIBLE) ===
    lifecycle_stage: str = Field(default="embryo", alias="lifecycleStage", description="Current evolution stage (LLM-determined)")
    health: float = Field(default=0.5, description="Organism health (0-1)")
    energy: float = Field(default=0.5, description="Energy level for evolution")
    
    # === PROJECT SUGGESTIONS (FOR PROMOTION) ===
    suggested_project_name: str = Field(default="", alias="suggestedProjectName", description="Suggested name when promoted")
    suggested_project_description: str = Field(default="", alias="suggestedProjectDescription", description="Suggested description")
    suggested_domain: str = Field(default="unknown", alias="suggestedDomain", description="Suggested project domain (LLM-determined, flexible)")
    suggested_complexity: int = Field(default=3, alias="suggestedComplexity", description="Complexity (0-10)")
    suggested_time_horizon: str = Field(default="project", alias="suggestedTimeHorizon", description="Time horizon estimate")
    
    # === PROMOTION TRACKING ===
    promoted: bool = Field(default=False, description="Has been promoted to star organism/project")
    promoted_at: Optional[float] = Field(None, alias="promotedAt", description="When promoted")
    promoted_to_project_id: Optional[str] = Field(None, alias="promotedToProjectId", description="Project ID created from this")
    confidence_at_promotion: Optional[float] = Field(None, alias="confidenceAtPromotion", description="Confidence when promoted")
    
    # === METADATA ===
    created_at: float = Field(default_factory=lambda: time.time(), alias="createdAt", description="Creation timestamp")
    updated_at: float = Field(default_factory=lambda: time.time(), alias="updatedAt", description="Update timestamp")
    
    # === SYMBIOTIC RELATIONSHIPS (FUTURE) ===
    related_crystal_ids: List[str] = Field(default_factory=list, alias="relatedCrystalIds", description="Crystals providing wisdom to this star")
    symbiotic_pairs: List[str] = Field(default_factory=list, alias="symbioticPairs", description="Star-crystal symbiotic relationships")
    
    # === EMBEDDING SUPPORT ===
    embedding: Optional[List[float]] = Field(None, description="Vector embedding for semantic search and clustering")

    def to_convex_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for Convex API with proper field conversion."""
        data = self.model_dump(by_alias=True, exclude_none=True)
        
        # Ensure userId is present
        if 'userId' not in data and hasattr(self, 'user_id'):
            data['userId'] = self.user_id
            
        return data
    
    @classmethod
    def create_minimal(cls, user_id: str, stardust_id: str, name: str, description: str, **optional_data):
        """Create a minimal stardust with required fields + any optional data."""
        return cls(
            user_id=user_id,
            stardust_id=stardust_id,
            name=name,
            description=description,
            **optional_data
        )


# =========================================================================
# 🌟 REQUEST/RESPONSE MODELS
# =========================================================================

class StardustCreate(BaseModel):
    """Request model for creating new stardust - matches Convex schema flexibility"""
    user_id: str = Field(..., alias="userId")
    stardust_id: Optional[str] = Field(None)  # This will be the Convex ID after creation
    name: Optional[str] = Field(None)
    description: Optional[str] = Field(None)
    confidence: Optional[float] = Field(None)
    source_shard_ids: List[str] = Field(default_factory=list, alias="sourceShardIds")
    keywords: List[str] = Field(default_factory=list)
    dimension: Optional[str] = Field("unknown")
    suggested_project_name: Optional[str] = Field(None, alias="suggestedProjectName")
    suggested_project_description: Optional[str] = Field(None, alias="suggestedProjectDescription")
    suggested_domain: Optional[str] = Field("unknown", alias="suggestedDomain")
    suggested_complexity: Optional[int] = Field(5, alias="suggestedComplexity")
    suggested_time_horizon: Optional[str] = Field("project", alias="suggestedTimeHorizon")
    related_note_ids: List[str] = Field(default_factory=list, alias="relatedNoteIds")
    related_conversation_ids: List[str] = Field(default_factory=list, alias="relatedConversationIds")
    shard_count: Optional[int] = Field(0, alias="shardCount")
    evidence_strength: Optional[str] = Field("weak", alias="evidenceStrength")
    lifecycle_stage: Optional[str] = Field(None, alias="lifecycleStage")
    health: Optional[float] = Field(None)
    energy: Optional[float] = Field(None)
    detection_method: Optional[str] = Field(None, alias="detectionMethod")
    detected_at: Optional[float] = Field(None, alias="detectedAt")
    related_crystal_ids: List[str] = Field(default_factory=list, alias="relatedCrystalIds")
    symbiotic_pairs: List[str] = Field(default_factory=list, alias="symbioticPairs")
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
    source_shard_ids: Optional[List[str]] = None
    keywords: Optional[List[str]] = None
    shard_count: Optional[int] = None
    evidence_strength: Optional[str] = None
    suggested_project_name: Optional[str] = None
    suggested_project_description: Optional[str] = None
    suggested_domain: Optional[str] = None
    suggested_complexity: Optional[int] = None
    suggested_time_horizon: Optional[str] = None
    lifecycle_stage: Optional[str] = None
    health: Optional[float] = None
    energy: Optional[float] = None
    related_crystal_ids: Optional[List[str]] = None
    symbiotic_pairs: Optional[List[str]] = None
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


class StardustDetectionAI(BaseModel):
    """
    AI-generated stardust detection from content.
    
    Represents detected project/goal/task opportunities.
    """
    
    model_config = ConfigDict(use_enum_values=True)
    
    # === PROJECT IDENTIFICATION ===
    project_name: str = Field(..., description="Short, clear project name")
    description: str = Field(..., description="What they said about this project/goal")
    keywords: List[str] = Field(..., description="3-5 key terms defining this project")
    relevant_quote: str = Field(..., description="The exact text where they mention this project")
    
    # === CLASSIFICATION ===
    domain: str = Field(..., description="Project domain: creative|technical|personal|business|academic|skill_development")
    dimension: str = Field(default="unknown", description="Related dimension")
    
    # === QUALITY INDICATORS ===
    confidence: float = Field(..., description="Detection confidence (0.0-1.0)")
    specificity: str = Field(default="specific", description="How concrete: vague|specific|very_specific")
    temporal_context: str = Field(default="future", description="When: immediate|soon|someday|ongoing")
    
    # === PROMOTION METADATA ===
    promotion_potential: str = Field(default="medium", description="How likely to be promoted: low|medium|high")
    priority_score: float = Field(default=0.5, description="Priority for promotion (0.0-1.0)")


class StardustResponseAI(BaseModel):
    """Response model for stardust detection from content."""
    
    stardust_candidates: List[StardustDetectionAI] = Field(..., description="List of detected stardust candidates")
    
    model_config = ConfigDict(use_enum_values=True)
