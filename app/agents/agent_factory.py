"""
Agent Factory - Multi-provider agent creation with clean abstractions.

This factory uses a registry pattern to support multiple AI providers.
Adding new providers is as simple as registering them in model_providers.py.

Usage Examples:

    # Google (default)
    agent = create_agent(user_id="user123", agent_type="chat")
    
    # Azure with enum (backward compatible)
    config = AgentConfig(
        agent_type="chat",
        provider=ModelProvider.AZURE,
        model_id="gpt-4o"
    )
    agent = create_agent(user_id="user123", agent_config=config)
    
    # Azure with string (new style)
    config = AgentConfig(
        agent_type="chat",
        provider="azure",
        model_id="gpt-4o"
    )
    agent = create_agent(user_id="user123", agent_config=config)

See model_providers.py for available providers and defaults.
"""
from typing import Optional, Union, Dict, Any, AsyncGenerator, List
from pydantic import BaseModel
import logging

from agno.agent import Agent
from app.agents.agent_config import ModelProvider, AgentConfig
from app.agents.agent_invocation import AgentInvocation
from app.agents.agent_utils import (
    build_agent_context,
    build_provider_config,
    create_model_from_provider_config,
)
from app.agents.agent_builder import build_agent_kwargs
from app.models.agent_invocation_models import AgentInvocationConfig, AgentInvocationResult, ContextProfile
from app.agents.model_providers import ProviderConfig
from app.utility.async_resource_manager import get_shutdown_manager

logger = logging.getLogger(__name__)


def get_provider_credentials(
    provider_name: Union[str, ModelProvider],
    model_id: Optional[str] = None
) -> ProviderConfig:
    """
    Resolve provider configuration using the same logic as agent creation.
    
    Args:
        provider_name: Provider identifier (string or ModelProvider enum)
        model_id: Optional explicit model override
    
    Returns:
        ProviderConfig with credentials and model parameters populated.
    """
    normalized_name = provider_name.value if isinstance(provider_name, ModelProvider) else provider_name
    temp_config = AgentConfig(agent_type="credential_probe", provider=normalized_name, model_id=model_id)
    
    return build_provider_config(
        provider=temp_config.provider,
        model_id=temp_config.model_id,
        model_settings=temp_config.model_settings,
        api_key=temp_config.api_key,
        endpoint=temp_config.endpoint,
        api_version=temp_config.api_version,
        deployment=temp_config.deployment,
        project_id=temp_config.project_id,
        location=temp_config.location,
        aws_access_key=temp_config.aws_access_key,
        aws_secret_key=temp_config.aws_secret_key,
        aws_region=temp_config.aws_region,
    )


def create_agent(
    user_id: str, 
    session_id: Optional[str] = None,
    user_info: Optional[Union[str, Dict[str, Any]]] = None,
    agent_type: Optional[str] = None,
    agent_config: Optional[AgentConfig] = None,
    notepad_context: Optional[Dict[str, Any]] = None,
    response_model: Optional[BaseModel] = None,
    additional_context: Optional[Dict[str, Any]] = None,
    **kwargs
) -> Agent:
    """
    Creates a configured agent with multi-provider support (Google, Azure, Grok, AWS).
    
    Parameters:
        user_id: User identifier for agent context
        session_id: Optional session identifier
        user_info: Optional user metadata (dict or JSON string)
        agent_type: Agent type for prompt loading (e.g., "chat", "conversation_title")
        agent_config: Full configuration (takes precedence over agent_type)
        notepad_context: Current notepad content and title for context
        response_model: Optional Pydantic model for structured output
        additional_context: Additional context to include in dependencies
        **kwargs: Additional parameters passed to Agent constructor
    
    Returns:
        Configured Agno Agent instance
    """
    # Create config from agent_type if not provided
    if agent_config is None:
        agent_config = AgentConfig(
            agent_type=agent_type or "chat",
            additional_context=additional_context
        )
    
    # MANDATORY: Force add_datetime_to_context=True for ALL agents (no exceptions)
    agent_config.add_datetime_to_context = True
    
    # ALL PROMPTS NOW COME FROM CONVEX - NO .TXT FILE LOADING
    # Prompts are composed dynamically in AgentInvocation via Universal Prompt System
    merged_context = {**(agent_config.additional_context or {}), **(additional_context or {})}
    
    logger.info(f"[AgentFactory] Creating agent '{agent_config.agent_type}' - prompts loaded from Convex")
    
    # Build agent dependencies
    dependencies = build_agent_context(
        user_id=user_id,
        session_id=session_id,
        user_info=user_info,
        notepad_context=notepad_context,
        additional_context=merged_context if merged_context else None
    )
    
    # Create model using provider registry
    provider_config = build_provider_config(
        provider=agent_config.provider,
        model_id=agent_config.model_id,
        model_settings=agent_config.model_settings,
        api_key=agent_config.api_key,
        endpoint=agent_config.endpoint,
        api_version=agent_config.api_version,
        deployment=agent_config.deployment,
        project_id=agent_config.project_id,
        location=agent_config.location,
        aws_access_key=agent_config.aws_access_key,
        aws_secret_key=agent_config.aws_secret_key,
        aws_region=agent_config.aws_region,
    )
    model = create_model_from_provider_config(agent_config.provider, provider_config)
    
    # Build agent kwargs (NO prompts - all from Convex)
    agent_kwargs = build_agent_kwargs(
        agent_config=agent_config,
        model=model,
        user_id=user_id,
        session_id=session_id,
        dependencies=dependencies,
        **kwargs
    )
    
    logger.info(f"[AGENT_FACTORY] Creating agent with:")
    logger.info(f"  - Agent Type: {agent_config.agent_type}")
    logger.info(f"  - Provider: {agent_config.provider}")
    logger.info(f"  - Model ID: {agent_config.model_id}")
    logger.info(f"  - Output Schema: {agent_config.output_schema.__name__ if agent_config.output_schema else 'None'}")
    logger.info(f"  - Add DateTime to Context: {agent_config.add_datetime_to_context} (MANDATORY)")
    logger.info(f"  - Prompts: Loaded from Convex via Universal Prompt System")
    
    # 🔍 DEBUG: Log tool configuration before agent creation
    if agent_config.tools:
        tool_details = []
        for tool in agent_config.tools:
            tool_class = tool.__class__.__name__ if hasattr(tool, '__class__') else str(type(tool))
            tool_details.append(tool_class)
        logger.info(f"  - Tools: {len(agent_config.tools)} tools attached: {', '.join(tool_details)}")
        logger.info(f"  - Tool Choice: {agent_config.tool_choice}")
    else:
        logger.info(f"  - Tools: None")
        logger.info(f"  - Tool Choice: {agent_config.tool_choice}")
    
    # 🔍 DEBUG: Log agent_kwargs tool configuration
    if agent_kwargs.get('tools'):
        logger.debug(f"[AGENT_FACTORY] agent_kwargs.tools: {len(agent_kwargs['tools'])} tools")
        logger.debug(f"[AGENT_FACTORY] agent_kwargs.tool_choice: {agent_kwargs.get('tool_choice')}")
    else:
        logger.debug(f"[AGENT_FACTORY] agent_kwargs.tools: None")
        logger.debug(f"[AGENT_FACTORY] agent_kwargs.tool_choice: {agent_kwargs.get('tool_choice')}")
    
    # Create agent
    agent = Agent(**agent_kwargs)
    
    # 🔍 DEBUG: Verify agent instance has tools after creation
    if hasattr(agent, 'tools'):
        if agent.tools:
            logger.info(f"[AGENT_FACTORY] ✅ Agent instance created with {len(agent.tools)} tools")
            logger.debug(f"[AGENT_FACTORY] Agent.tools type: {type(agent.tools)}")
            logger.debug(f"[AGENT_FACTORY] Agent.tools value: {agent.tools}")
        else:
            logger.warning(f"[AGENT_FACTORY] ⚠️ Agent instance created but tools is empty/None")
    else:
        logger.warning(f"[AGENT_FACTORY] ⚠️ Agent instance has no 'tools' attribute")
    
    # 🔍 DEBUG: Verify tool_choice on agent instance
    if hasattr(agent, 'tool_choice'):
        logger.debug(f"[AGENT_FACTORY] Agent.tool_choice: {agent.tool_choice}")
    else:
        logger.debug(f"[AGENT_FACTORY] Agent has no 'tool_choice' attribute")
    
    # Telemetry is handled by AgentInvocation.execute() for all execution paths
    # No wrapper needed - usage tracking happens after agent execution completes
    
    return agent


def _get_fallback_config(provider: str, model_id: Optional[str]) -> Optional[Dict[str, str]]:
    """
    Get fallback provider and model config.
    
    DEPRECATED: Use _get_fallback_chain() instead for multi-level fallback.
    
    Rules:
    - If Gemini model fails → fallback to Azure Llama
    - If Llama model fails → fallback to Google Gemini 2.0 Flash
    
    Returns:
        Dict with "provider" and "model_id" keys, or None if no fallback
    """
    model_id_lower = (model_id or "").lower()
    
    # If using Gemini → fallback to Azure Llama
    if "gemini" in model_id_lower or provider.lower() == "google":
        return {
            "provider": "azure",
            "model_id": "llama-4-scout-17b-16e"
        }
    
    # If using Llama → fallback to Google Gemini
    if "llama" in model_id_lower:
        return {
            "provider": "google",
            "model_id": "gemini-2.0-flash"
        }
    
    # No fallback for other models
    return None


def _get_fallback_chain(provider: str) -> List[Dict[str, str]]:
    """
    Get multi-level fallback chain for a provider.
    
    Returns ordered list of fallback provider/model configs to try.
    Empty list if no fallbacks available.
    
    Args:
        provider: Primary provider name (google, azure, grok, aws)
        
    Returns:
        List of fallback configs, each with "provider" and "model_id" keys
    """
    FALLBACK_CHAINS = {
        "google": [
            {"provider": "azure", "model_id": "llama-4-scout-17b-16e"},
            {"provider": "grok", "model_id": "grok-4-fast-reasoning"},
            {"provider": "azure", "model_id": "gpt-4o"}
        ],
        "azure": [
            {"provider": "google", "model_id": "gemini-2.0-flash"},
            {"provider": "grok", "model_id": "grok-4-fast-reasoning"}
        ],
        "grok": [
            {"provider": "azure", "model_id": "gpt-4o"},
            {"provider": "google", "model_id": "gemini-2.0-flash"}
        ],
        "aws": [
            {"provider": "azure", "model_id": "gpt-4o"},
            {"provider": "google", "model_id": "gemini-2.0-flash"}
        ]
    }
    
    return FALLBACK_CHAINS.get(provider.lower(), [])


async def run_agent(
    *,
    user_id: str,
    input: str,
    agent_type: str = "chat",
    session_id: Optional[str] = None,
    stream: bool = False,
    project_id: Optional[str] = None,
    widget_id: Optional[str] = None,
    widget_config: Optional[Dict[str, Any]] = None,
    operation: Optional[str] = None,
    template_context: Optional[Dict[str, Any]] = None,
    user_info: Optional[Union[str, Dict[str, Any]]] = None,
    notepad_context: Optional[Dict[str, Any]] = None,
    provider: Optional[str] = None,
    model_id: Optional[str] = None,
    temperature: Optional[float] = None,
    max_tokens: Optional[int] = None,
    output_schema: Optional[type[BaseModel]] = None,
    context_profile: Optional[ContextProfile] = None,
    post_actions: Optional[list[str]] = None,
    tools: Optional[list] = None,
    extract_feedback: bool = False,  # NEW: Extract feedback signals from interaction
    tool_info: Optional[Dict[str, Any]] = None,  # Tool info from orchestrator (mentioned_systems, tools_available)
    **kwargs: Any,
):
    """
    ✨ UNIFIED AGENT EXECUTION - Single entry point for all agent operations.
    
    This is the ONE function you need. It handles everything:
    - Config creation (you don't touch AgentConfig or AgentInvocationConfig)
    - Prompt blocks (Universal Prompt System)
    - Streaming or non-streaming
    - Context enrichment
    - Execution
    
    Usage Examples:
    
        # Simple chat (non-streaming)
        result = await run_agent(
            user_id="user123",
            input="Tell me a joke"
        )
        logger.info(f"[AgentFactory] Result: {result.run_output.content}")
        
        # Streaming chat
        async for chunk in run_agent(
            user_id="user123",
            input="Tell me a story",
            stream=True
        ):
            logger.debug(f"[AgentFactory] SSE chunk: {chunk}")
        
        # Widget with Universal Prompt System
        result = await run_agent(
            user_id="user123",
            input="",  # Prompt composed from blocks
            agent_type="information_check",
            project_id="proj_123",
            widget_config={"familyIdentity": {...}},
            operation="information_check",
            template_context={"artifacts": [...], "siblings": [...]}
        )
        
        # Custom provider and settings
        result = await run_agent(
            user_id="user123",
            input="Hello",
            provider="azure",
            model_id="gpt-4o",
            temperature=0.7,
            max_tokens=2048
        )
        
        # Agent with tools (for orchestrator/background agents)
        from agno.tools import tool
        
        @tool
        async def create_widget(mission: str, project_id: str) -> str:
            \"\"\"Create a widget with a specific mission.\"\"\"
            # Implementation
            return "widget_id"
        
        result = await run_agent(
            user_id="user123",
            input="Analyze conversation for widget opportunities",
            agent_type="orchestrator",
            tools=[create_widget],
            project_id="proj_123"
        )
    
    Args:
        user_id: User identifier (REQUIRED)
        input: User input text (REQUIRED)
        agent_type: Agent type (default: "chat")
        session_id: Optional session/conversation ID
        stream: Enable streaming (returns AsyncGenerator)
        project_id: Project context for Universal Prompt System
        widget_id: Widget context for Universal Prompt System
        widget_config: Widget configuration for Universal Prompt System
        operation: Operation type for Universal Prompt System
        template_context: Variables for {{substitution}} in prompts
        user_info: User context for enrichment
        notepad_context: Notepad context
        provider: AI provider (google, azure, grok, aws)
        model_id: Model identifier
        temperature: Model temperature
        max_tokens: Max output tokens
        output_schema: Pydantic model for structured output
        context_profile: Context enrichment profile
        post_actions: Post-processing actions
        tools: Optional list of tools (functions decorated with @tool) for agent to use
        telemetry_context: Additional context for post-actions (passed via kwargs)
        **kwargs: Additional agent parameters
    
    Returns:
        AgentInvocationResult (non-streaming) or AsyncGenerator[str, None] (streaming)
    """
    from app.agents.agent_config import AgentConfig, AIModelConfig
    
    # CRITICAL: Ensure tools is always a list (matches test pattern: tools=[gmail_tools])
    # Normalize tools to list format for consistent handling
    tools_list = []
    if tools:
        if isinstance(tools, list):
            tools_list = tools
        else:
            tools_list = [tools]  # Wrap single tool in list
    
    # CRITICAL: Set tool_choice based on tools presence (matches test pattern: tool_choice="auto")
    # If tools exist, enable automatic tool calling; otherwise disable
    tool_choice_value = "auto" if tools_list else "none"
    
    # Build agent config 
    agent_config = AgentConfig(
        agent_type=agent_type,
        provider=provider or "google",
        model_id=model_id,
        output_schema=output_schema,
        tools=tools_list,  # Always a list (matches test pattern: tools=[gmail_tools])
        tool_choice=tool_choice_value,  # "auto" if tools exist, "none" otherwise (matches test pattern)
        model_settings=AIModelConfig(
            temperature=temperature,
            max_tokens=max_tokens
        ) if (temperature is not None or max_tokens is not None) else None
    )
    
    # Log tool configuration for debugging (matches test pattern verification)
    if tools_list:
        tool_names = [tool.__class__.__name__ if hasattr(tool, '__class__') else str(type(tool)) for tool in tools_list]
        logger.info(f"[run_agent] ✅ Tools configured: {len(tools_list)} tools ({', '.join(tool_names)}), tool_choice='{tool_choice_value}'")
    else:
        logger.debug(f"[run_agent] No tools configured, tool_choice='{tool_choice_value}'")
    
    # MANDATORY: Force add_datetime_to_context=True for ALL agents (no exceptions)
    agent_config.add_datetime_to_context = True
    
    # Build invocation config (Universal Prompt System always enabled)
    # Extract telemetry_context from kwargs if provided
    telemetry_context = kwargs.pop('telemetry_context', None)
    
    invocation_config = AgentInvocationConfig(
        user_id=user_id,
        session_id=session_id,
        project_id=project_id,
        widget_id=widget_id,
        widget_config=widget_config,
        operation=operation,
        template_context=template_context,
        context_profile=context_profile,
        post_actions=post_actions if post_actions is not None else [],
        telemetry_context=telemetry_context,  # ✅ Pass telemetry_context for post-actions
        tool_info=tool_info,  # ✅ Pass tool_info for tool-based prompt loading
        artifact_type=kwargs.pop('artifact_type', None)  # ✅ Pass artifact_type for artifact-specific prompts
    )
    
    # Create agent
    # 🔮 ORACLE PHASE 4: Pass project_id/widget_id to create_agent for telemetry
    agent = create_agent(
        user_id=user_id,
        session_id=session_id,
        user_info=user_info,
        agent_config=agent_config,  # Tools now passed via agent_config
        notepad_context=notepad_context,
        project_id=project_id,  # Explicitly pass for telemetry
        widget_id=widget_id,    # Explicitly pass for telemetry
        **kwargs
    )
    
    # Create and execute invocation
    invocation = AgentInvocation(
        agent=agent,
        invocation_config=invocation_config,
        agent_config=agent_config
    )
    
    # Attempt primary provider with fallback logic
    try:
        result = await invocation.execute(input=input, stream=stream)
        
        # Extract feedback signals if requested
        if extract_feedback and not stream and isinstance(result, AgentInvocationResult):
            from app.services.unified_feedback_service import get_unified_feedback_service
            
            unified_feedback_service = get_unified_feedback_service()
            feedback_signals = await unified_feedback_service.extract_feedback_signals(
                user_input=input,
                llm_response=result.run_output.content if hasattr(result.run_output, 'content') else None,
                explicit_rating=None,
                user_actions=None
            )
            result.feedback_signals = feedback_signals
        
        return result
        
    except Exception as primary_error:
        # Check if system is shutting down - don't attempt fallbacks
        shutdown_manager = get_shutdown_manager()
        if shutdown_manager._is_shutting_down:
            logger.warning(
                f"[AgentFactory] System is shutting down, skipping fallback chain for "
                f"{agent_config.provider}/{agent_config.model_id}"
            )
            raise primary_error
        
        # Get multi-level fallback chain for provider
        fallback_chain = _get_fallback_chain(agent_config.provider)
        last_error = primary_error
        
        logger.warning(
            f"[AgentFactory] Primary model failed ({agent_config.provider}/{agent_config.model_id}), "
            f"attempting fallback chain with {len(fallback_chain)} providers - {str(primary_error)}"
        )
        
        # Try each fallback provider in sequence
        for fallback_index, fallback_config in enumerate(fallback_chain):
            # Check shutdown state before each fallback attempt
            if shutdown_manager._is_shutting_down:
                logger.warning(
                    f"[AgentFactory] Shutdown detected during fallback {fallback_index + 1}, aborting chain"
                )
                break
            
            fallback_provider = fallback_config["provider"]
            fallback_model_id = fallback_config["model_id"]
            
            try:
                logger.info(
                    f"[AgentFactory] Attempting fallback {fallback_index + 1}/{len(fallback_chain)}: "
                    f"{fallback_provider}/{fallback_model_id}"
                )
                
                # Create fallback agent config with different provider/model
                fallback_agent_config = AgentConfig(
                    agent_type=agent_type,
                    provider=fallback_provider,
                    model_id=fallback_model_id,
                    output_schema=output_schema,
                    tools=tools,
                    tool_choice="auto" if tools else "none",
                    add_datetime_to_context=True,
                    model_settings=agent_config.model_settings
                )
                
                # Create fallback agent
                fallback_agent = create_agent(
                    user_id=user_id,
                    session_id=session_id,
                    user_info=user_info,
                    agent_config=fallback_agent_config,
                    notepad_context=notepad_context,
                    project_id=project_id,
                    widget_id=widget_id,
                    **kwargs
                )
                
                # Execute with fallback
                fallback_invocation = AgentInvocation(
                    agent=fallback_agent,
                    invocation_config=invocation_config,
                    agent_config=fallback_agent_config
                )
                result = await fallback_invocation.execute(input=input, stream=stream)
                
                logger.info(
                    f"[AgentFactory] ✅ Fallback {fallback_index + 1} succeeded: {fallback_provider}/{fallback_model_id}"
                )
                
                # Extract feedback signals if requested
                if extract_feedback and not stream and isinstance(result, AgentInvocationResult):
                    from app.services.unified_feedback_service import get_unified_feedback_service
                    unified_feedback_service = get_unified_feedback_service()
                    feedback_signals = await unified_feedback_service.extract_feedback_signals(
                        user_input=input,
                        llm_response=result.run_output.content if hasattr(result.run_output, 'content') else None,
                        explicit_rating=None,
                        user_actions=None
                    )
                    result.feedback_signals = feedback_signals
                
                return result
            except Exception as fallback_error:
                last_error = fallback_error
                logger.warning(
                    f"[AgentFactory] Fallback {fallback_index + 1}/{len(fallback_chain)} failed "
                    f"({fallback_provider}/{fallback_model_id}): {str(fallback_error)}"
                )
                # Continue to next fallback in chain
                continue
        
        # All fallbacks exhausted - log error and raise last error
        logger.error(
            f"[AgentFactory] ❌ All fallback providers exhausted for {agent_config.provider}/{agent_config.model_id}. "
            f"Tried {len(fallback_chain)} fallbacks. Last error: {str(last_error)}"
        )
        raise last_error




