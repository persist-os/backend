"""
Agent Builder - Helper functions for constructing Agent instances.

Handles the complex logic of building Agent kwargs from configuration.

NOTE: Prompts now come from Convex via Universal Prompt System.
The prompts dict passed to build_agent_kwargs is typically empty - 
prompts are composed dynamically in AgentInvocation.
"""
from typing import Dict, Any, Optional
import logging

from agno.agent import Agent
from app.agents.agent_config import AgentConfig

logger = logging.getLogger(__name__)


def build_agent_kwargs(
    agent_config: AgentConfig,
    model: Any,
    user_id: str,
    session_id: Optional[str],
    dependencies: Dict[str, Any],
    **extra_kwargs: Any
) -> Dict[str, Any]:
    """Build the kwargs dictionary for Agent instantiation.
    
    ALL PROMPTS COME FROM CONVEX - composed dynamically in AgentInvocation.
    
    Args:
        agent_config: Agent configuration
        model: Model instance
        user_id: User identifier
        session_id: Session identifier
        dependencies: Agent dependencies/context
        **extra_kwargs: Additional kwargs to pass through
        
    Returns:
        Complete kwargs dict ready for Agent(**kwargs)
    """
    # CRITICAL: Ensure tools is always a list (matches test pattern: tools=[gmail_tools])
    # If tools is None, use empty list. If it's a single tool, wrap in list.
    tools_list = []
    if agent_config.tools:
        # If tools is already a list, use it; if it's a single tool, wrap it
        if isinstance(agent_config.tools, list):
            tools_list = agent_config.tools
        else:
            tools_list = [agent_config.tools]
    
    # CRITICAL: Ensure tool_choice is set correctly (matches test pattern: tool_choice="auto")
    # If tools exist, default to "auto"; otherwise use agent_config.tool_choice or "none"
    tool_choice_value = agent_config.tool_choice
    if tools_list and (tool_choice_value is None or tool_choice_value == "none"):
        tool_choice_value = "auto"  # Enable tool calling when tools are present
    elif not tools_list:
        tool_choice_value = tool_choice_value or "none"  # Disable if no tools
    
    agent_kwargs = {
        'model': model,
        'user_id': user_id,
        'session_id': session_id,
        'dependencies': dependencies,
        # Tool configuration (CRITICAL: Match test pattern exactly)
        'tools': tools_list,  # Always a list (matches test: tools=[gmail_tools])
        'tool_choice': tool_choice_value,  # "auto" if tools exist, otherwise "none"
        'tool_call_limit': agent_config.tool_call_limit,
        'read_tool_call_history': agent_config.read_tool_call_history,
        'store_tool_messages': agent_config.store_tool_messages,
        'tool_hooks': agent_config.tool_hooks,
        # Agent capabilities
        'enable_agentic_memory': agent_config.enable_agentic_memory,
        'enable_agentic_knowledge_filters': agent_config.enable_agentic_knowledge_filters,
        # MANDATORY: Always add datetime to context
        'add_datetime_to_context': agent_config.add_datetime_to_context,
    }
    
    # Log tool configuration for debugging (matches test pattern verification)
    if tools_list:
        tool_names = [tool.__class__.__name__ if hasattr(tool, '__class__') else str(type(tool)) for tool in tools_list]
        logger.info(f"[AgentBuilder] ✅ Tools configured: {len(tools_list)} tools ({', '.join(tool_names)}), tool_choice='{tool_choice_value}'")
    else:
        logger.debug(f"[AgentBuilder] No tools configured, tool_choice='{tool_choice_value}'")
    
    # Output schema (for structured responses)
    if agent_config.output_schema:
        agent_kwargs['output_schema'] = agent_config.output_schema
        agent_kwargs['parse_response'] = True  # CRITICAL: Enable parsing when output_schema is set
        logger.info(f"[AgentBuilder] Setting output_schema: {agent_config.output_schema.__name__} with parse_response=True")
    
    # Telemetry defaults (stream + store events on by default unless explicitly overridden)
    stream_default = agent_config.stream if agent_config.stream is not None else True
    store_events_default = agent_config.store_events if agent_config.store_events is not None else True
    agent_kwargs.setdefault('stream', stream_default)
    agent_kwargs.setdefault('store_events', store_events_default)
    
    if agent_config.stream_intermediate_steps is not None:
        agent_kwargs['stream_intermediate_steps'] = agent_config.stream_intermediate_steps
    if agent_config.events_to_skip is not None:
        agent_kwargs['events_to_skip'] = agent_config.events_to_skip
    
    # Filter extra_kwargs to only include valid Agent attributes
    filtered_extras = {
        k: v for k, v in extra_kwargs.items() 
        if k in Agent.__annotations__ and k not in agent_kwargs
    }
    agent_kwargs.update(filtered_extras)
    
    return agent_kwargs

