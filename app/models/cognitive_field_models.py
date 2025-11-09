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

from pydantic import BaseModel, Field, ConfigDict, field_validator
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
    node_id: Optional[str] = Field(default="node_default", alias="nodeId", description="Unique node identifier")
    coherence: Optional[float] = Field(default=0.5, description="Node coherence score (0.0-1.0)")
    entropy: Optional[float] = Field(default=0.5, description="Node entropy measure (0.0-1.0)")
    temporal_drift: Optional[float] = Field(default=0.0, alias="temporalDrift", description="Temporal drift vector magnitude")
    embedding_vector: Optional[Any] = Field(default=None, alias="embeddingVector", description="High-dimensional embedding")
    last_updated: Optional[float] = Field(default_factory=lambda: time.time(), alias="lastUpdated", description="Last update timestamp")
    
    model_config = ConfigDict(
        populate_by_name=True,
        use_enum_values=True,
        validate_assignment=False,
        extra="allow",
        str_strip_whitespace=True
    )


class FieldCrosslink(BaseModel):
    """Weighted connections between field nodes"""
    source_node: Optional[str] = Field(default="node_default", alias="sourceNode", description="Source node ID")
    target_node: Optional[str] = Field(default="node_default", alias="targetNode", description="Target node ID")
    weight: Optional[float] = Field(default=0.5, description="Connection weight (0.0-1.0)")
    relationship_type: Optional[str] = Field(default="semantic", alias="relationshipType", description="Type of relationship")
    confidence: Optional[float] = Field(default=0.5, description="Relationship confidence (0.0-1.0)")
    
    model_config = ConfigDict(
        populate_by_name=True,
        use_enum_values=True,
        validate_assignment=False,
        extra="allow",
        str_strip_whitespace=True
    )


class CoreField(BaseModel):
    """Core field - the factual cognitive topology"""
    field_id: Optional[str] = Field(default="field_default", alias="field_id", description="Unique field identifier")
    user_id: Optional[str] = Field(default="user_default", alias="user_id", description="User ID")
    vector_space: Optional[Any] = Field(default={}, alias="vectorSpace", description="Embedding manifold representation")
    field_nodes: Optional[List[FieldNode]] = Field(default_factory=list, alias="fieldNodes", description="Field nodes")
    crosslinks: Optional[List[FieldCrosslink]] = Field(default_factory=list, description="Node connections")
    temporal_vector: Optional[List[float]] = Field(default_factory=list, alias="temporalVector", description="Aggregated directional shift over time")
    update_signature: Optional[str] = Field(default="", alias="updateSignature", description="SHA256 hash of shard sources for audit")
    last_processed: Optional[float] = Field(default_factory=lambda: time.time(), alias="lastProcessed", description="Last processing timestamp")
    
    model_config = ConfigDict(
        populate_by_name=True,
        use_enum_values=True,
        validate_assignment=False,
        extra="allow",
        str_strip_whitespace=True
    )


# =========================================================================
# 🌟 LAYER 2: SEMANTIC METADATA (A2A Language)
# =========================================================================

class AbstractDimension(BaseModel):
    """LLM-inferred conceptual axes"""
    dimension_name: Optional[str] = Field(default="default_dimension", alias="dimensionName", description="Dimension name (e.g., 'autonomy_attachment')")
    value: Optional[float] = Field(default=0.0, description="Dimension value (-1.0 to 1.0)")
    confidence: Optional[float] = Field(default=0.5, description="Dimension confidence (0.0-1.0)")
    
    model_config = ConfigDict(
        populate_by_name=True,
        use_enum_values=True,
        validate_assignment=False,
        extra="allow"
    )


class CrossDomainPattern(BaseModel):
    """Patterns linking field activity across domains"""
    pattern_name: Optional[str] = Field(default="default_pattern", alias="patternName", description="Pattern name")
    strength: Optional[float] = Field(default=0.5, description="Pattern strength (0.0-1.0)")
    domains: Optional[List[str]] = Field(default_factory=list, description="Affected domains")
    
    model_config = ConfigDict(
        populate_by_name=True,
        use_enum_values=True,
        validate_assignment=False,
        extra="allow"
    )


class ChaosInterpretation(BaseModel):
    """Alternative hypotheses from chaos sampling"""
    hypothesis: Optional[str] = Field(default="Default hypothesis", description="Alternative hypothesis")
    confidence: Optional[float] = Field(default=0.5, description="Hypothesis confidence (0.0-1.0)")
    variance_source: Optional[str] = Field(default="chaos_sampling", alias="varianceSource", description="Source of variance")
    alternative_explanations: Optional[List[str]] = Field(default_factory=list, alias="alternativeExplanations", description="Alternative explanations")
    
    model_config = ConfigDict(
        populate_by_name=True,
        use_enum_values=True,
        validate_assignment=False,
        extra="allow"
    )


class SemanticMetadata(BaseModel):
    """Structured insight produced by LLM synthesis + Chaos Engine"""
    abstract_dimensions: Optional[List[AbstractDimension]] = Field(default_factory=list, alias="abstractDimensions", description="Conceptual axes")
    cross_domain_patterns: Optional[List[CrossDomainPattern]] = Field(default_factory=list, alias="crossDomainPatterns", description="Cross-domain patterns")
    chaos_interpretations: Optional[List[ChaosInterpretation]] = Field(default_factory=list, alias="chaosInterpretations", description="Chaos-driven alternatives")
    meta_inference_summary: Optional[str] = Field(default="", alias="metaInferenceSummary", description="Why nodes connect - causal inferences")
    confidence_profile: Optional[Dict[str, Any]] = Field(default_factory=dict, alias="confidenceProfile", description="Self-assessment of interpretive reliability")
    divergence_log: Optional[List[str]] = Field(default_factory=list, alias="divergenceLog", description="Where chaos samples disagree")
    
    model_config = ConfigDict(
        populate_by_name=True,
        use_enum_values=True,
        validate_assignment=False,
        extra="allow"
    )


# =========================================================================
# 🌟 LAYER 3: HUMAN TRANSPARENCY (Read-Only)
# =========================================================================

class TraceLink(BaseModel):
    """Source linking for transparency"""
    source_type: Optional[str] = Field(default="shard", alias="sourceType", description="Source type: 'shard', 'node', 'pattern'")
    source_id: Optional[str] = Field(default="default", alias="sourceId", description="Source identifier")
    contribution_weight: Optional[float] = Field(default=0.5, alias="contributionWeight", description="Contribution weight (0.0-1.0)")
    
    model_config = ConfigDict(
        populate_by_name=True,
        use_enum_values=True,
        validate_assignment=False,
        extra="allow"
    )


class TransparencyLayer(BaseModel):
    """Human-readable explanations generated from structured data"""
    human_label: Optional[str] = Field(default="Cognitive State", alias="humanLabel", description="Short, intuitive name for cognitive state")
    interpretive_summary: Optional[str] = Field(default="", alias="interpretiveSummary", description="Concise explanation (≤80 words)")
    trace_links: Optional[List[TraceLink]] = Field(default_factory=list, alias="traceLinks", description="Source links for explanations")
    temporal_note: Optional[str] = Field(default="", alias="temporalNote", description="How state differs from previous snapshots")
    stability_score: Optional[float] = Field(default=0.5, alias="stabilityScore", description="Interpretation coherence (0.0-1.0)")
    ethical_disclosure: Optional[str] = Field(default="This is a probabilistic inference based on available data.", alias="ethicalDisclosure", description="Probabilistic inference disclaimer")
    
    model_config = ConfigDict(
        populate_by_name=True,
        use_enum_values=True,
        validate_assignment=False,
        extra="allow"
    )


# =========================================================================
# 🌟 LAYER 4: CROSS-DOMAIN DISCOVERY
# =========================================================================

class CrossDomainPattern(BaseModel):
    """Novel pattern spanning multiple domains"""
    name: Optional[str] = Field(default="", description="Pattern name")
    description: Optional[str] = Field(default="", description="What makes this pattern interesting")
    domains: Optional[List[str]] = Field(default_factory=list, description="Domains connected (e.g., 'work', 'personal')")
    novelty_score: Optional[float] = Field(default=0.5, alias="noveltyScore", description="How unexpected (0.0-1.0)")
    supporting_nodes: Optional[List[str]] = Field(default_factory=list, alias="supportingNodes", description="Node IDs involved")
    
    model_config = ConfigDict(
        populate_by_name=True,
        use_enum_values=True,
        validate_assignment=False,
        extra="allow"
    )


class CrossDomainCrosslink(BaseModel):
    """Suggested connection between nodes across different cognitive fields"""
    from_node: Optional[str] = Field(default="", alias="fromNode", description="Source node ID")
    to_node: Optional[str] = Field(default="", alias="toNode", description="Target node ID")
    relationship: Optional[str] = Field(default="relates_to", description="Relationship type (reinforces/contradicts/extends)")
    confidence: Optional[float] = Field(default=0.5, description="Confidence (0.0-1.0)")
    rationale: Optional[str] = Field(default="", description="Why this connection exists")
    
    model_config = ConfigDict(
        populate_by_name=True,
        use_enum_values=True,
        validate_assignment=False,
        extra="allow"
    )


class TemporalDrift(BaseModel):
    """Assessment of how patterns are evolving"""
    direction: Optional[str] = Field(default="stable", description="stable/evolving/shifting")
    description: Optional[str] = Field(default="", description="How patterns are changing")
    key_changes: Optional[List[str]] = Field(default_factory=list, alias="keyChanges", description="Specific changes observed")
    confidence: Optional[float] = Field(default=0.5, description="Confidence in assessment (0.0-1.0)")
    
    model_config = ConfigDict(
        populate_by_name=True,
        use_enum_values=True,
        validate_assignment=False,
        extra="allow"
    )


class CrossDomainLayer(BaseModel):
    """Layer 4: Cross-domain pattern discovery and novel insights"""
    cross_domain_patterns: Optional[List[CrossDomainPattern]] = Field(default_factory=list, alias="crossDomainPatterns", description="Cross-domain patterns")
    field_crosslinks: Optional[List[CrossDomainCrosslink]] = Field(default_factory=list, alias="fieldCrosslinks", description="Inter-field connections")
    temporal_drift: Optional[TemporalDrift] = Field(default_factory=TemporalDrift, alias="temporalDrift", description="Evolution assessment")
    emergent_themes: Optional[List[str]] = Field(default_factory=list, alias="emergentThemes", description="Unexpected themes discovered")
    
    model_config = ConfigDict(
        populate_by_name=True,
        use_enum_values=True,
        validate_assignment=False,
        extra="allow"
    )


# =========================================================================
# 🌟 USER PREFERENCES (Learned Over Time - Not From Layers)
# =========================================================================

class CommunicationPreference(BaseModel):
    """How user prefers to receive information"""
    tone_preference: Optional[str] = Field(default="encouraging", alias="tonePreference", description="Tone: formal, casual, encouraging, direct")
    detail_level: Optional[str] = Field(default="moderate", alias="detailLevel", description="Detail: minimal, moderate, detailed")
    response_style: Optional[str] = Field(default="conversational", alias="responseStyle", description="Style: conversational, structured, bullet_points")
    feedback_frequency: Optional[str] = Field(default="periodic", alias="feedbackFrequency", description="Frequency: immediate, periodic, on_request")
    
    model_config = ConfigDict(
        populate_by_name=True,
        use_enum_values=True,
        validate_assignment=False,
        extra="allow"
    )


class InteractionPreference(BaseModel):
    """How user prefers to interact with AI systems"""
    preferred_triggers: Optional[List[str]] = Field(default_factory=list, alias="preferredTriggers", description="Preferred interaction triggers")
    avoided_topics: Optional[List[str]] = Field(default_factory=list, alias="avoidedTopics", description="Topics to avoid")
    collaboration_style: Optional[str] = Field(default="collaborative", alias="collaborationStyle", description="Style: autonomous, collaborative, guided")
    decision_making_style: Optional[str] = Field(default="balanced", alias="decisionMakingStyle", description="Style: analytical, intuitive, balanced")
    
    model_config = ConfigDict(
        populate_by_name=True,
        use_enum_values=True,
        validate_assignment=False,
        extra="allow"
    )


class UserPreferences(BaseModel):
    """User preferences for A2A coordination"""
    communication_preferences: Optional[CommunicationPreference] = Field(default_factory=CommunicationPreference, alias="communicationPreferences")
    interaction_preferences: Optional[InteractionPreference] = Field(default_factory=InteractionPreference, alias="interactionPreferences")
    learning_preferences: Optional[Dict[str, Any]] = Field(default_factory=dict, alias="learningPreferences", description="Learning style preferences")
    adaptation_rate: Optional[float] = Field(default=0.1, alias="adaptationRate", description="How quickly preferences should evolve (0.0-1.0)")
    last_preference_update: Optional[float] = Field(default_factory=lambda: time.time(), alias="lastPreferenceUpdate", description="Last preference update")
    
    model_config = ConfigDict(
        populate_by_name=True,
        use_enum_values=True,
        validate_assignment=False,
        extra="allow"
    )


# =========================================================================
# 🌟 MAB INTEGRATION
# =========================================================================

class MABArm(BaseModel):
    """Multi-Armed Bandit arm for field optimization"""
    arm_id: Optional[str] = Field(default="arm_default", alias="armId", description="Unique arm identifier")
    parameters: Optional[Dict[str, Any]] = Field(default_factory=dict, description="Optimization parameters")
    alpha: Optional[float] = Field(default=1.0, description="Beta distribution alpha parameter")
    beta: Optional[float] = Field(default=1.0, description="Beta distribution beta parameter")
    last_selected: Optional[float] = Field(default=None, alias="lastSelected", description="Last selection timestamp")
    reward_history: Optional[List[float]] = Field(default_factory=list, alias="rewardHistory", description="Historical rewards")
    
    model_config = ConfigDict(
        populate_by_name=True,
        use_enum_values=True,
        validate_assignment=False,
        extra="allow"
    )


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
    user_id: Optional[str] = Field(default="user_default", alias="userId", description="User ID")
    field_id: Optional[str] = Field(default="field_default", description="Unique field identifier")
    
    # === FIELD STATUS AND LIFECYCLE ===
    status: Optional[FieldStatus] = Field(default=FieldStatus.active, description="Field status")
    created_at: Optional[float] = Field(default_factory=lambda: time.time(), alias="createdAt", description="Creation timestamp")
    updated_at: Optional[float] = Field(default_factory=lambda: time.time(), alias="updatedAt", description="Update timestamp")
    last_evolution: Optional[float] = Field(default=None, alias="lastEvolution", description="Last evolution timestamp")
    
    # === SOURCE TRACKING ===
    source_shard_ids: Optional[List[str]] = Field(default_factory=list, alias="sourceShardIds", description="Source shard IDs")
    source_stardust_ids: Optional[List[str]] = Field(default_factory=list, alias="sourceStardustIds", description="Source stardust IDs")
    
    # === THE FOUR LAYERS ===
    core_field: Optional[CoreField] = Field(default_factory=lambda: CoreField(), alias="coreField", description="Layer 1: Machine substrate")
    semantic_metadata: Optional[SemanticMetadata] = Field(default_factory=SemanticMetadata, alias="semanticMetadata", description="Layer 2: A2A language")
    transparency_layer: Optional[TransparencyLayer] = Field(default_factory=TransparencyLayer, alias="transparencyLayer", description="Layer 3: Human transparency")
    cross_domain_layer: Optional[CrossDomainLayer] = Field(default_factory=CrossDomainLayer, alias="crossDomainLayer", description="Layer 4: Cross-domain discovery")
    
    # === USER PREFERENCES (Learned Over Time) ===
    user_preferences: Optional[UserPreferences] = Field(default_factory=UserPreferences, alias="userPreferences", description="User preferences learned from interactions")
    
    # === MAB INTEGRATION ===
    mab_arms: Optional[List[MABArm]] = Field(default_factory=list, alias="mabArms", description="MAB optimization arms")
    optimization_strategy: Optional[str] = Field(default=None, alias="optimizationStrategy", description="Current optimization strategy")
    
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
    def create_minimal(cls, user_id: Optional[str] = None, field_id: Optional[str] = None, 
                      source_shard_ids: Optional[List[str]] = None, 
                      source_stardust_ids: Optional[List[str]] = None, **optional_data):
        """Create a minimal cognitive field with optional fields + any optional data."""
        return cls(
            user_id=user_id or "user_default",
            field_id=field_id or "field_default",
            source_shard_ids=source_shard_ids or [],
            source_stardust_ids=source_stardust_ids or [],
            **optional_data
        )


# =========================================================================
# 🌟 REQUEST/RESPONSE MODELS
# =========================================================================

class CognitiveFieldCreate(BaseModel):
    """Request model for creating a new cognitive field"""
    user_id: Optional[str] = Field(default="user_default", alias="userId", description="User ID")
    field_id: Optional[str] = Field(default="field_default", alias="fieldId", description="Field ID")
    conversation_id: Optional[str] = Field(None, alias="conversationId", description="Optional. Required for conversation-level fields, omitted for project-level fields.")
    project_id: Optional[str] = Field(None, alias="projectId", description="Required by Convex validator. Must be provided for field creation.")
    source_shard_ids: Optional[List[str]] = Field(default_factory=list, alias="sourceShardIds", description="Source shard IDs")
    source_stardust_ids: Optional[List[str]] = Field(default_factory=list, alias="sourceStardustIds", description="Source stardust IDs")
    core_field: Optional[CoreField] = Field(default_factory=lambda: CoreField(), alias="coreField", description="Core field data")
    semantic_metadata: Optional[SemanticMetadata] = Field(default_factory=SemanticMetadata, alias="semanticMetadata", description="Semantic metadata")
    transparency_layer: Optional[TransparencyLayer] = Field(default_factory=TransparencyLayer, alias="transparencyLayer", description="Transparency layer")
    cross_domain_layer: Optional[CrossDomainLayer] = Field(default_factory=CrossDomainLayer, alias="crossDomainLayer", description="Cross-domain layer")
    user_preferences: Optional[UserPreferences] = Field(default_factory=UserPreferences, alias="userPreferences", description="User preferences")
    mab_arms: Optional[List[MABArm]] = Field(default_factory=list, alias="mabArms", description="MAB arms")
    optimization_strategy: Optional[str] = Field(default=None, alias="optimizationStrategy", description="Optimization strategy")
    
    model_config = ConfigDict(
        use_enum_values=True, 
        populate_by_name=True,
        validate_assignment=False,
        extra="allow"
    )


class CognitiveFieldUpdate(BaseModel):
    """Request model for updating an existing cognitive field"""
    status: Optional[FieldStatus] = None
    core_field: Optional[CoreField] = Field(None, alias="coreField")
    semantic_metadata: Optional[SemanticMetadata] = Field(None, alias="semanticMetadata")
    transparency_layer: Optional[TransparencyLayer] = Field(None, alias="transparencyLayer")
    cross_domain_layer: Optional[CrossDomainLayer] = Field(None, alias="crossDomainLayer")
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
# 🌟 AI-GENERATED MODELS (Minimal - Following CrystalShardAI Pattern)
# =========================================================================

class FieldNodeAI(BaseModel):
    """
    AI-generated field node - ONLY semantic insights.
    Minimal structure for lightweight LLM calls.
    """
    node_id: str = Field(..., alias="nodeId", description="Unique node identifier (e.g., 'focus_routine')")
    theme: str = Field(..., description="Node theme/pattern (e.g., 'work-life integration')")
    description: str = Field(..., description="What this node represents")
    coherence: float = Field(0.5, description="Internal consistency (0.0-1.0)")
    
    model_config = ConfigDict(use_enum_values=True, populate_by_name=True)


class CognitiveFieldAI(BaseModel):
    """
    AI-generated cognitive field - contains ONLY fields that require AI analysis.
    
    Follows the proven CrystalShardAI pattern for clean separation:
    - LLM generates: Semantic insights (what patterns exist, how they connect)
    - Code generates: IDs, timestamps, embeddings, hashes, source tracking
    
    This minimal model enables lightweight Gemini 2.0 Flash calls instead of
    massive Gemini 2.5 Pro calls that fail with empty objects.
    """
    model_config = ConfigDict(use_enum_values=True, populate_by_name=True)
    
    # === CORE SEMANTIC INSIGHTS (AI-generated) ===
    field_nodes: List[FieldNodeAI] = Field(..., alias="fieldNodes", description="3-5 cognitive pattern nodes", min_length=1)
    human_label: str = Field(..., alias="humanLabel", description="Short name (e.g., 'Focused Problem Solver')")
    interpretive_summary: str = Field(..., alias="interpretiveSummary", description="Plain English summary (≤80 words)")
    
    # === OPTIONAL SEMANTIC METADATA (AI-generated if time/budget allows) ===
    abstract_dimensions: List[AbstractDimension] = Field(default_factory=list, alias="abstractDimensions", description="Psychological dimensions")
    meta_inference_summary: str = Field(default="", alias="metaInferenceSummary", description="Why nodes connect")
    
    # === FORMATION CONFIDENCE (AI self-assessment) ===
    formation_confidence: float = Field(0.7, alias="formationConfidence", description="AI confidence (0.0-1.0)")
    
    @field_validator("field_nodes")
    @classmethod
    def validate_nodes_not_empty(cls, nodes):
        """Ensure no empty node objects."""
        if not nodes:
            raise ValueError("field_nodes cannot be empty")
        for node in nodes:
            if not node.node_id or not node.theme:
                raise ValueError("field_nodes cannot contain incomplete nodes")
        return nodes


class CognitiveFieldFormationAI(CognitiveFieldAI):
    """
    DEPRECATED: Use CognitiveFieldAI instead.
    Kept for backward compatibility during migration.
    """
    # === DEPRECATED FIELDS (kept for migration) ===
    crosslinks: List[Dict[str, Any]] = Field(default_factory=list, description="DEPRECATED: Use programmatic crosslink generation")
    temporal_vector: List[float] = Field(default_factory=list, alias="temporalVector", description="DEPRECATED: Computed from embeddings")
    cross_domain_patterns: List[CrossDomainPattern] = Field(default_factory=list, alias="crossDomainPatterns", description="DEPRECATED")
    chaos_interpretations: List[ChaosInterpretation] = Field(default_factory=list, alias="chaosInterpretations", description="DEPRECATED")
    temporal_note: str = Field(default="", alias="temporalNote", description="DEPRECATED")
    stability_score: float = Field(default=0.5, alias="stabilityScore", description="DEPRECATED")
    inferred_preferences: UserPreferences = Field(default_factory=UserPreferences, alias="inferredPreferences", description="DEPRECATED")
    source_shard_ids: List[str] = Field(default_factory=list, alias="sourceShardIds", description="DEPRECATED: Pass as parameter")
    source_stardust_ids: List[str] = Field(default_factory=list, alias="sourceStardustIds", description="DEPRECATED: Pass as parameter")


class CognitiveFieldResponseAI(BaseModel):
    """Response model for cognitive field formation"""
    cognitive_field: CognitiveFieldAI = Field(..., alias="cognitiveField", description="Formed cognitive field")
    model_config = ConfigDict(use_enum_values=True, populate_by_name=True)
