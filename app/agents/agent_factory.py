"""
Agent Factory - Multi-provider agent creation with clean abstractions.

**Registry Singularity (PT:5, L:VI):** This factory uses AgentType directly from
agent_registry.py (SSOT). NO AgentConfig translation layer - Registry → Builder (1 layer).

**Why:** Eliminated AgentConfig to achieve true SSOT. User changes agent config by
editing ONLY agent_registry.py. No need to understand multiple files.

**Usage:**
    agent = create_agent(user_id="user123", agent_type="chat")
    # All config comes from agent_registry.py (SSOT)

See agent_registry.py for all agent configurations (PT:5).
"""
from typing import Optional, Union, Dict, Any, AsyncGenerator, List
from pydantic import BaseModel
import logging

from agno.agent import Agent
from app.agents.agent_registry import ModelProvider, AgentType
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
from app.agents.agent_registry import get_agent_type_config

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
    # Use registry config for credential_probe (minimal config)
    probe_config = get_agent_type_config("credential_probe")
    if not probe_config:
        # Fallback minimal config
        from app.agents.agent_registry import AgentType
        probe_config = AgentType(
            name="credential_probe",
            prompt_files=[],
            platform_prompts=[],
            default_provider=normalized_name,
            default_model=model_id or "gemini-2.0-flash"
        )
    
    return build_provider_config(
        provider=normalized_name,
        model_id=model_id or probe_config.default_model,
        model_settings=probe_config.model_settings,
        api_key=None,  # Runtime override, not from registry
        endpoint=None,
        api_version=None,
        deployment=None,
        project_id=None,
        location=None,
        aws_access_key=None,
        aws_secret_key=None,
        aws_region=None,
    )


def create_agent(
    user_id: str, 
    session_id: Optional[str] = None,
    user_info: Optional[Union[str, Dict[str, Any]]] = None,
    agent_type: Optional[str] = None,
    agent_config: Optional[AgentType] = None,
    notepad_context: Optional[Dict[str, Any]] = None,
    response_model: Optional[BaseModel] = None,
    additional_context: Optional[Dict[str, Any]] = None,
    # Runtime overrides (from env, not registry)
    api_key: Optional[str] = None,
    endpoint: Optional[str] = None,
    api_version: Optional[str] = None,
    deployment: Optional[str] = None,
    project_id: Optional[str] = None,
    location: Optional[str] = None,
    aws_access_key: Optional[str] = None,
    aws_secret_key: Optional[str] = None,
    aws_region: Optional[str] = None,
    **kwargs
) -> Agent:
    """
    Creates a configured agent with multi-provider support (Google, Azure, Grok, AWS).
    
    Parameters:
        user_id: User identifier for agent context
        session_id: Optional session identifier
        user_info: Optional user metadata (dict or JSON string)
        agent_type: Agent type for prompt loading (e.g., "chat", "conversation_title")
        agent_config: AgentType from registry (takes precedence over agent_type)
        notepad_context: Current notepad content and title for context
        response_model: Optional Pydantic model for structured output
        additional_context: Additional context to include in dependencies
        api_key, endpoint, deployment, etc.: Runtime provider overrides (from env, not registry)
        **kwargs: Additional parameters passed to Agent constructor
    
    Returns:
        Configured Agno Agent instance
    """
    # Get registry config from agent_type if not provided
    if agent_config is None:
        registry_config = get_agent_type_config(agent_type or "chat")
        if not registry_config:
            # Fallback to chat if unknown type, but log warning
            logger.warning(f"[AgentFactory] Unknown agent type '{agent_type}', falling back to 'chat'")
            registry_config = get_agent_type_config("chat")
    else:
        registry_config = agent_config
    
    # Merge additional_context if provided
    if additional_context:
        if registry_config.additional_context:
            merged_context = {**registry_config.additional_context, **additional_context}
        else:
            merged_context = additional_context
    else:
        merged_context = registry_config.additional_context
    
    # MANDATORY: Force add_datetime_to_context=True for ALL agents (no exceptions)
    # Create a copy to avoid mutating registry
    from dataclasses import replace
    registry_config = replace(registry_config, add_datetime_to_context=True)
    if merged_context:
        registry_config = replace(registry_config, additional_context=merged_context)
    
    # ALL PROMPTS NOW COME FROM CONVEX - NO .TXT FILE LOADING
    # Prompts are composed dynamically in AgentInvocation via Universal Prompt System
    logger.info(f"[AgentFactory] Creating agent '{registry_config.name}' - prompts loaded from Convex")
    
    # Build agent dependencies
    dependencies = build_agent_context(
        user_id=user_id,
        session_id=session_id,
        user_info=user_info,
        notepad_context=notepad_context,
        additional_context=merged_context if merged_context else None
    )
    
    # Create model using provider registry
    # Runtime overrides (api_key, endpoint, etc.) come from kwargs/env, not registry
    provider_config = build_provider_config(
        provider=registry_config.default_provider,
        model_id=registry_config.default_model,
        model_settings=registry_config.model_settings,
        api_key=api_key,
        endpoint=endpoint,
        api_version=api_version,
        deployment=deployment,
        project_id=project_id,
        location=location,
        aws_access_key=aws_access_key,
        aws_secret_key=aws_secret_key,
        aws_region=aws_region,
    )
    model = create_model_from_provider_config(registry_config.default_provider, provider_config)
    
    # Build agent kwargs (NO prompts - all from Convex)
    agent_kwargs = build_agent_kwargs(
        agent_config=registry_config,
        model=model,
        user_id=user_id,
        session_id=session_id,
        dependencies=dependencies,
        **kwargs
    )
    
    logger.info(f"[AGENT_FACTORY] Creating agent with:")
    logger.info(f"  - Agent Type: {registry_config.name}")
    logger.info(f"  - Provider: {registry_config.default_provider}")
    logger.info(f"  - Model ID: {registry_config.default_model}")
    logger.info(f"  - Output Schema: {registry_config.output_schema.__name__ if registry_config.output_schema else 'None'}")
    logger.info(f"  - Add DateTime to Context: {registry_config.add_datetime_to_context} (MANDATORY)")
    logger.info(f"  - Prompts: Loaded from Convex via Universal Prompt System")
    
    # Create agent
    agent = Agent(**agent_kwargs)
    
    # Telemetry is handled by AgentInvocation.execute() for all execution paths
    # No wrapper needed - usage tracking happens after agent execution completes
    
    return agent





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
    from app.agents.agent_registry import AIModelConfig
    from dataclasses import replace
    
    # Get registry config
    registry_config = get_agent_type_config(agent_type)
    if not registry_config:
        raise ValueError(f"Unknown agent type: {agent_type}")

    # Apply overrides to registry config (create copy to avoid mutating registry)
    # Provider/model overrides
    effective_provider = provider or registry_config.default_provider
    effective_model_id = model_id or registry_config.default_model
    
    # Model settings overrides
    model_settings = registry_config.model_settings
    if temperature is not None or max_tokens is not None:
        base_settings = model_settings or AIModelConfig()
        # Create new settings with overrides
        model_settings = AIModelConfig(
            temperature=temperature if temperature is not None else base_settings.temperature,
            max_tokens=max_tokens if max_tokens is not None else base_settings.max_tokens,
            top_p=base_settings.top_p,
            top_k=base_settings.top_k,
            frequency_penalty=base_settings.frequency_penalty,
            presence_penalty=base_settings.presence_penalty,
            stop=base_settings.stop,
            stop_sequences=base_settings.stop_sequences,
            seed=base_settings.seed,
        )
    
    # Create updated config with overrides
    updated_config = replace(
        registry_config,
        default_provider=effective_provider,
        default_model=effective_model_id,
        model_settings=model_settings,
        output_schema=output_schema or registry_config.output_schema,
        tools=tools or registry_config.tools,
        tool_choice="auto" if tools else registry_config.tool_choice,
        add_datetime_to_context=True  # MANDATORY
    )
    
    # Build invocation config (Universal Prompt System always enabled)
    # Extract telemetry_context from kwargs if provided
    telemetry_context = kwargs.pop('telemetry_context', None)
    
    # CRITICAL: Use post_actions from registry if not explicitly provided (PT:52)
    # This ensures registry-defined post-actions (e.g., StoreToolExecutorA2ANote) are always used
    # Pattern: Registry is SSOT for agent configuration - never default to empty list
    # Wall of Shame: 2025-01-27 - Defaulted to [] instead of registry post_actions → tool_artifact_executor post-actions never executed
    effective_post_actions = post_actions if post_actions is not None else (registry_config.post_actions or [])
    
    logger.info(
        f"[AgentFactory] 🔍 Post-actions resolution | "
        f"agent_type={agent_type} | "
        f"post_actions param={post_actions} | "
        f"registry_config.post_actions={registry_config.post_actions} | "
        f"effective_post_actions={effective_post_actions}"
    )
    
    invocation_config = AgentInvocationConfig(
        user_id=user_id,
        session_id=session_id,
        project_id=project_id,
        widget_id=widget_id,
        widget_config=widget_config,
        operation=operation,
        template_context=template_context,
        context_profile=context_profile,
        post_actions=effective_post_actions,
        telemetry_context=telemetry_context,  # ✅ Pass telemetry_context for post-actions
        artifact_type=kwargs.pop('artifact_type', None),  # ✅ Pass artifact_type for artifact-specific prompts
        agent_id=kwargs.pop('agent_id', None)  # ✅ Pass agent_id for agent-specific prompts
    )
    
    # Create agent
    # 🔮 ORACLE PHASE 4: Pass project_id/widget_id to create_agent for telemetry
    agent = create_agent(
        user_id=user_id,
        session_id=session_id,
        user_info=user_info,
        agent_config=updated_config,  # Use AgentType directly
        notepad_context=notepad_context,
        project_id=project_id,  # Explicitly pass for telemetry
        widget_id=widget_id,    # Explicitly pass for telemetry
        **kwargs
    )
    
    # Create and execute invocation
    invocation = AgentInvocation(
        agent=agent,
        invocation_config=invocation_config,
        agent_config=updated_config  # Use AgentType directly
    )
    
    # === CRYSTAL OS INTEGRATION (Phase 5) ===
    # NOTE: Feature-flagged, only enabled if ENABLE_CRYSTAL_OS=true
    # Uses Crystal OS for learning and evolution when enabled
    # Supports both streaming and non-streaming via Crystal.stream() and Crystal.run_once()
    from app.config import ENABLE_CRYSTAL_OS
    use_crystal_os = ENABLE_CRYSTAL_OS  # Enable for both streaming and non-streaming
    
    if use_crystal_os:
        try:
            # Import Crystal OS (may not be installed)
            from crystal import Crystal, to_result, context_to_list
            
            # Convert context if provided
            crystal_context = None
            if context_profile:
                crystal_context = context_to_list(context_profile, format="backend")
            
            # Handle streaming vs non-streaming
            if stream:
                # STREAMING: Use Crystal OS streaming for real-time responses
                async def crystal_stream_generator():
                    """Stream Crystal OS events and convert to backend SSE format."""
                    import json
                    
                    # Get or create Crystal system for this user:agent (same pattern as run_once)
                    system = await Crystal._get_or_create_system(
                        user_id=user_id,
                        agent_type=agent_type
                    )
                    
                    # Stream execution events from Crystal OS system
                    full_content = ""
                    async for event in system.stream(task=input, context=crystal_context):
                        event_type = event.get("type", "unknown")
                        event_data = event.get("data", {})
                        
                        # Convert Crystal OS events to backend SSE format
                        if event_type == "result":
                            # Final result - extract content
                            content = event_data.get("output") or event_data.get("crystallized_solution", "")
                            if content:
                                full_content += content
                                chunk_data = json.dumps({"type": "content", "data": content})
                                yield f"data: {chunk_data}\n\n"
                        elif event_type == "quality_update":
                            # Quality update - forward as metadata (optional, for debugging)
                            quality_data = json.dumps({
                                "type": "quality_update",
                                "data": {
                                    "quality": event_data.get("quality"),
                                    "r_factor": event_data.get("r_factor")
                                }
                            })
                            yield f"data: {quality_data}\n\n"
                        elif event_type in ["chunk", "token", "content"]:
                            # Content chunks - forward directly
                            content = event_data.get("data", "") or event_data.get("content", "")
                            if content:
                                full_content += content
                                chunk_data = json.dumps({"type": "content", "data": content})
                                yield f"data: {chunk_data}\n\n"
                    
                    # Save system state after streaming completes (same as run_once)
                    # This ensures learning and evolution persist
                    await Crystal._save_system_state(user_id=user_id, agent_type=agent_type, system=system)
                    
                    # Send completion
                    complete_data = json.dumps({
                        "type": "complete",
                        "data": {
                            "response_length": len(full_content)
                        }
                    })
                    yield f"data: {complete_data}\n\n"
                    yield "data: [DONE]\n\n"
                
                logger.info(f"[AgentFactory] ✅ Crystal OS streaming started for user {user_id}, agent_type {agent_type}")
                return crystal_stream_generator()
            
            else:
                # NON-STREAMING: Use Crystal.run_once() for complete result
                crystal_result = await Crystal.run_once(
                    task=input,
                    user_id=user_id,
                    agent_type=agent_type,
                    context=crystal_context,
                )
                
                # Translate result to backend format
                backend_result = to_result(crystal_result, format="backend")
                
                # Convert to AgentInvocationResult-like structure
                from app.models.agent_invocation_models import AgentInvocationResult
                from agno.run.agent import RunOutput
                from app.models.agno_run_event_model import AgnoRunEvent
                
                # Build RunOutput from Crystal OS result
                # Note: RunOutput only accepts 'content' parameter, not 'output_data'
                # output_data is accessed via AgentInvocationResult.output_data property
                run_output = RunOutput(
                    content=backend_result.get("run_output", {}).get("content", "")
                )
                
                # Build events list
                # Map Crystal OS event format to AgnoRunEvent format:
                # - "type" → "event_type" (required)
                # - "timestamp" → "created_at" (optional, convert to int milliseconds)
                # - "data" → "event" (optional)
                events = []
                for event in backend_result.get("events", []):
                    # Convert timestamp to int milliseconds if present
                    created_at = None
                    if event.get("timestamp"):
                        timestamp = event.get("timestamp")
                        # If timestamp is already int, use as-is; otherwise convert
                        if isinstance(timestamp, (int, float)):
                            created_at = int(timestamp * 1000) if timestamp < 1e10 else int(timestamp)
                    
                    events.append(AgnoRunEvent(
                        event_type=event.get("type", "result"),  # Required field
                        created_at=created_at,  # Optional, converted to int milliseconds
                        event=event.get("data", {})  # Optional event payload
                    ))
                
                # Create AgentInvocationResult
                result = AgentInvocationResult(
                    run_output=run_output,
                    events=events
                )
                
                logger.info(f"[AgentFactory] ✅ Crystal OS execution completed for user {user_id}, agent_type {agent_type}")
                return result
            
        except ImportError:
            # Crystal OS package not available - fall through to normal execution
            logger.warning("[AgentFactory] ⚠️ Crystal OS enabled but package not available, falling back to normal execution")
        except Exception as crystal_error:
            # Crystal OS execution failed - fall through to normal execution
            logger.error(f"[AgentFactory] ❌ Crystal OS execution failed: {crystal_error}, falling back to normal execution", exc_info=True)
    
    # Attempt primary provider with fallback logic (normal execution)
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
                f"{registry_config.default_provider}/{registry_config.default_model}"
            )
            raise primary_error
        
        # Get multi-level fallback chain from registry
        fallback_chain = registry_config.fallback_chain
        last_error = primary_error
        
        logger.warning(
            f"[AgentFactory] Primary model failed ({effective_provider}/{effective_model_id}), "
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
                
                # Create fallback config with different provider/model
                fallback_updated_config = replace(
                    updated_config,
                    default_provider=fallback_provider,
                    default_model=fallback_model_id,
                    tool_choice="auto" if tools else "none"
                )
                
                # Create fallback agent
                fallback_agent = create_agent(
                    user_id=user_id,
                    session_id=session_id,
                    user_info=user_info,
                    agent_config=fallback_updated_config,
                    notepad_context=notepad_context,
                    project_id=project_id,
                    widget_id=widget_id,
                    **kwargs
                )
                
                # Execute with fallback
                fallback_invocation = AgentInvocation(
                    agent=fallback_agent,
                    invocation_config=invocation_config,
                    agent_config=fallback_updated_config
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
            f"[AgentFactory] ❌ All fallback providers exhausted for {effective_provider}/{effective_model_id}. "
            f"Tried {len(fallback_chain)} fallbacks. Last error: {str(last_error)}"
        )
        raise last_error




