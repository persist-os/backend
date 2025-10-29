"""
Cognitive Field Models - Dynamic Cognitive State Containers

Cognitive Fields are living computational interfaces between human cognition and AI intelligence.
They replace the static crystal system with a dynamic, four-layer architecture that serves as
shared intelligence substrates for A2A coordination and human transparency.

Architecture:
- Layer 1: Core Field (Machine Substrate) - Pure vectors, metrics, node links
- Layer 2: Semantic Metadata (A2A Language) - Structured causal and relational meaning  
- Layer 3: Human Transparency (Read-Only) - Natural language explanations with data pointers
- Layer 4: User Preferences (A2A Coordination) - How user wants things done and responses

Integration:
- MAB System: Field optimization parameters integrated with existing Multi-Armed Bandit system
- Convergence SDK: Leverages SDK for AI/memory operations instead of custom implementations
- Pattern Reuse: Follows existing shard/stardust processing patterns for consistency
"""

from pydantic import BaseModel, Field, ConfigDict
from typing import List, Optional, Dict, Any, Union
from enum import Enum
import time
import logging

logger = logging.getLogger(__name__)


# =========================================================================
# 🌟 COGNITIVE FIELD ENUMS (STRUCTURAL FIELDS)
# =========================================================================

class FieldStatus(str, Enum):
    """Cognitive field lifecycle status"""
    active = "active"
    evolving = "evolving"
    stable = "stable"
    archived = "archived"


class FieldLayer(str, Enum):
    """Cognitive field layer types"""
    core = "core"
    semantic = "semantic"
    transparency = "transparency"
    preferences = "preferences"


# =========================================================================
# 🌟 LAYER 1: CORE FIELD (Machine Substrate)
# =========================================================================

class FieldNode(BaseModel):
    """Individual high-dimensional node representing psychological attractors"""
    node_id: str = Field(..., alias="nodeId", description="Unique node identifier")
    coherence: float = Field(default=0.5, description="Node coherence score (0.0-1.0)")
    entropy: float = Field(default=0.5, description="Node entropy measure (0.0-1.0)")
    temporal_drift: float = Field(default=0.0, alias="temporalDrift", description="Temporal drift vector magnitude")
    embedding_vector: Optional[List[float]] = Field(None, alias="embeddingVector", description="High-dimensional embedding")
    last_updated: float = Field(default_factory=lambda: time.time(), alias="lastUpdated", description="Last update timestamp")


class FieldCrosslink(BaseModel):
    """Weighted connections between field nodes"""
    source_node: str = Field(..., alias="sourceNode", description="Source node ID")
    target_node: str = Field(..., alias="targetNode", description="Target node ID")
    weight: float = Field(default=0.5, description="Connection weight (0.0-1.0)")
    relationship_type: str = Field(default="semantic", alias="relationshipType", description="Type of relationship")
    confidence: float = Field(default=0.5, description="Relationship confidence (0.0-1.0)")


class CoreField(BaseModel):
    """Core field - the factual cognitive topology"""
    field_id: str = Field(..., description="Unique field identifier")
    user_id: str = Field(..., description="User ID")
    vector_space: Any = Field(..., description="Embedding manifold representation")
    field_nodes: List[FieldNode] = Field(..., alias="fieldNodes", description="Field nodes")
    crosslinks: List[FieldCrosslink] = Field(..., description="Node connections")
    temporal_vector: List[float] = Field(..., alias="temporalVector", description="Aggregated directional shift over time")
    update_signature: str = Field(..., alias="updateSignature", description="SHA256 hash of shard sources for audit")
    last_processed: float = Field(default_factory=lambda: time.time(), alias="lastProcessed", description="Last processing timestamp")


# =========================================================================
# 🌟 LAYER 2: SEMANTIC METADATA (A2A Language)
# =========================================================================

class AbstractDimension(BaseModel):
    """LLM-inferred conceptual axes"""
    dimension_name: str = Field(..., alias="dimensionName", description="Dimension name (e.g., 'autonomy_attachment')")
    value: float = Field(default=0.0, description="Dimension value (-1.0 to 1.0)")
    confidence: float = Field(default=0.5, description="Dimension confidence (0.0-1.0)")


class CrossDomainPattern(BaseModel):
    """Patterns linking field activity across domains"""
    pattern_name: str = Field(..., alias="patternName", description="Pattern name")
    strength: float = Field(default=0.5, description="Pattern strength (0.0-1.0)")
    domains: List[str] = Field(default_factory=list, description="Affected domains")


class ChaosInterpretation(BaseModel):
    """Alternative hypotheses from chaos sampling"""
    hypothesis: str = Field(..., description="Alternative hypothesis")
    confidence: float = Field(default=0.5, description="Hypothesis confidence (0.0-1.0)")
    variance_source: str = Field(default="chaos_sampling", alias="varianceSource", description="Source of variance")
    alternative_explanations: Optional[List[str]] = Field(None, alias="alternativeExplanations", description="Alternative explanations")


class SemanticMetadata(BaseModel):
    """Structured insight produced by LLM synthesis + Chaos Engine"""
    abstract_dimensions: List[AbstractDimension] = Field(default_factory=list, alias="abstractDimensions", description="Conceptual axes")
    cross_domain_patterns: List[CrossDomainPattern] = Field(default_factory=list, alias="crossDomainPatterns", description="Cross-domain patterns")
    chaos_interpretations: List[ChaosInterpretation] = Field(default_factory=list, alias="chaosInterpretations", description="Chaos-driven alternatives")
    meta_inference_summary: str = Field(default="", alias="metaInferenceSummary", description="Why nodes connect - causal inferences")
    confidence_profile: Dict[str, Any] = Field(default_factory=dict, alias="confidenceProfile", description="Self-assessment of interpretive reliability")
    divergence_log: List[str] = Field(default_factory=list, alias="divergenceLog", description="Where chaos samples disagree")


# =========================================================================
# 🌟 LAYER 3: HUMAN TRANSPARENCY (Read-Only)
# =========================================================================

class TraceLink(BaseModel):
    """Source linking for transparency"""
    source_type: str = Field(..., alias="sourceType", description="Source type: 'shard', 'node', 'pattern'")
    source_id: str = Field(..., alias="sourceId", description="Source identifier")
    contribution_weight: float = Field(..., alias="contributionWeight", description="Contribution weight (0.0-1.0)")


class TransparencyLayer(BaseModel):
    """Human-readable explanations generated from structured data"""
    human_label: str = Field(..., alias="humanLabel", description="Short, intuitive name for cognitive state")
    interpretive_summary: str = Field(default="", alias="interpretiveSummary", description="Concise explanation (≤80 words)")
    trace_links: List[TraceLink] = Field(default_factory=list, alias="traceLinks", description="Source links for explanations")
    temporal_note: str = Field(default="", alias="temporalNote", description="How state differs from previous snapshots")
    stability_score: float = Field(default=0.5, alias="stabilityScore", description="Interpretation coherence (0.0-1.0)")
    ethical_disclosure: str = Field(default="This is a probabilistic inference based on available data.", alias="ethicalDisclosure", description="Probabilistic inference disclaimer")


# =========================================================================
# 🌟 LAYER 4: USER PREFERENCES (A2A Coordination)
# =========================================================================

class CommunicationPreference(BaseModel):
    """How user prefers to receive information"""
    tone_preference: str = Field(default="encouraging", alias="tonePreference", description="Tone: formal, casual, encouraging, direct")
    detail_level: str = Field(default="moderate", alias="detailLevel", description="Detail: minimal, moderate, detailed")
    response_style: str = Field(default="conversational", alias="responseStyle", description="Style: conversational, structured, bullet_points")
    feedback_frequency: str = Field(default="periodic", alias="feedbackFrequency", description="Frequency: immediate, periodic, on_request")


class InteractionPreference(BaseModel):
    """How user prefers to interact with AI systems"""
    preferred_triggers: List[str] = Field(default_factory=list, alias="preferredTriggers", description="Preferred interaction triggers")
    avoided_topics: List[str] = Field(default_factory=list, alias="avoidedTopics", description="Topics to avoid")
    collaboration_style: str = Field(default="collaborative", alias="collaborationStyle", description="Style: autonomous, collaborative, guided")
    decision_making_style: str = Field(default="balanced", alias="decisionMakingStyle", description="Style: analytical, intuitive, balanced")


class UserPreferences(BaseModel):
    """User preferences for A2A coordination"""
    communication_preferences: CommunicationPreference = Field(default_factory=CommunicationPreference, alias="communicationPreferences")
    interaction_preferences: InteractionPreference = Field(default_factory=InteractionPreference, alias="interactionPreferences")
    learning_preferences: Dict[str, Any] = Field(default_factory=dict, alias="learningPreferences", description="Learning style preferences")
    adaptation_rate: float = Field(default=0.1, alias="adaptationRate", description="How quickly preferences should evolve (0.0-1.0)")
    last_preference_update: float = Field(default_factory=lambda: time.time(), alias="lastPreferenceUpdate", description="Last preference update")


# =========================================================================
# 🌟 MAB INTEGRATION
# =========================================================================

class MABArm(BaseModel):
    """Multi-Armed Bandit arm for field optimization"""
    arm_id: str = Field(..., alias="armId", description="Unique arm identifier")
    parameters: Dict[str, Any] = Field(..., description="Optimization parameters")
    alpha: float = Field(default=1.0, description="Beta distribution alpha parameter")
    beta: float = Field(default=1.0, description="Beta distribution beta parameter")
    last_selected: Optional[float] = Field(None, alias="lastSelected", description="Last selection timestamp")
    reward_history: Optional[List[float]] = Field(None, alias="rewardHistory", description="Historical rewards")


# =========================================================================
# 🌟 MAIN COGNITIVE FIELD MODEL
# =========================================================================

class CognitiveField(BaseModel):
    """
    Cognitive Field - Dynamic cognitive state container
    
    Serves as shared intelligence substrate between AIs and humans.
    Replaces static crystal system with living computational interface.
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
    field_id: str = Field(..., description="Unique field identifier")
    
    # === FIELD STATUS AND LIFECYCLE ===
    status: Optional[FieldStatus] = Field(default=FieldStatus.active, description="Field status")
    created_at: float = Field(default_factory=lambda: time.time(), alias="createdAt", description="Creation timestamp")
    updated_at: float = Field(default_factory=lambda: time.time(), alias="updatedAt", description="Update timestamp")
    last_evolution: Optional[float] = Field(None, alias="lastEvolution", description="Last evolution timestamp")
    
    # === SOURCE TRACKING ===
    source_shard_ids: List[str] = Field(..., alias="sourceShardIds", description="Source shard IDs")
    source_stardust_ids: List[str] = Field(..., alias="sourceStardustIds", description="Source stardust IDs")
    
    # === THE FOUR LAYERS ===
    core_field: CoreField = Field(..., alias="coreField", description="Layer 1: Machine substrate")
    semantic_metadata: SemanticMetadata = Field(..., alias="semanticMetadata", description="Layer 2: A2A language")
    transparency_layer: TransparencyLayer = Field(..., alias="transparencyLayer", description="Layer 3: Human transparency")
    user_preferences: UserPreferences = Field(default_factory=UserPreferences, alias="userPreferences", description="Layer 4: A2A coordination")
    
    # === MAB INTEGRATION ===
    mab_arms: List[MABArm] = Field(default_factory=list, alias="mabArms", description="MAB optimization arms")
    optimization_strategy: Optional[str] = Field(None, alias="optimizationStrategy", description="Current optimization strategy")
    
    # === CROSS-FIELD RELATIONSHIPS ===
    related_fields: Optional[List[str]] = Field(None, alias="relatedFields", description="Related field IDs")
    conflicting_fields: Optional[List[str]] = Field(None, alias="conflictingFields", description="Conflicting field IDs")
    
    # === UTILIZATION TRACKING ===
    usage_count: Optional[int] = Field(None, alias="usageCount", description="Usage count")
    last_used: Optional[float] = Field(None, alias="lastUsed", description="Last used timestamp")
    
    # === ARCHIVAL FIELDS ===
    archived: Optional[bool] = Field(None, description="Archived status")
    archived_at: Optional[float] = Field(None, alias="archivedAt", description="Archived timestamp")

    def to_convex_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for Convex API with proper field conversion."""
        data = self.model_dump(by_alias=True, exclude_none=True)
        
        # Ensure userId is present
        if 'userId' not in data and hasattr(self, 'user_id'):
            data['userId'] = self.user_id
            
        return data
    
    @classmethod
    def create_minimal(cls, user_id: str, field_id: str, source_shard_ids: List[str], 
                      source_stardust_ids: List[str], **optional_data):
        """Create a minimal cognitive field with required fields + any optional data."""
        return cls(
            user_id=user_id,
            field_id=field_id,
            source_shard_ids=source_shard_ids,
            source_stardust_ids=source_stardust_ids,
            **optional_data
        )


# =========================================================================
# 🌟 REQUEST/RESPONSE MODELS
# =========================================================================

class CognitiveFieldCreate(BaseModel):
    """Request model for creating a new cognitive field"""
    user_id: str = Field(..., alias="userId", description="User ID")
    field_id: str = Field(..., description="Field ID")
    source_shard_ids: List[str] = Field(..., alias="sourceShardIds", description="Source shard IDs")
    source_stardust_ids: List[str] = Field(..., alias="sourceStardustIds", description="Source stardust IDs")
    core_field: CoreField = Field(..., alias="coreField", description="Core field data")
    semantic_metadata: SemanticMetadata = Field(..., alias="semanticMetadata", description="Semantic metadata")
    transparency_layer: TransparencyLayer = Field(..., alias="transparencyLayer", description="Transparency layer")
    user_preferences: Optional[UserPreferences] = Field(None, alias="userPreferences", description="User preferences")
    mab_arms: Optional[List[MABArm]] = Field(None, alias="mabArms", description="MAB arms")
    optimization_strategy: Optional[str] = Field(None, alias="optimizationStrategy", description="Optimization strategy")
    
    model_config = ConfigDict(use_enum_values=True, populate_by_name=True)


class CognitiveFieldUpdate(BaseModel):
    """Request model for updating an existing cognitive field"""
    status: Optional[FieldStatus] = None
    core_field: Optional[CoreField] = Field(None, alias="coreField")
    semantic_metadata: Optional[SemanticMetadata] = Field(None, alias="semanticMetadata")
    transparency_layer: Optional[TransparencyLayer] = Field(None, alias="transparencyLayer")
    user_preferences: Optional[UserPreferences] = Field(None, alias="userPreferences")
    mab_arms: Optional[List[MABArm]] = Field(None, alias="mabArms")
    optimization_strategy: Optional[str] = Field(None, alias="optimizationStrategy")
    related_fields: Optional[List[str]] = Field(None, alias="relatedFields")
    conflicting_fields: Optional[List[str]] = Field(None, alias="conflictingFields")
    usage_count: Optional[Union[int, str]] = Field(None, alias="usageCount")  # Support "INCREMENT"
    last_used: Optional[float] = Field(None, alias="lastUsed")
    archived: Optional[bool] = None
    archived_at: Optional[float] = Field(None, alias="archivedAt")
    
    model_config = ConfigDict(use_enum_values=True, populate_by_name=True)


# =========================================================================
# 🌟 AI-GENERATED MODELS
# =========================================================================

class CognitiveFieldFormationAI(BaseModel):
    """
    AI-generated cognitive field formation from shards and stardust.
    
    Represents a dynamic cognitive state container formed from user interactions.
    """
    
    model_config = ConfigDict(use_enum_values=True)
    
    # === CORE FIELD GENERATION ===
    field_nodes: List[Dict[str, Any]] = Field(default_factory=list, alias="fieldNodes", description="Generated field nodes")
    crosslinks: List[Dict[str, Any]] = Field(default_factory=list, description="Generated node connections")
    temporal_vector: List[float] = Field(default_factory=list, alias="temporalVector", description="Temporal drift vector")
    
    # === SEMANTIC METADATA GENERATION ===
    abstract_dimensions: List[AbstractDimension] = Field(default_factory=list, alias="abstractDimensions", description="Inferred dimensions")
    cross_domain_patterns: List[CrossDomainPattern] = Field(default_factory=list, alias="crossDomainPatterns", description="Cross-domain patterns")
    chaos_interpretations: List[ChaosInterpretation] = Field(default_factory=list, alias="chaosInterpretations", description="Chaos alternatives")
    meta_inference_summary: str = Field(default="", alias="metaInferenceSummary", description="Causal inference summary")
    
    # === TRANSPARENCY GENERATION ===
    human_label: str = Field(default="Cognitive Field", alias="humanLabel", description="Human-readable label")
    interpretive_summary: str = Field(default="", alias="interpretiveSummary", description="Interpretive summary")
    temporal_note: str = Field(default="", alias="temporalNote", description="Temporal change note")
    stability_score: float = Field(default=0.5, alias="stabilityScore", description="Stability score")
    
    # === PREFERENCE INFERENCE ===
    inferred_preferences: UserPreferences = Field(default_factory=UserPreferences, alias="inferredPreferences", description="Inferred user preferences")
    
    # === FORMATION METADATA ===
    formation_confidence: float = Field(default=0.5, alias="formationConfidence", description="Overall formation confidence")
    source_shard_ids: List[str] = Field(default_factory=list, alias="sourceShardIds", description="Source shard IDs")
    source_stardust_ids: List[str] = Field(default_factory=list, alias="sourceStardustIds", description="Source stardust IDs")


class CognitiveFieldResponseAI(BaseModel):
    """Response model for cognitive field formation"""
    cognitive_field: CognitiveFieldFormationAI = Field(..., alias="cognitiveField", description="Formed cognitive field")
    formation_metadata: Dict[str, Any] = Field(..., alias="formationMetadata", description="Formation metadata")
    model_config = ConfigDict(use_enum_values=True, populate_by_name=True)
