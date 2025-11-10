"""
Layer-Specific Response Models for Cognitive Field Formation

Each layer has a focused Pydantic model for its specific output:
- Layer 1: Core field nodes and basic structure
- Layer 2: Semantic enrichment (abstract dimensions, meta-inference)
- Layer 3: Transparency and traceability (trace links, audit trail)
- Layer 4: Cross-domain patterns and emergent insights
"""

from pydantic import BaseModel, Field, ConfigDict, field_validator
from typing import List, Optional, Dict, Any
from enum import Enum


# ==============================================================================
# LAYER 1: CORE FIELD FORMATION
# ==============================================================================

class CoreFieldNodeAI(BaseModel):
    """AI-generated core field node - fundamental cognitive pattern."""
    node_id: str = Field(..., alias="nodeId", description="Unique node identifier (e.g., 'focus_routine')")
    theme: str = Field(..., description="Node theme/category")
    description: str = Field(..., description="Specific pattern observed")
    coherence: float = Field(..., description="Evidence strength (0.0-1.0)", ge=0.0, le=1.0)
    evidence_shard_ids: List[str] = Field(..., alias="evidenceShardIds", description="Representative shard IDs", min_length=1)
    
    model_config = ConfigDict(use_enum_values=True, populate_by_name=True)


class CoreFieldCrosslinkAI(BaseModel):
    """Connection between core field nodes."""
    source_node: str = Field(..., alias="sourceNode", description="Source node ID")
    target_node: str = Field(..., alias="targetNode", description="Target node ID")
    relationship_type: str = Field(..., alias="relationshipType", description="Type of relationship")
    weight: float = Field(..., description="Connection strength (0.0-1.0)", ge=0.0, le=1.0)
    confidence: float = Field(..., description="Confidence in connection (0.0-1.0)", ge=0.0, le=1.0)
    
    model_config = ConfigDict(use_enum_values=True, populate_by_name=True)


class Layer1CoreFieldOutput(BaseModel):
    """Layer 1 output: Core cognitive patterns."""
    field_nodes: List[CoreFieldNodeAI] = Field(..., alias="fieldNodes", description="Core patterns", min_length=1)
    crosslinks: List[CoreFieldCrosslinkAI] = Field(default_factory=list, description="Node connections")
    human_label: str = Field(..., alias="humanLabel", description="Short descriptive name")
    interpretive_summary: str = Field(..., alias="interpretiveSummary", description="Summary of cognitive patterns")
    
    model_config = ConfigDict(use_enum_values=True, populate_by_name=True)
    
    @field_validator("field_nodes")
    @classmethod
    def validate_nodes_not_empty(cls, nodes):
        """Ensure all nodes are properly populated."""
        if not nodes or len(nodes) < 1:
            raise ValueError("Must have at least 1 field node")
        for node in nodes:
            if not node.node_id or not node.theme or not node.description:
                raise ValueError("All field nodes must be fully populated")
        return nodes


class Layer1ResponseAI(BaseModel):
    """Response wrapper for Layer 1."""
    core_field: Layer1CoreFieldOutput = Field(..., alias="coreField")
    
    model_config = ConfigDict(use_enum_values=True, populate_by_name=True)


# ==============================================================================
# LAYER 2: SEMANTIC ENRICHMENT
# ==============================================================================

class AbstractDimensionAI(BaseModel):
    """Psychological dimension explaining patterns."""
    name: str = Field(..., description="Dimension name (e.g., 'autonomy_vs_connection')")
    description: str = Field(..., description="What this dimension represents")
    score: float = Field(..., description="Position on dimension (-1.0 to 1.0)", ge=-1.0, le=1.0)
    influence_nodes: List[str] = Field(..., alias="influenceNodes", description="Node IDs influenced", min_length=1)
    confidence: float = Field(..., description="Confidence in dimension (0.0-1.0)", ge=0.0, le=1.0)
    
    model_config = ConfigDict(use_enum_values=True, populate_by_name=True)


class Layer2SemanticOutput(BaseModel):
    """Layer 2 output: Interpretive depth."""
    abstract_dimensions: List[AbstractDimensionAI] = Field(..., alias="abstractDimensions", description="Psychological dimensions", min_length=1)
    meta_inference_summary: str = Field(..., alias="metaInferenceSummary", description="Why patterns connect")
    formation_confidence: float = Field(..., alias="formationConfidence", description="Overall confidence (0.0-1.0)", ge=0.0, le=1.0)
    reasoning: str = Field(..., description="Why these dimensions were chosen")
    
    model_config = ConfigDict(use_enum_values=True, populate_by_name=True)


class Layer2ResponseAI(BaseModel):
    """Response wrapper for Layer 2."""
    semantic_enrichment: Layer2SemanticOutput = Field(..., alias="semanticEnrichment")
    
    model_config = ConfigDict(use_enum_values=True, populate_by_name=True)


# ==============================================================================
# LAYER 3: TRANSPARENCY & TRACEABILITY
# ==============================================================================

class TraceLinkAI(BaseModel):
    """Detailed source trace for a field node."""
    node_id: str = Field(..., alias="nodeId", description="Field node ID")
    source_shard_ids: List[str] = Field(..., alias="sourceShardIds", description="Representative shard IDs", min_length=1)
    source_stardust_ids: List[str] = Field(default_factory=list, alias="sourceStardustIds", description="Stardust IDs")
    confidence: float = Field(..., description="Confidence in mapping (0.0-1.0)", ge=0.0, le=1.0)
    temporal_context: str = Field(..., alias="temporalContext", description="When first observed")
    contribution_breakdown: Dict[str, float] = Field(..., alias="contributionBreakdown", description="Shard contributors")
    
    model_config = ConfigDict(use_enum_values=True, populate_by_name=True)


class FormationMetadataAI(BaseModel):
    """Audit trail metadata."""
    sources_used: Dict[str, int] = Field(..., alias="sourcesUsed", description="Count by type (shards, stardust)")
    temporal_span_days: int = Field(..., alias="temporalSpanDays", description="Days spanned by sources")
    formation_method: str = Field(..., alias="formationMethod", description="Formation approach used")
    quality_scores: Dict[str, float] = Field(..., alias="qualityScores", description="Layer-wise quality metrics")
    
    model_config = ConfigDict(use_enum_values=True, populate_by_name=True)


class Layer3TransparencyOutput(BaseModel):
    """Layer 3 output: Complete audit trail."""
    trace_links: List[TraceLinkAI] = Field(..., alias="traceLinks", description="Source mappings for all nodes", min_length=1)
    formation_metadata: FormationMetadataAI = Field(..., alias="formationMetadata", description="Formation audit data")
    temporal_note: str = Field(..., alias="temporalNote", description="Temporal evolution note")
    stability_assessment: str = Field(..., alias="stabilityAssessment", description="Stability analysis")
    
    model_config = ConfigDict(use_enum_values=True, populate_by_name=True)


class Layer3ResponseAI(BaseModel):
    """Response wrapper for Layer 3."""
    transparency: Layer3TransparencyOutput = Field(...)
    
    model_config = ConfigDict(use_enum_values=True, populate_by_name=True)


# ==============================================================================
# LAYER 4: CROSS-DOMAIN PATTERN DISCOVERY
# ==============================================================================

class CrossDomainPatternAI(BaseModel):
    """Novel pattern spanning multiple domains."""
    name: str = Field(..., description="Pattern name")
    description: str = Field(..., description="What makes this pattern interesting")
    domains: List[str] = Field(..., description="Domains connected (e.g., 'work', 'personal')", min_length=1)
    novelty_score: float = Field(..., alias="noveltyScore", description="How unexpected (0.0-1.0)", ge=0.0, le=1.0)
    supporting_nodes: List[str] = Field(..., alias="supportingNodes", description="Node IDs involved", min_length=1)
    
    model_config = ConfigDict(use_enum_values=True, populate_by_name=True)


class FieldCrosslinkAI(BaseModel):
    """Suggested connection between cognitive fields."""
    from_node: str = Field(..., alias="fromNode", description="Source node ID")
    to_node: str = Field(..., alias="toNode", description="Target node ID")
    relationship: str = Field(..., description="Relationship type (reinforces/contradicts/extends)")
    confidence: float = Field(..., description="Confidence (0.0-1.0)", ge=0.0, le=1.0)
    rationale: str = Field(..., description="Why this connection exists")
    
    model_config = ConfigDict(use_enum_values=True, populate_by_name=True)


class TemporalDriftAI(BaseModel):
    """Assessment of how patterns are evolving."""
    direction: str = Field(..., description="stable/evolving/shifting")
    description: str = Field(..., description="How patterns are changing")
    key_changes: List[str] = Field(..., alias="keyChanges", description="Specific changes observed", min_length=1)
    confidence: float = Field(..., description="Confidence in assessment (0.0-1.0)", ge=0.0, le=1.0)
    
    model_config = ConfigDict(use_enum_values=True, populate_by_name=True)


class Layer4CrossDomainOutput(BaseModel):
    """Layer 4 output: Novel insights and connections."""
    cross_domain_patterns: List[CrossDomainPatternAI] = Field(..., alias="crossDomainPatterns", description="Cross-domain patterns")
    field_crosslinks: List[FieldCrosslinkAI] = Field(default_factory=list, alias="fieldCrosslinks", description="Inter-field connections")
    temporal_drift: TemporalDriftAI = Field(..., alias="temporalDrift", description="Evolution assessment")
    emergent_themes: List[str] = Field(default_factory=list, alias="emergentThemes", description="Unexpected themes discovered")
    
    model_config = ConfigDict(use_enum_values=True, populate_by_name=True)


class Layer4ResponseAI(BaseModel):
    """Response wrapper for Layer 4."""
    cross_domain: Layer4CrossDomainOutput = Field(..., alias="crossDomain")
    
    model_config = ConfigDict(use_enum_values=True, populate_by_name=True)


# ==============================================================================
# LAYER 5: USER PREFERENCES (LLM-Generated)
# ==============================================================================

class CommunicationPreferenceAI(BaseModel):
    """User's communication style preferences."""
    tone_preference: str = Field(..., alias="tonePreference", description="Preferred communication tone")
    detail_level: str = Field(..., alias="detailLevel", description="Preferred level of detail")
    response_style: str = Field(..., alias="responseStyle", description="Preferred response format")
    feedback_frequency: str = Field(..., alias="feedbackFrequency", description="How often user wants feedback")
    
    model_config = ConfigDict(use_enum_values=True, populate_by_name=True)


class InteractionPreferenceAI(BaseModel):
    """User's interaction preferences."""
    preferred_triggers: List[str] = Field(default_factory=list, alias="preferredTriggers", description="When user wants AI to engage")
    avoided_topics: List[str] = Field(default_factory=list, alias="avoidedTopics", description="Topics to avoid")
    collaboration_style: str = Field(..., alias="collaborationStyle", description="How user prefers to collaborate")
    decision_making_style: str = Field(..., alias="decisionMakingStyle", description="User's decision-making approach")
    
    model_config = ConfigDict(use_enum_values=True, populate_by_name=True)


class Layer5UserPreferencesOutput(BaseModel):
    """Layer 5 output: User preferences learned from interactions."""
    communication_preferences: CommunicationPreferenceAI = Field(..., alias="communicationPreferences")
    interaction_preferences: InteractionPreferenceAI = Field(..., alias="interactionPreferences")
    learning_preferences: Dict[str, Any] = Field(default_factory=dict, alias="learningPreferences", description="Domain-specific learning preferences")
    adaptation_rate: float = Field(..., alias="adaptationRate", description="How quickly to adapt (0.0-1.0)", ge=0.0, le=1.0)
    confidence: float = Field(..., description="Confidence in preferences (0.0-1.0)", ge=0.0, le=1.0)
    
    model_config = ConfigDict(use_enum_values=True, populate_by_name=True)


class Layer5ResponseAI(BaseModel):
    """Response wrapper for Layer 5."""
    user_preferences: Layer5UserPreferencesOutput = Field(..., alias="userPreferences")
    
    model_config = ConfigDict(use_enum_values=True, populate_by_name=True)


# ==============================================================================
# COMBINED RESULT
# ==============================================================================

class LayeredFormationResult(BaseModel):
    """Complete result from all five layers."""
    layer_1_core: Optional[Layer1CoreFieldOutput] = Field(None, alias="layer1Core")
    layer_2_semantic: Optional[Layer2SemanticOutput] = Field(None, alias="layer2Semantic")
    layer_3_transparency: Optional[Layer3TransparencyOutput] = Field(None, alias="layer3Transparency")
    layer_4_cross_domain: Optional[Layer4CrossDomainOutput] = Field(None, alias="layer4CrossDomain")
    layer_5_user_preferences: Optional[Layer5UserPreferencesOutput] = Field(None, alias="layer5UserPreferences")
    
    success: bool = Field(default=False, description="Overall success")
    errors_by_layer: Dict[int, Optional[str]] = Field(default_factory=dict, alias="errorsByLayer", description="Errors encountered")
    processing_time_seconds: float = Field(default=0.0, alias="processingTimeSeconds", description="Total processing time")
    
    model_config = ConfigDict(use_enum_values=True, populate_by_name=True)

