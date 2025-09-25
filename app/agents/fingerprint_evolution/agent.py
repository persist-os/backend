"""
Fingerprint Evolution Agent for incremental fingerprint building.

This agent takes conversation history and gradually builds up a project fingerprint
through incremental updates, deciding when enough information has been gathered to 
create a complete fingerprint. It focuses on recent messages to make incremental
improvements rather than complete fingerprint replacements.
"""

from agno.agent import Agent
from agno.models.google import Gemini
from app.config import GOOGLE_PROJECT_ID, GOOGLE_LOCATION
from app.agents.gemini_flash_utils import get_gemini_flash_client
from app.utility.util_functions import load_prompts
from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any
import json


class EvolutionDecision(BaseModel):
    """Decision about whether to continue evolving or finalize fingerprint."""
    should_continue: bool = Field(..., description="Whether to continue gathering information")
    confidence_level: float = Field(..., ge=0.0, le=1.0, description="Confidence in current fingerprint completeness")
    confidence_increase: float = Field(..., ge=0.0, le=1.0, description="How much confidence increased in this evolution")
    missing_areas: List[str] = Field(..., description="Areas that still need more information")
    next_focus: List[str] = Field(..., description="Areas to focus on in next conversation")
    incremental_ready: bool = Field(default=True, description="Whether this evolution is ready for incremental use")
    reasoning: str = Field(..., description="Reasoning for the decision")


class FingerprintEvolution(BaseModel):
    """Evolution of project fingerprint based on conversation insights."""
    
    # Core Identity (can be updated)
    name: Optional[str] = Field(None, description="Project name")
    description: Optional[str] = Field(None, description="Project description")
    
    # AI-Discovered Project Nature (evolving)
    domain: Optional[str] = Field(None, description="Project domain")
    complexity_level: Optional[int] = Field(None, ge=1, le=10, description="Project complexity")
    collaboration_style: Optional[str] = Field(None, description="Collaboration style")
    time_horizon: Optional[str] = Field(None, description="Time horizon")
    
    # AI-Generated Project Archetype (evolving)
    primary_pattern: Optional[str] = Field(None, description="Primary working pattern")
    working_style: List[str] = Field(default_factory=list, description="Working style preferences")
    decision_making: Optional[str] = Field(None, description="Decision-making approach")
    energy_patterns: Optional[str] = Field(None, description="Energy patterns")
    
    # Intentions (evolving)
    core_intention: Optional[str] = Field(None, description="Core intention")
    success_vision: Optional[str] = Field(None, description="Success vision")
    value_creation: Optional[str] = Field(None, description="Value creation")
    personal_growth: List[str] = Field(default_factory=list, description="Personal growth areas")
    
    # Dynamic Timeline (evolving)
    natural_rhythm: Optional[str] = Field(None, description="Natural work rhythm")
    key_phases: List[Dict[str, Any]] = Field(default_factory=list, description="Key phases")
    flexibility_preference: Optional[str] = Field(None, description="Flexibility preference")
    
    # Output Desires (evolving)
    tangible_deliverables: List[str] = Field(default_factory=list, description="Tangible deliverables")
    intangible_benefits: List[str] = Field(default_factory=list, description="Intangible benefits")
    measurement_approach: Optional[str] = Field(None, description="Measurement approach")
    sharing_intention: Optional[str] = Field(None, description="Sharing intention")
    
    # Interface Preferences (evolving)
    cognitive_load_preference: Optional[str] = Field(None, description="Cognitive load preference")
    information_density: Optional[str] = Field(None, description="Information density")
    motivation_style: List[str] = Field(default_factory=list, description="Motivation styles")
    feedback_frequency: Optional[str] = Field(None, description="Feedback frequency")
    
    # Evolution Intelligence (evolving)
    learning_sensitivity: Optional[float] = Field(None, ge=1, le=10, description="Learning sensitivity")
    change_triggers: List[Dict[str, Any]] = Field(default_factory=list, description="Change triggers")
    stability_zones: List[str] = Field(default_factory=list, description="Stability zones")
    growth_edges: List[str] = Field(default_factory=list, description="Growth edges")
    
    # AI Agent Coordination (evolving)
    morning_persona: Optional[Dict[str, str]] = Field(None, description="Morning persona")
    evening_persona: Optional[Dict[str, str]] = Field(None, description="Evening persona")
    event_triggers: List[Dict[str, Any]] = Field(default_factory=list, description="Event triggers")
    
    # AI Prompt Generation (evolving)
    base_personality: Optional[str] = Field(None, description="Base personality")
    project_voice: Optional[str] = Field(None, description="Project voice")
    question_generation_style: Optional[str] = Field(None, description="Question generation style")
    suggestion_approach: Optional[str] = Field(None, description="Suggestion approach")
    clarification_method: Optional[str] = Field(None, description="Clarification method")
    
    # Dynamic Intelligence Fields (evolving)
    dynamic_dimensions: List[Dict[str, Any]] = Field(default_factory=list, description="Dynamic dimensions")
    
    # Contextual Awareness (evolving)
    user_constraints: List[str] = Field(default_factory=list, description="User constraints")
    external_dependencies: List[str] = Field(default_factory=list, description="External dependencies")
    support_systems: List[str] = Field(default_factory=list, description="Support systems")
    potential_obstacles: List[str] = Field(default_factory=list, description="Potential obstacles")
    
    # Evolution metadata
    evolution_trigger: str = Field(..., description="What triggered this evolution")
    confidence_score: float = Field(..., ge=0.0, le=1.0, description="Confidence in this evolution")
    confidence_progression: float = Field(..., ge=0.0, le=1.0, description="How much confidence has increased from previous state")
    reasoning: str = Field(..., description="Reasoning for this evolution")
    learning_captured: str = Field(..., description="What was learned from recent conversation messages")
    incremental_updates: List[str] = Field(default_factory=list, description="Specific incremental updates made to existing fields")
    new_insights: List[str] = Field(default_factory=list, description="New insights gained from recent messages")
    fields_improved: List[str] = Field(default_factory=list, description="Existing fields that were refined or improved")
    decision: EvolutionDecision = Field(..., description="Decision about continuing evolution")


def create_fingerprint_evolution_agent(context: Optional[Dict[str, Any]] = None) -> Agent:
    """Create and configure the Fingerprint Evolution Agent."""
    
    # Load prompts for the agent
    prompts = load_prompts(type="fingerprint_evolution")
    
    # Initialize Gemini client
    client = get_gemini_flash_client()
    
    return Agent(
        name="Fingerprint Evolution Agent",
        model=Gemini(
            id="gemini-2.0-flash",
            vertexai=True,
            project_id=GOOGLE_PROJECT_ID,
            location=GOOGLE_LOCATION,
            client=client
        ),
        description=prompts["description"],
        instructions=prompts["instructions"],
        output_schema=FingerprintEvolution,
        parse_response=True,
        add_datetime_to_context=True,
        debug_mode=False,
        dependencies=context or {},
        add_dependencies_to_context=True
    )


# Create the agent instance with no default context
fingerprint_evolution_agent = create_fingerprint_evolution_agent()
