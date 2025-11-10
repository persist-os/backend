"""
Intelligence Entity Models - Pure data models for entity system

Extracted from the entity system to provide clean data models separate from business logic.
These models are used by both Crystal and Stardust entity systems.

Related models:
- Crystal models: crystal_models.py
- Stardust models: stardust_models.py
- Dam models: crystal_dam_models.py
"""

from typing import Optional, Dict, Any
from pydantic import BaseModel, Field
from enum import Enum


# ============================================================================
# LIFECYCLE STAGE ENUM
# ============================================================================

class LifecycleStage(str, Enum):
    """
    Reference lifecycle stages for entity system internal logic.
    
    NOTE: This enum is for ENTITY SYSTEM PROCESSING ONLY (consolidation, lifecycle management).
    Actual lifecycle_stage fields in data models (Stardust, Crystal) are FLEXIBLE STRINGS
    to allow LLM-driven evolution beyond these predefined stages.
    
    Common LLM-generated stages:
    - embryo: Just detected, minimal evidence
    - juvenile: Growing evidence, gaining strength  
    - mature: Strong evidence, ready for next step
    - ghost: (Stardust) Ready for user review before project creation
    - transcendent: Graduated/promoted (Crystal=active, Stardust=project)
    - archived: User dismissed or outdated
    
    LLM can create additional stages as needed for specific contexts.
    """
    embryo = "embryo"
    juvenile = "juvenile"
    mature = "mature"
    ghost = "ghost"
    transcendent = "transcendent"
    archived = "archived"


# ============================================================================
# CONSOLIDATION MODELS
# ============================================================================

class ConsolidationResult(BaseModel):
    """
    Structured result from LLM consolidation check.
    
    Used by ConsolidationAgent to determine if two intelligence entities
    (crystals or stardust) represent the same concept and should be merged.
    """
    is_duplicate: bool = Field(
        description="Whether entities represent the same concept"
    )
    confidence: float = Field(
        ge=0.0, 
        le=1.0, 
        description="Confidence score in this determination"
    )
    reasoning: str = Field(
        description="Brief explanation of the decision"
    )
    consolidated_name: Optional[str] = Field(
        None, 
        description="Suggested merged name if duplicate"
    )
    consolidated_description: Optional[str] = Field(
        None, 
        description="Suggested merged description if duplicate"
    )
    suggested_stage: Optional[str] = Field(
        None, 
        description="Suggested lifecycle stage after consolidation"
    )


# ============================================================================
# ENTITY PROCESSING RESULT MODELS
# ============================================================================

class EntityProcessingResult(BaseModel):
    """
    Result of processing intelligence entities through the pipeline.
    
    Used by EntityProcessor to return processing outcomes.
    """
    created_ids: list[str] = Field(
        default_factory=list,
        description="IDs of newly created entities"
    )
    updated_ids: list[str] = Field(
        default_factory=list,
        description="IDs of updated entities"
    )
    created_count: int = Field(
        default=0,
        description="Count of created entities"
    )
    updated_count: int = Field(
        default=0,
        description="Count of updated entities"
    )
    consolidation_rate: float = Field(
        default=0.0,
        ge=0.0,
        le=1.0,
        description="Percentage of candidates that were consolidated (0-1)"
    )
    stage_transitions: Dict[str, str] = Field(
        default_factory=dict,
        description="Map of entity_id to stage transition string (e.g., 'embryo → juvenile')"
    )
    entity_type: str = Field(
        default="",
        description="Type of entities processed: 'crystal' or 'stardust'"
    )


class ConsolidationBatchResult(BaseModel):
    """
    Result of consolidating a batch of entity candidates with existing entities.
    
    Used by ConsolidationEngine to return batch consolidation outcomes.
    """
    created: list[Any] = Field(
        default_factory=list,
        description="New entities to create (not duplicates)"
    )
    updated: list[Any] = Field(
        default_factory=list,
        description="Existing entities that absorbed others"
    )
    absorbed: list[Any] = Field(
        default_factory=list,
        description="Entities that were absorbed (marked for deletion)"
    )
    consolidation_rate: float = Field(
        default=0.0,
        ge=0.0,
        le=1.0,
        description="Percentage of candidates that were consolidated (0-1)"
    )


# ============================================================================
# LIFECYCLE MANAGEMENT MODELS
# ============================================================================

class LifecycleTransitionRecommendation(BaseModel):
    """
    LLM recommendation for lifecycle stage transition.
    
    Used by LifecycleManager to determine optimal lifecycle stage.
    """
    recommended_stage: LifecycleStage = Field(
        description="Recommended lifecycle stage"
    )
    confidence_in_recommendation: float = Field(
        ge=0.0,
        le=1.0,
        description="Confidence in this recommendation"
    )
    reasoning: str = Field(
        description="Explanation of why this stage is recommended"
    )
    should_transition: bool = Field(
        description="Whether to actually transition to this stage"
    )


# ============================================================================
# ENTITY FILTER/QUERY MODELS
# ============================================================================

class EntityFilters(BaseModel):
    """
    Filters for querying intelligence entities.
    
    Used when fetching entities from storage with specific criteria.
    """
    lifecycle_stage: Optional[LifecycleStage] = Field(
        None,
        description="Filter by lifecycle stage"
    )
    min_confidence: Optional[float] = Field(
        None,
        ge=0.0,
        le=1.0,
        description="Minimum confidence score"
    )
    evidence_strength: Optional[str] = Field(
        None,
        description="Filter by evidence strength: weak/moderate/strong"
    )
    include_promoted: bool = Field(
        default=False,
        description="Include promoted/transcendent entities"
    )
    include_archived: bool = Field(
        default=False,
        description="Include archived entities"
    )
    limit: Optional[int] = Field(
        None,
        gt=0,
        description="Maximum number of results"
    )


# ============================================================================
# ENTITY STATISTICS MODELS
# ============================================================================

class EntityStatistics(BaseModel):
    """
    Statistics about intelligence entities for a user.
    
    Used for analytics and monitoring entity system health.
    """
    total_count: int = Field(
        default=0,
        description="Total number of entities"
    )
    by_stage: Dict[str, int] = Field(
        default_factory=dict,
        description="Count by lifecycle stage"
    )
    by_evidence_strength: Dict[str, int] = Field(
        default_factory=dict,
        description="Count by evidence strength"
    )
    avg_confidence: float = Field(
        default=0.0,
        ge=0.0,
        le=1.0,
        description="Average confidence score"
    )
    avg_source_count: float = Field(
        default=0.0,
        description="Average number of sources per entity"
    )
    promoted_count: int = Field(
        default=0,
        description="Count of promoted entities"
    )
    archived_count: int = Field(
        default=0,
        description="Count of archived entities"
    )

