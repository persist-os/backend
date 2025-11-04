"""
Project Discovery Models

Complete Pydantic models matching the Convex schema exactly.
Based on heycontent-web/convex/schema.ts project_fingerprints table.
"""

from pydantic import BaseModel, Field
from typing import Optional, Dict, Any, List, Union
from enum import Enum


# ============================================================================
# NESTED OBJECT MODELS - Following Convex schema structure exactly
# ============================================================================

class KeyPhase(BaseModel):
    """Key phase in project timeline."""
    name: str = Field(..., description="Phase name")
    essence: str = Field(..., description="What this phase is really about") 
    estimated_duration: str = Field(..., description="Estimated time for this phase")
    readiness_indicators: List[str] = Field(default_factory=list, description="When to move to next phase")


class ChangeTrigger(BaseModel):
    """Evolution change trigger configuration."""
    condition_type: str = Field(..., description="Type of condition that triggers change")
    threshold: float = Field(..., description="Threshold value for trigger")
    response_style: str = Field(..., description="How to respond when triggered")


class MorningPersona(BaseModel):
    """Morning AI persona configuration."""
    energy_match: str = Field(..., description="Matches user's morning energy")
    focus_style: str = Field(..., description="How to help user start days")
    preparation_depth: str = Field(..., description="Level of preparation detail")


class EveningPersona(BaseModel):
    """Evening AI persona configuration."""
    reflection_approach: str = Field(..., description="How user processes")
    consolidation_style: str = Field(..., description="How to consolidate learning")
    transition_support: str = Field(..., description="Help with day-to-night shift")


class EventTrigger(BaseModel):
    """Event trigger configuration for AI coordination."""
    trigger_pattern: str = Field(..., description="Pattern that triggers event")
    response_personality: str = Field(..., description="Personality for response")
    coordination_rules: List[str] = Field(default_factory=list, description="Rules for coordination")


class DynamicDimension(BaseModel):
    """Dynamic crystal_intelligence dimension."""
    dimension_name: str = Field(..., description="Name of dimension")
    dimension_type: str = Field(..., description="Type: progress_tracker, quality_metric, decision_point, resource_monitor")
    measurement_approach: str = Field(..., description="How to measure this dimension")
    evolution_sensitivity: float = Field(..., ge=0.0, le=10.0, description="Sensitivity to evolution 0-10")
    ui_representation: str = Field(..., description="How to show this in UI")


# ============================================================================
# CORE FINGERPRINT MODEL - Matches Convex schema exactly
# ============================================================================

class ProjectFingerprint(BaseModel):
    """
    Complete project fingerprint model matching Convex schema.
    
    Universal AI project crystal_intelligence with all fields from the Convex table.
    Each field is Optional to allow gradual discovery during conversations.
    """
    
    # Core Identity
    projectId: Optional[str] = Field(None, description="Project ID")
    userId: str = Field(..., description="User ID")
    name: str = Field(..., description="Fingerprint name")
    description: Optional[str] = Field(None, description="Fingerprint description")
    
    # AI-Discovered Project Nature (flattened for AI searchability)
    domain: Optional[str] = Field(None, description="academic, creative, business, skill_development")
    complexity_level: Optional[float] = Field(None, ge=0.0, le=10.0, description="0-10 scale")
    collaboration_style: Optional[str] = Field(None, description="solo, small_team, large_group, community")
    time_horizon: Optional[str] = Field(None, description="sprint, project, journey, lifestyle")
    
    # AI-Generated Project Archetype (flattened)
    primary_pattern: Optional[str] = Field(None, description="iterative_creator, systematic_builder, exploratory_learner")
    working_style: Optional[List[str]] = Field(None, description="Array of working style preferences")
    decision_making: Optional[str] = Field(None, description="How user approaches choices")
    energy_patterns: Optional[str] = Field(None, description="When/how user works best")
    
    # Intentions (User + AI refined)
    core_intention: Optional[str] = Field(None, description="The deep why")
    success_vision: Optional[str] = Field(None, description="What success looks/feels like")
    value_creation: Optional[str] = Field(None, description="What this creates for user/world")
    personal_growth: Optional[List[str]] = Field(None, description="How user wants to evolve through this")
    
    # Dynamic Timeline (AI suggests, user refines)
    natural_rhythm: Optional[str] = Field(None, description="daily, weekly, monthly, seasonal, milestone_driven")
    key_phases: Optional[List[KeyPhase]] = Field(None, description="Project phases")
    flexibility_preference: Optional[str] = Field(None, description="structured, adaptive, emergent")
    
    # Output Desires (AI helps articulate)
    tangible_deliverables: Optional[List[str]] = Field(None, description="Concrete project outputs")
    intangible_benefits: Optional[List[str]] = Field(None, description="Non-tangible benefits")
    measurement_approach: Optional[str] = Field(None, description="How user wants to track progress")
    sharing_intention: Optional[str] = Field(None, description="private, selective, public, community")
    
    # Interface Preferences (AI learns from behavior)
    cognitive_load_preference: Optional[str] = Field(None, description="minimal, rich, customizable")
    information_density: Optional[str] = Field(None, description="focused, contextual, comprehensive")
    motivation_style: Optional[List[str]] = Field(None, description="What keeps user engaged")
    feedback_frequency: Optional[str] = Field(None, description="How often user wants check-ins")
    
    # Evolution Intelligence
    learning_sensitivity: Optional[float] = Field(None, ge=0.0, le=10.0, description="How quickly to adapt 0-10")
    change_triggers: Optional[List[ChangeTrigger]] = Field(None, description="Evolution triggers")
    stability_zones: Optional[List[str]] = Field(None, description="What should rarely change")
    growth_edges: Optional[List[str]] = Field(None, description="What should evolve actively")
    
    # AI Agent Coordination
    morning_persona: Optional[MorningPersona] = Field(None, description="Morning AI persona")
    evening_persona: Optional[EveningPersona] = Field(None, description="Evening AI persona")
    event_triggers: Optional[List[EventTrigger]] = Field(None, description="Event-based triggers")
    
    # AI Prompt Generation
    base_personality: Optional[str] = Field(None, description="Derived from user persona")
    project_voice: Optional[str] = Field(None, description="How AI should talk about THIS project")
    question_generation_style: Optional[str] = Field(None, description="Style for generating questions")
    suggestion_approach: Optional[str] = Field(None, description="Approach for suggestions")
    clarification_method: Optional[str] = Field(None, description="Method for clarifications")
    
    # Dynamic Intelligence Fields (AI-generated based on project)
    dynamic_dimensions: Optional[List[DynamicDimension]] = Field(None, description="Dynamic crystal_intelligence dimensions")
    
    # Contextual Awareness
    user_constraints: Optional[List[str]] = Field(None, description="Time, resources, skills")
    external_dependencies: Optional[List[str]] = Field(None, description="External dependencies")
    support_systems: Optional[List[str]] = Field(None, description="Available support systems")
    potential_obstacles: Optional[List[str]] = Field(None, description="Potential obstacles")
    
    # Metadata
    created_at: Optional[float] = Field(None, description="Creation timestamp")
    intelligence_version: Optional[str] = Field(None, description="Intelligence version")
    status: Optional[str] = Field(None, description="discovering, active, evolving, completing, archived")


# ============================================================================
# FIELD UPDATE MODELS - For live discovery
# ============================================================================

class FingerprintFieldUpdate(BaseModel):
    """Represents a single field update for fingerprint."""
    field: str = Field(..., description="Field name to update")
    value: Union[str, int, float, bool, List[str], Dict[str, Any]] = Field(..., description="New field value")
    confidence: Optional[float] = Field(None, ge=0.0, le=1.0, description="Confidence score 0-1")
    reasoning: Optional[str] = Field(None, description="Why this field was extracted")


# ============================================================================
# REQUEST/RESPONSE MODELS - Frontend API contract
# ============================================================================

class ProjectDiscoveryRequest(BaseModel):
    """
    Project discovery request matching frontend exactly.
    
    Based on frontend logs and route.ts analysis:
    - user_id: string (required)
    - query: string (required) 
    - content_context: object (optional)
    - project_name: string (optional)
    - is_first_message: boolean (optional)
    - session_id: string (optional)
    - project_description: string (optional)
    - skip_discovery: boolean (optional) - NEW: Skip conversation, create immediately
    """
    user_id: str = Field(..., min_length=1, description="User ID from auth")
    query: str = Field(..., min_length=1, max_length=10000, description="User's message/question")
    
    # Optional project context
    content_context: Optional[Dict[str, Any]] = Field(None, description="Project context data")
    project_name: Optional[str] = Field(None, description="Name of the project")
    project_description: Optional[str] = Field(None, description="Project description")
    
    # Optional session management  
    is_first_message: Optional[bool] = Field(False, description="Whether this is the first message")
    session_id: Optional[str] = Field(None, description="Session ID for conversation continuity")
    
    # NEW: Quick creation mode (Task 3, Phase 3)
    skip_discovery: Optional[bool] = Field(False, description="Skip discovery conversation, create project immediately from description")


class ProjectDiscoveryResponse(BaseModel):
    """
    Project discovery response matching frontend expectations.
    
    Based on route.ts error response and expected format:
    - response: string (required) - The AI response
    - status: string (required) - success/error
    - session_id: string (required) - Session identifier
    - user_message: string (required) - Echo of user input
    - suggestions: array (required) - Follow-up suggestions
    - metadata: object (required) - Additional data
    """
    response: str = Field(..., description="AI assistant response")
    status: str = Field(..., description="Response status: success/error") 
    session_id: str = Field(..., description="Session identifier")
    user_message: str = Field(..., description="Echo of user's input")
    suggestions: List[str] = Field(default_factory=list, description="Follow-up question suggestions")
    metadata: Dict[str, Any] = Field(default_factory=dict, description="Additional response metadata")


# ============================================================================
# AGENT CONTEXT MODELS - Internal processing
# ============================================================================

class DiscoveryAgentContext(BaseModel):
    """Context passed to discovery agent."""
    user_id: str
    session_id: str
    project_id: Optional[str] = None
    project_name: Optional[str] = None
    project_description: Optional[str] = None
    current_fingerprint: Optional[ProjectFingerprint] = None
    is_first_message: bool = False
    conversation_history: List[Dict[str, str]] = Field(default_factory=list)


class ExtractionAgentContext(BaseModel):
    """Context passed to extraction agent."""
    user_id: str
    project_id: str
    project_name: Optional[str] = None
    current_fingerprint: Optional[ProjectFingerprint] = None
    conversation_history: List[Dict[str, str]] = Field(default_factory=list)
    latest_exchange: Dict[str, str] = Field(..., description="User message + AI response")


# ============================================================================
# FIELD MAPPING - For extraction validation
# ============================================================================

# All valid fingerprint fields that can be extracted (MUST match Convex schema exactly)
VALID_FINGERPRINT_FIELDS = {
    # Core Identity (from Convex schema)
    "name", "description",
    
    # AI-Discovered Project Nature
    "domain", "complexity_level", "collaboration_style", "time_horizon",
    
    # AI-Generated Project Archetype  
    "primary_pattern", "working_style", "decision_making", "energy_patterns",
    
    # Intentions (User + AI refined)
    "core_intention", "success_vision", "value_creation", "personal_growth",
    
    # Dynamic Timeline
    "natural_rhythm", "key_phases", "flexibility_preference",
    
    # Output Desires
    "tangible_deliverables", "intangible_benefits", "measurement_approach", "sharing_intention",
    
    # Interface Preferences
    "cognitive_load_preference", "information_density", "motivation_style", "feedback_frequency",
    
    # Evolution Intelligence
    "learning_sensitivity", "change_triggers", "stability_zones", "growth_edges",
    
    # AI Agent Coordination
    "morning_persona", "evening_persona", "event_triggers",
    
    # AI Prompt Generation
    "base_personality", "project_voice", "question_generation_style", "suggestion_approach", "clarification_method",
    
    # Dynamic Intelligence Fields
    "dynamic_dimensions",
    
    # Contextual Awareness
    "user_constraints", "external_dependencies", "support_systems", "potential_obstacles",
    
    # Metadata (though these are usually auto-managed)
    "status", "intelligence_version"
}


def validate_field_name(field_name: str) -> bool:
    """Validate that a field name is valid for fingerprint extraction."""
    return field_name in VALID_FINGERPRINT_FIELDS