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
    agent_kwargs = {
        'model': model,
        'user_id': user_id,
        'session_id': session_id,
        'dependencies': dependencies,
        # Tool configuration
        'tools': agent_config.tools,
        'tool_choice': agent_config.tool_choice,
        'tool_call_limit': agent_config.tool_call_limit,
        'read_tool_call_history': agent_config.read_tool_call_history,
        'store_tool_messages': agent_config.store_tool_messages,
        'tool_hooks': agent_config.tool_hooks,
        # Agent capabilities
        'enable_agentic_memory': agent_config.enable_agentic_memory,
        'enable_agentic_knowledge_filters': agent_config.enable_agentic_knowledge_filters,
    }
    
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


def attach_telemetry_wrapper(
    agent: Agent, 
    agent_config: AgentConfig, 
    user_id: str, 
    session_id: Optional[str],
    project_id: Optional[str] = None,
    widget_id: Optional[str] = None
) -> None:
    """
    Attach a run_with_events wrapper to the agent for convenient telemetry.
    
    ⚠️ DEPRECATED: This method is no longer called from agent_factory.py.
    
    Usage tracking is now handled automatically in AgentInvocation for ALL execution paths:
    - Streaming agents (via _track_usage_once() after streaming completes)
    - Tool-based agents (via _track_usage_once() after agent.arun())
    - Non-streaming agents (via _track_usage_once() after run_agent_with_events())
    
    This function is kept for backward compatibility but is not actively used.
    The run_with_events method it creates is never called in the codebase.
    
    🔮 ORACLE PHASE 4: Enhanced to include projectId/widgetId for usage tracking.
    
    Modifies the agent in-place by adding a run_with_events method.
    """
    from app.agents.shared.run_event_logger import run_agent_with_events
    
    base_telemetry = {
        "agentType": agent_config.agent_type,
        "userId": user_id,
        "sessionId": session_id,
        "projectId": project_id,  # 🔮 ORACLE: Added for usage tracking
        "widgetId": widget_id,    # 🔮 ORACLE: Added for usage tracking
        "agentId": getattr(agent, "id", None),
        "agentName": getattr(agent, "name", None),
    }

    def _run_with_events(*, telemetry_context: Optional[Dict[str, Any]] = None, **run_kwargs: Any):
        merged_context = {k: v for k, v in base_telemetry.items() if v is not None}
        if telemetry_context:
            merged_context.update({k: v for k, v in telemetry_context.items() if v is not None})
        return run_agent_with_events(agent, telemetry_context=merged_context, **run_kwargs)

    setattr(agent, "run_with_events", _run_with_events)

