"""
Agent Registry - Centralized agent type definitions and prompt loading rules.

●intention|goal:agent_factory_ssot|principle:configuration_over_inline|status:critical

●primary_directive|rule:centralized_definition
⊕enforcement|scope:all_agent_properties|examples:model,prompts,context,tools
⊕requirement|changes:single_file_only|never:inline_definitions
⊕goal|simplicity:one_line_agent_instantiation|ssot:this_file_only

●secondary_directive|rule:optimize_implementation
⊕focus|prompt_loading:reliability|context_management:precision_over_volume
⊕principle|context_enrichment:agent_specific|avoid:kitchen_sink_approach
⊕requirement|balance:information_vs_noise|tailor:per_agent_needs

●challenge|complexity:multiple_agent_types
⊕consideration|dynamic_mixing:context_types|per_agent:custom_combinations
⊕goal|flexibility:mix_match_configurations|maintain:simplicity

●success_criteria|instantiation:single_line|modifications:single_file|context:balanced_precision

Intention: ensure every single part of the agent factory that is individually defined (such as model, prompts, anything else) is defined here and NEVER in line. The goal is to be able to change anything about any agent by changing only this file, using this as the source of truth. 

Using an agent type should be as simple as one line of code. 

**TRUE SSOT - ONE file to configure all agents. No translation layers.**

This registry provides a single source of truth for:
- Agent type definitions
- Prompt loading rules per agent type
- Default provider/model per agent type
- Fallback chains
- Model generation settings
- Context requirements
- Tool configurations
- ALL agent configuration fields (complete schema)

**Registry → Builder (1 layer). No AgentConfig translation layer.**

Pattern: PT:5 (Centralized Abstraction), L:VI (Innovation Principle)
"""

from dataclasses import dataclass, field
from typing import List, Optional, Dict, Any, Callable, Union, TYPE_CHECKING
from enum import Enum
from pydantic import BaseModel

from agno.agent import RunEvent

if TYPE_CHECKING:
    from app.models.agent_invocation_models import ContextProfile

# ==============================================================================
# MODEL PROVIDER ENUM
# ==============================================================================

class ModelProvider(str, Enum):
    """Supported model providers (backward compatibility)."""
    GOOGLE = "google"
    AZURE = "azure"
    GROK = "grok"
    AWS = "aws"


# ==============================================================================
# MODEL CONFIGURATION
# ==============================================================================

@dataclass
class AIModelConfig:
    """Configuration for AI model generation parameters.
    
    Optimized defaults for unique generation and creativity:
    - temperature: 0.8 (balanced creativity without being too random)
    - max_tokens: 8000 (enough for complex JSON structures)
    - top_p: 0.9 (maintains quality while allowing diversity)
    - frequency_penalty: 0.3 (reduces repetition for unique output)
    - presence_penalty: 0.2 (encourages new topics and ideas)
    """
    temperature: Optional[float] = None
    max_tokens: Optional[int] = None
    top_p: Optional[float] = None
    top_k: Optional[int] = None
    frequency_penalty: Optional[float] = None
    presence_penalty: Optional[float] = None
    stop: Optional[Union[str, List[str]]] = None
    stop_sequences: Optional[List[str]] = None
    seed: Optional[int] = None


# ==============================================================================
# AGENT VARIANT
# ==============================================================================

@dataclass
class AgentVariant:
    """Configuration for a specific variant (arm) of an agent type.
    Includes provider, model_id, and optional model settings.
    """
    name: str
    description: str
    provider: str
    model_id: str
    model_settings: Optional[AIModelConfig] = None


# ==============================================================================
# FALLBACK CHAINS
# ==============================================================================

GOOGLE_FALLBACKS = [
    {"provider": "azure", "model_id": "llama-4-scout-17b-16e"},
    {"provider": "grok", "model_id": "grok-4-fast-reasoning"},
    {"provider": "azure", "model_id": "gpt-4o"}
]

AZURE_FALLBACKS = [
    {"provider": "google", "model_id": "gemini-2.0-flash"},
    {"provider": "grok", "model_id": "grok-4-fast-reasoning"}
]

GROK_FALLBACKS = [
    {"provider": "azure", "model_id": "gpt-4o"},
    {"provider": "google", "model_id": "gemini-2.0-flash"}
]

AWS_FALLBACKS = [
    {"provider": "azure", "model_id": "gpt-4o"},
    {"provider": "google", "model_id": "gemini-2.0-flash"}
]


@dataclass
class AgentType:
    """
    Agent type configuration with prompt loading rules.
    
    Complete schema matching AgentConfig (except runtime provider fields).
    Registry is TRUE SSOT - ONE file to configure all agents.
    
    Attributes:
        name: Agent type identifier (e.g., "chat", "orchestrator")
        prompt_files: List of agent-specific prompt files to load
        platform_prompts: Selective platform prompts to load
        default_provider: Default AI provider
        default_model: Default model ID
        writes_a2a_notes: Whether agent writes A2A notes
        reads_a2a_notes: Whether agent reads A2A notes
        requires_tools: Whether agent requires tools
        fallback_chain: List of fallback provider/model configs
        model_settings: Optional model generation settings (temp, tokens, etc.)
        context_types: List of context types to include (precision context)
        tools: List of tools to enable (if any)
        tool_choice: Tool choice strategy ("auto", "none", "required")
        variants: Dictionary of named AgentVariant configurations
        debug_mode: Enable debug logging
        add_datetime_to_context: Add datetime to agent context (MANDATORY: True)
        required_prompts: List of required prompt files
        custom_prompts: Custom prompt overrides
        additional_context: Additional context to include
        tool_call_limit: Maximum tool calls per run
        read_tool_call_history: Allow agent to read tool call history
        store_tool_messages: Store tool messages in run output
        tool_hooks: Middleware functions for tool calls
        enable_agentic_memory: Enable agentic memory management
        enable_agentic_knowledge_filters: Enable agentic knowledge filters
        stream: Enable streaming responses
        stream_intermediate_steps: Stream intermediate steps
        store_events: Store execution events
        events_to_skip: Events to skip during execution
        context_profile: Context enrichment profile
        telemetry_context: Telemetry metadata
        post_actions: Post-processing actions
        output_schema: Expected output schema for structured responses
    """
    name: str
    prompt_files: List[str]
    platform_prompts: List[str]
    default_provider: str = "google"
    default_model: str = "gemini-2.0-flash"
    writes_a2a_notes: bool = False
    reads_a2a_notes: bool = True
    requires_tools: bool = False
    fallback_chain: List[Dict[str, str]] = field(default_factory=list)
    model_settings: Optional[AIModelConfig] = None
    context_types: List[str] = field(default_factory=lambda: ["all"])
    tools: List[str] = field(default_factory=list)
    tool_choice: str = "auto"
    variants: Dict[str, AgentVariant] = field(default_factory=dict)
    # Additional AgentConfig fields
    debug_mode: bool = False
    add_datetime_to_context: bool = True
    required_prompts: List[str] = field(default_factory=lambda: ["description", "instructions"])
    custom_prompts: Optional[Dict[str, str]] = None
    additional_context: Optional[Dict[str, Any]] = None
    tool_call_limit: Optional[int] = None
    read_tool_call_history: bool = False
    store_tool_messages: bool = False
    tool_hooks: Optional[List[Callable]] = None
    enable_agentic_memory: bool = False
    enable_agentic_knowledge_filters: bool = False
    stream: Optional[bool] = None
    stream_intermediate_steps: Optional[bool] = None
    store_events: Optional[bool] = None
    events_to_skip: Optional[List[RunEvent]] = None
    context_profile: Optional['ContextProfile'] = None
    telemetry_context: Optional[Dict[str, Any]] = None
    post_actions: List[str] = field(default_factory=list)  # ✅ DEPRECATED (Phase 3.4) - Replaced by lattice coordination
    output_schema: Optional[type[BaseModel]] = None


# Registry of all agent types
AGENT_REGISTRY: dict[str, AgentType] = {
    # ==========================================================================
    # CORE AGENTS
    # ==========================================================================
    "chat": AgentType(
        name="chat",
        prompt_files=["system", "instructions", "description"],
        platform_prompts=["identity", "mission", "behavior"],
        writes_a2a_notes=False,
        reads_a2a_notes=True,
        requires_tools=False,
        fallback_chain=GOOGLE_FALLBACKS,
        model_settings=AIModelConfig(temperature=0.7),
        variants={
            "fast_cheap": AgentVariant(
                name="Fast & Cheap (Flash)",
                description="Fast and cost-effective model for quick responses",
                provider="google",
                model_id="gemini-2.0-flash",
                model_settings=AIModelConfig(temperature=0.7, max_tokens=2048, top_p=0.95)
            ),
            "balanced_default": AgentVariant(
                name="Balanced Default (Pro)",
                description="Balanced model with good reasoning capabilities",
                provider="google",
                model_id="gemini-2.5-pro",
                model_settings=AIModelConfig(temperature=0.7, max_tokens=2048, top_p=0.95)
            ),
            "powerful_complex": AgentVariant(
                name="Powerful Complex (GPT-4o)",
                description="Powerful model for complex reasoning tasks",
                provider="azure",
                model_id="gpt-4o",
                model_settings=AIModelConfig(temperature=0.7, max_tokens=2048, top_p=0.95)
            ),
            "premium_advanced": AgentVariant(
                name="Premium Advanced (GPT-4.1-Mini)",
                description="Premium model with advanced capabilities",
                provider="azure",
                model_id="gpt-4.1-mini",
                model_settings=AIModelConfig(temperature=0.8, max_tokens=4096, top_p=0.95)
            ),
        }
    ),
    "orchestrator": AgentType(
        name="orchestrator",
        prompt_files=["system", "instructions", "description", "a2a_vector_native"],
        platform_prompts=["identity", "mission", "architecture", "async_philosophy"],
        writes_a2a_notes=True,
        reads_a2a_notes=True,
        requires_tools=True,
        fallback_chain=GOOGLE_FALLBACKS,
        model_settings=AIModelConfig(temperature=0.8),
        tool_choice="auto"
    ),
    "team_leader": AgentType(
        name="team_leader",
        prompt_files=["system", "instructions", "description"],
        platform_prompts=["identity", "mission", "architecture"],
        writes_a2a_notes=True,
        reads_a2a_notes=True,
        requires_tools=False,
        fallback_chain=GOOGLE_FALLBACKS,
        model_settings=AIModelConfig(temperature=0.7),
        tool_choice="none"
    ),
    # DEPRECATED: tool_executor removed (Phase 7) - replaced by tool_artifact_executor
    # tool_executor was part of old two-stage pipeline (tool_executor → widget_artifact_executor)
    # New architecture uses tool_artifact_executor (single-stage: tools + artifacts in one call)
    "widget_artifact_executor": AgentType(
        name="widget_artifact_executor",
        prompt_files=["system", "instructions", "a2a_vector_native"],
        platform_prompts=["identity", "mission", "architecture", "async_philosophy"],
        writes_a2a_notes=True,
        reads_a2a_notes=True,
        requires_tools=False,
        fallback_chain=GOOGLE_FALLBACKS,
        post_actions=[]  # ✅ REMOVED (Phase 3.4) - StoreToolResultsA2ANoteAgent subscribes to measurements
    ),
    "tool_artifact_executor": AgentType(
        name="tool_artifact_executor",
        prompt_files=["system", "instructions", "a2a_vector_native"],
        platform_prompts=["identity", "mission", "architecture"],
        writes_a2a_notes=True,
        reads_a2a_notes=True,
        requires_tools=True,  # MANDATORY - must have tools
        tool_choice="auto",  # Always allow tool calls
        fallback_chain=GOOGLE_FALLBACKS,
        model_settings=AIModelConfig(temperature=0.0),  # Deterministic tool execution
        post_actions=[]  # ✅ REMOVED (Phase 3.4) - Using lattice coordination
    ),
    "placeholder_artifact_executor": AgentType(
        name="placeholder_artifact_executor",
        prompt_files=["system", "instructions", "a2a_vector_native"],
        platform_prompts=["identity", "mission", "architecture"],
        writes_a2a_notes=True,
        reads_a2a_notes=True,
        requires_tools=False,  # NO tools - uses placeholders
        tools=None,  # Explicitly no tools
        fallback_chain=GOOGLE_FALLBACKS,
        post_actions=[]  # ✅ REMOVED (Phase 3.4) - Using lattice coordination
    ),

    # ==========================================================================
    # ANALYSIS & INSIGHTS AGENTS
    # ==========================================================================
    "ambient_insights": AgentType(
        name="ambient_insights",
        prompt_files=["system", "instructions"],
        platform_prompts=["identity", "mission"],
        default_provider="google",
        default_model="gemini-2.0-flash-exp",
        fallback_chain=GOOGLE_FALLBACKS,
        model_settings=AIModelConfig(temperature=0.8)
    ),
    "intent_analyzer": AgentType(
        name="intent_analyzer",
        prompt_files=["system", "instructions"],
        platform_prompts=["identity", "mission"],
        default_provider="google",
        default_model="gemini-2.0-flash-exp",
        fallback_chain=GOOGLE_FALLBACKS,
        model_settings=AIModelConfig(temperature=0.3, max_tokens=500)
    ),
    "information_check": AgentType(
        name="information_check",
        prompt_files=["system", "instructions"],
        platform_prompts=["identity", "mission"],
        fallback_chain=GOOGLE_FALLBACKS
    ),
    "summarization": AgentType(
        name="summarization",
        prompt_files=["system", "instructions"],
        platform_prompts=["identity", "mission"],
        fallback_chain=GOOGLE_FALLBACKS,
        model_settings=AIModelConfig(temperature=0.3)
    ),
    "suggestion_generation": AgentType(
        name="suggestion_generation",
        prompt_files=["system", "instructions"],
        platform_prompts=["identity", "mission"],
        fallback_chain=GOOGLE_FALLBACKS
    ),

    # ==========================================================================
    # COGNITIVE FIELD AGENTS (Azure/Llama Optimized)
    # ==========================================================================
    "cognitive_field_minimal": AgentType(
        name="cognitive_field_minimal",
        prompt_files=["system", "instructions"],
        platform_prompts=["identity", "mission"],
        default_provider="azure",
        default_model="llama-4-scout-17b-16e",
        fallback_chain=AZURE_FALLBACKS,
        model_settings=AIModelConfig(temperature=0.2, top_p=0.8, max_tokens=1500, frequency_penalty=0.0, presence_penalty=0.0, seed=42)
    ),
    "cognitive_field_semantic": AgentType(
        name="cognitive_field_semantic",
        prompt_files=["system", "instructions"],
        platform_prompts=["identity", "mission"],
        default_provider="azure",
        default_model="llama-4-scout-17b-16e",
        fallback_chain=AZURE_FALLBACKS,
        model_settings=AIModelConfig(temperature=0.5, top_p=0.9, max_tokens=2500, frequency_penalty=0.3, presence_penalty=0.2)
    ),
    "cognitive_field_transparency": AgentType(
        name="cognitive_field_transparency",
        prompt_files=["system", "instructions"],
        platform_prompts=["identity", "mission"],
        default_provider="azure",
        default_model="llama-4-scout-17b-16e",
        fallback_chain=AZURE_FALLBACKS,
        model_settings=AIModelConfig(temperature=0.1, top_p=0.7, max_tokens=3000, frequency_penalty=0.0, presence_penalty=0.0, seed=42)
    ),
    "cognitive_field_cross_domain": AgentType(
        name="cognitive_field_cross_domain",
        prompt_files=["system", "instructions"],
        platform_prompts=["identity", "mission"],
        default_provider="azure",
        default_model="llama-4-scout-17b-16e",
        fallback_chain=AZURE_FALLBACKS,
        model_settings=AIModelConfig(temperature=0.8, top_p=0.95, max_tokens=3000, frequency_penalty=0.5, presence_penalty=0.4)
    ),
    "cognitive_field_preferences": AgentType(
        name="cognitive_field_preferences",
        prompt_files=["system", "instructions"],
        platform_prompts=["identity", "mission"],
        default_provider="azure",
        default_model="llama-4-scout-17b-16e",
        fallback_chain=AZURE_FALLBACKS,
        model_settings=AIModelConfig(temperature=0.3, top_p=0.8, max_tokens=2000, frequency_penalty=0.0, presence_penalty=0.0, seed=42)
    ),

    # ==========================================================================
    # UTILITY AGENTS
    # ==========================================================================
    "conversation_title": AgentType(
        name="conversation_title",
        prompt_files=["system", "instructions"],
        platform_prompts=["identity"],
        fallback_chain=GOOGLE_FALLBACKS,
        model_settings=AIModelConfig(temperature=0.5, max_tokens=50)
    ),
    "credential_probe": AgentType(
        name="credential_probe",
        prompt_files=[],
        platform_prompts=[],
        fallback_chain=[]
    ),
    "fingerprint_updater": AgentType(
        name="fingerprint_updater",
        prompt_files=["system", "instructions"],
        platform_prompts=["identity"],
        fallback_chain=GOOGLE_FALLBACKS
    ),
    "language_detection": AgentType(
        name="language_detection",
        prompt_files=["system", "instructions"],
        platform_prompts=[],
        fallback_chain=GOOGLE_FALLBACKS,
        model_settings=AIModelConfig(temperature=0.0)
    ),
    "prompt_generator": AgentType(
        name="prompt_generator",
        prompt_files=["system", "instructions"],
        platform_prompts=["identity", "mission"],
        fallback_chain=GOOGLE_FALLBACKS,
        model_settings=AIModelConfig(temperature=0.7)
    ),
    "text_refinement": AgentType(
        name="text_refinement",
        prompt_files=["system", "instructions"],
        platform_prompts=["identity"],
        fallback_chain=GOOGLE_FALLBACKS,
        model_settings=AIModelConfig(temperature=0.4)
    ),
    "translation": AgentType(
        name="translation",
        prompt_files=["system", "instructions"],
        platform_prompts=[],
        fallback_chain=GOOGLE_FALLBACKS,
        model_settings=AIModelConfig(temperature=0.0)
    ),
    "smart_note_metadata": AgentType(
        name="smart_note_metadata",
        prompt_files=["system", "instructions"],
        platform_prompts=["identity"],
        fallback_chain=GOOGLE_FALLBACKS,
        model_settings=AIModelConfig(temperature=0.2)
    ),
    "smart_notes_inline": AgentType(
        name="smart_notes_inline",
        prompt_files=["system", "instructions"],
        platform_prompts=["identity"],
        fallback_chain=GOOGLE_FALLBACKS
    ),

    # ==========================================================================
    # WIDGET & ARTIFACT AGENTS
    # ==========================================================================
    "project_widgets": AgentType(
        name="project_widgets",
        prompt_files=["system", "instructions", "description"],
        platform_prompts=["identity", "mission", "architecture"],
        writes_a2a_notes=False,
        reads_a2a_notes=True,
        fallback_chain=GOOGLE_FALLBACKS
    ),
    "artifact_first_generator": AgentType(
        name="artifact_first_generator",
        prompt_files=["system", "instructions"],
        platform_prompts=["identity", "mission"],
        fallback_chain=GOOGLE_FALLBACKS
    ),
    "artifact_planner": AgentType(
        name="artifact_planner",
        prompt_files=["system", "instructions"],
        platform_prompts=["identity", "mission"],
        fallback_chain=GOOGLE_FALLBACKS
    ),
    "chaos_generation": AgentType(
        name="chaos_generation",
        prompt_files=["system", "instructions"],
        platform_prompts=["identity", "mission"],
        fallback_chain=GOOGLE_FALLBACKS,
        model_settings=AIModelConfig(temperature=0.9)
    ),
}


def get_agent_type_config(agent_type: str) -> Optional[AgentType]:
    """
    Get agent type configuration from registry.
    
    Args:
        agent_type: Agent type identifier
        
    Returns:
        AgentType config if found, None otherwise
    """
    return AGENT_REGISTRY.get(agent_type)


def get_default_provider(agent_type: str) -> str:
    """
    Get default provider for agent type.
    
    Args:
        agent_type: Agent type identifier
        
    Returns:
        Default provider (falls back to "google" if not found)
    """
    config = get_agent_type_config(agent_type)
    return config.default_provider if config else "google"


def get_default_model(agent_type: str) -> str:
    """
    Get default model for agent type.
    
    Args:
        agent_type: Agent type identifier
        
    Returns:
        Default model (falls back to "gemini-2.0-flash" if not found)
    """
    config = get_agent_type_config(agent_type)
    return config.default_model if config else "gemini-2.0-flash"
