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

This is also a good place to find more reliable ways to do things, especially in terms of loading in prompts and overall context management. Not all agents need the same information, and the context enrichment service needs to be set up and used in a way that focuses on precision rather than as much as possible. We need to ensure we find a balanced combination of context. We do have a lot of types, so also consider how to mix and match dynamically/per agent.

This registry provides a single source of truth for:
- Agent type definitions
- Prompt loading rules per agent type
- Default provider/model per agent type

Pattern: PT:5 (Centralized Abstraction), L:VI (Innovation Principle)

Usage:
    from app.agents.agent_registry import AGENT_REGISTRY, get_agent_type_config
    
    config = get_agent_type_config("chat")
    if config:
        # Use config.platform_prompts, config.prompt_files, etc.
"""

from dataclasses import dataclass
from typing import List, Optional


@dataclass
class AgentType:
    """
    Agent type configuration with prompt loading rules.
    
    Attributes:
        name: Agent type identifier (e.g., "chat", "orchestrator")
        prompt_files: List of agent-specific prompt files to load (e.g., ["system", "instructions", "description", "a2a_vector_native"])
        platform_prompts: Selective platform prompts to load (e.g., ["identity", "mission", "behavior"])
        default_provider: Default AI provider (e.g., "google")
        default_model: Default model ID (e.g., "gemini-2.0-flash")
        writes_a2a_notes: Whether agent writes A2A notes
        reads_a2a_notes: Whether agent reads A2A notes
        requires_tools: Whether agent requires tools
    """
    name: str
    prompt_files: List[str]
    platform_prompts: List[str]
    default_provider: str = "google"
    default_model: str = "gemini-2.0-flash"
    writes_a2a_notes: bool = False
    reads_a2a_notes: bool = True
    requires_tools: bool = False


# Registry of all agent types
AGENT_REGISTRY: dict[str, AgentType] = {
    "chat": AgentType(
        name="chat",
        prompt_files=["system", "instructions", "description"],
        platform_prompts=["identity", "mission", "behavior"],  # Selective - no architecture, no async_philosophy
        writes_a2a_notes=False,
        reads_a2a_notes=True,
        requires_tools=False
    ),
    "orchestrator": AgentType(
        name="orchestrator",
        prompt_files=["system", "instructions", "description", "a2a_vector_native"],  # Include A2A VN training
        platform_prompts=["identity", "mission", "architecture", "async_philosophy"],  # Full context for coordination
        writes_a2a_notes=True,
        reads_a2a_notes=True,
        requires_tools=True
    ),
    "widget_artifact_executor": AgentType(
        name="widget_artifact_executor",
        prompt_files=["system", "instructions", "a2a_vector_native"],  # Include A2A VN training, no description file
        platform_prompts=["identity", "mission", "architecture", "async_philosophy"],  # Full context for widget execution
        writes_a2a_notes=True,
        reads_a2a_notes=True,
        requires_tools=False
    ),
    # Add more agent types as needed
    # Example:
    # "project_widgets": AgentType(
    #     name="project_widgets",
    #     prompt_files=["system", "instructions", "description"],
    #     platform_prompts=["identity", "mission", "architecture"],
    #     writes_a2a_notes=False,
    #     reads_a2a_notes=True
    # ),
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

