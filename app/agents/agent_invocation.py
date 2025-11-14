"""
Agent Invocation - Unified orchestration wrapper for agent execution.

Handles the full execution pipeline:
- Prompt block composition (Universal Prompt System - ALWAYS ENABLED)
- Context enrichment (vector search, user info, etc.)
- Agent execution with telemetry (streaming and non-streaming)
- Post-processing actions
"""
from typing import Optional, Dict, Any, List, Union, AsyncGenerator, TYPE_CHECKING
import logging
import json
from datetime import datetime

from agno.agent import Agent
from app.models.agent_invocation_models import AgentInvocationConfig, AgentInvocationResult
from app.agents.shared.run_event_logger import run_agent_with_events

if TYPE_CHECKING:
    from app.agents.agent_config import AgentConfig

logger = logging.getLogger(__name__)


class AgentInvocation:
    """Unified orchestration wrapper for executing agents with context enrichment and post-processing."""

    def __init__(
        self,
        *,
        agent: Agent,
        invocation_config: AgentInvocationConfig,
        agent_config: 'AgentConfig',  # Import from agent_config
    ) -> None:
        self._agent = agent
        self._invocation_config = invocation_config
        self._agent_config = agent_config
        self._context_cache: Optional[Dict[str, Any]] = None
        self._prompt_blocks_used: List[Any] = []  # Track for learning loop

    async def _track_usage_once(self, run_output: Any) -> None:
        """
        🔥 BRUTAL SINGLE-TRACKING: Track usage EXACTLY ONCE per LLM call.
        
        Called from ALL execution paths after LLM completes:
        - Non-streaming with tools (after agent.arun())
        - Non-streaming without tools (after run_agent_with_events())
        - Streaming (after streaming completes)
        
        Uses run_id for idempotency - prevents duplicates from retries or recursive calls.
        Only tracks non-chat agents (chat agents are excluded from usage tracking).
        """
        try:
            from app.utils.runoutput_utils import extract_metrics_from_runoutput
            from app.services.usage_logger import log_agent_usage
            
            # Extract metrics
            metrics = extract_metrics_from_runoutput(run_output)
            if not metrics:
                logger.debug(f"[AgentInvocation] No metrics found in run_output - skipping usage tracking")
                return
            
            # Extract model info + run_id (CRITICAL for idempotency)
            provider = getattr(run_output, "model_provider", "unknown")
            model_id = getattr(run_output, "model", "unknown")
            run_id = getattr(run_output, "run_id", None)
            
            if not run_id:
                logger.warning(f"[AgentInvocation] ⚠️ No run_id in run_output - cannot ensure idempotency")
                # Still log but without idempotency protection
                run_id = None
            
            # 🔥 BRUTAL: Log usage ONCE with idempotency check
            await log_agent_usage(
                user_id=self._invocation_config.user_id,
                agent_type=self._agent_config.agent_type,
                metrics=metrics,
                provider=provider,
                model_id=model_id,
                session_id=self._invocation_config.session_id,
                project_id=self._invocation_config.project_id,
                run_id=run_id,  # 🔥 CRITICAL: Pass run_id for idempotency
            )
            logger.debug(f"[AgentInvocation] ✅ Usage tracked: {self._agent_config.agent_type} (run_id={run_id})")
        except Exception as e:
            # Non-blocking: Don't fail agent execution if logging fails
            logger.warning(f"[AgentInvocation] Usage tracking failed: {e}", exc_info=True)

    async def execute(
        self, 
        *, 
        input: Any, 
        stream: bool = False,
        **run_kwargs: Any
    ) -> Union[AgentInvocationResult, AsyncGenerator[str, None]]:
        """
        Execute the agent with full pipeline: prompts → context → run → post actions.
        
        Args:
            input: User input
            stream: If True, returns AsyncGenerator for SSE streaming
            **run_kwargs: Additional kwargs for agent.run_async()
        
        Returns:
            AgentInvocationResult (non-streaming) or AsyncGenerator[str, None] (streaming)
        """
        # Store run_kwargs for post actions
        self._run_kwargs = run_kwargs
        
        # Step 0: Prompt Block Composition (Universal Prompt System - ALWAYS ENABLED)
        # Tool instructions now come from email_tools.txt prompt block (loaded conditionally)
        # Platform blocks load FIRST, so tool instructions will be at the beginning automatically
        from app.agents.prompt_composition_helper import compose_prompt_from_blocks
        
        result = await compose_prompt_from_blocks(
            invocation_config=self._invocation_config,
            agent_type=self._agent_config.agent_type,
            user_input=input,
            provider=self._agent_config.provider  # For Azure jailbreak filter protection
        )
        
        enriched_input = input
        if result:
            composed_prompt, blocks_used = result
            enriched_input = composed_prompt
            self._prompt_blocks_used = blocks_used
            logger.info(
                f"[AgentInvocation] Composed prompt: {len(composed_prompt)} chars from {len(blocks_used)} blocks"
            )
        else:
            logger.warning(f"[AgentInvocation] No prompt blocks found for agent '{self._agent_config.agent_type}'")
        
        # Step 1: Context Enrichment (ALWAYS include A2A notes, even if no profile)
        # A2A notes are critical for agent coordination - always fetch them
        if self._invocation_config.context_profile:
            enriched_context = await self._enrich_context(enriched_input)
            enriched_input = self._build_enriched_input(enriched_input, enriched_context)
            self._context_cache = enriched_context
        else:
            # No context profile - but still fetch A2A notes for agent coordination
            enriched_context = await self._enrich_context_minimal(enriched_input)
            enriched_input = self._build_enriched_input(enriched_input, enriched_context)
            self._context_cache = enriched_context
        
        # 🔍 DEBUG: Raw enriched_input dump before execution
        if isinstance(enriched_input, str):
            tool_instructions_pos = enriched_input.find("**AVAILABLE TOOLS:**") if "**AVAILABLE TOOLS:**" in enriched_input else -1
            logger.debug(f"[AgentInvocation] RAW enriched_input (first 2000 chars): {enriched_input[:2000]}")
            logger.debug(f"[AgentInvocation] RAW enriched_input length: {len(enriched_input)} chars")
            logger.debug(f"[AgentInvocation] RAW tool instructions position: {tool_instructions_pos}")
        
        # Step 2: Execute with streaming or non-streaming
        if stream:
            # NEW: Streaming path
            return self._execute_streaming(enriched_input, **run_kwargs)
        else:
            # EXISTING: Non-streaming path
            return await self._execute_non_streaming(enriched_input, **run_kwargs)
    
    async def _execute_non_streaming(
        self, 
        enriched_input: Any, 
        **run_kwargs: Any
    ) -> AgentInvocationResult:
        """Execute agent in non-streaming mode (original behavior)."""
        # Step 2: Run Agent with Telemetry
        telemetry_context = self._build_telemetry_context()
        
        # Check if agent has async tools - if so, use async execution
        has_tools = bool(self._agent.tools)
        
        if has_tools:
            # Call agent.arun() directly for async tool support
            # NOTE: This bypasses run_agent_with_events() which only supports sync execution
            # CRITICAL: agent.arun() should automatically use tools if agent.tools is set and tool_choice="auto"
            logger.debug(f"[AgentInvocation] 🔍 Calling agent.arun() with input length: {len(str(enriched_input))} chars")
            run_output = await self._agent.arun(
                enriched_input,
                stream=False,
                **run_kwargs
            )
            logger.debug(f"[AgentInvocation] 🔍 agent.arun() completed, run_output type: {type(run_output)}")
            
            # 🔥 BRUTAL SINGLE-TRACKING: Track usage ONCE after LLM completes (non-chat only)
            if self._agent_config.agent_type != "chat":
                await self._track_usage_once(run_output)
            
            # 🔧 CRITICAL FIX: Track tool calls in Convex (matches run_agent_with_events pattern)
            from app.agents.shared.run_event_logger import _log_tool_calls_async
            _log_tool_calls_async(run_output, telemetry_context)
            
            # 🔍 DEBUG: Raw run_output dump after execution
            tool_calls_list = []
            if hasattr(run_output, 'tool_calls') and run_output.tool_calls:
                tool_calls_list = list(run_output.tool_calls) if not isinstance(run_output.tool_calls, list) else run_output.tool_calls
            elif hasattr(run_output, 'messages') and run_output.messages:
                for msg in run_output.messages:
                    if hasattr(msg, 'tool_calls') and msg.tool_calls:
                        if isinstance(msg.tool_calls, list):
                            tool_calls_list.extend(msg.tool_calls)
                        else:
                            tool_calls_list.append(msg.tool_calls)
            
            logger.debug(f"[AgentInvocation] RAW run_output structure: {json.dumps({
                'type': type(run_output).__name__,
                'attributes': [attr for attr in dir(run_output) if not attr.startswith('_')],
                'content_preview': str(run_output.content)[:500] if hasattr(run_output, 'content') else 'N/A',
                'tool_calls': [{
                    'name': getattr(tc, 'name', 'unknown'),
                    'args': getattr(tc, 'args', {})
                } for tc in tool_calls_list]
            }, indent=2)}")
            
            # Extract tool call information from run_output for tracking
            # CRITICAL: Check both run_output.tool_calls (direct) and run_output.messages (agno v2.0 pattern)
            events = []
            tool_calls_to_track = []
            
            # Check 1: Direct tool_calls attribute
            if hasattr(run_output, 'tool_calls') and run_output.tool_calls:
                tool_calls_to_track = list(run_output.tool_calls) if not isinstance(run_output.tool_calls, list) else run_output.tool_calls
            
            # Check 2: Tool calls in messages (agno v2.0 pattern)
            elif hasattr(run_output, 'messages') and run_output.messages:
                for msg in run_output.messages:
                    if hasattr(msg, 'tool_calls') and msg.tool_calls:
                        # Handle both list and single tool_call
                        if isinstance(msg.tool_calls, list):
                            tool_calls_to_track.extend(msg.tool_calls)
                        else:
                            tool_calls_to_track.append(msg.tool_calls)
            
            if tool_calls_to_track:
                # Convert tool calls to event format for consistent tracking
                tool_call_names = []
                for idx, tool_call in enumerate(tool_calls_to_track):
                    # Handle different tool_call structures (agno v2.0 vs v2.1+)
                    # Pattern 1: tool_call.name (agno v2.1+)
                    if hasattr(tool_call, 'name'):
                        tool_name = tool_call.name
                        tool_args = getattr(tool_call, 'args', {}) or getattr(tool_call, 'arguments', {})
                    # Pattern 2: tool_call.function.name (agno v2.0 - from example code)
                    elif hasattr(tool_call, 'function'):
                        tool_name = tool_call.function.name if hasattr(tool_call.function, 'name') else 'unknown'
                        tool_args = tool_call.function.arguments if hasattr(tool_call.function, 'arguments') else {}
                    else:
                        tool_name = str(tool_call)
                        tool_args = {}
                    
                    tool_result = getattr(tool_call, 'result', None)
                    tool_error = getattr(tool_call, 'error', None)
                    tool_call_names.append(tool_name)
                    
                    # 🔍 DEBUG: Log detailed tool call information
                    logger.debug(
                        f"[AgentInvocation] 🔧 Tool call {idx + 1}/{len(tool_calls_to_track)}: "
                        f"name={tool_name}, args={tool_args}, "
                        f"success={tool_error is None}, error={tool_error}"
                    )
                    if tool_result:
                        result_preview = str(tool_result)[:200] if len(str(tool_result)) > 200 else str(tool_result)
                        logger.debug(f"[AgentInvocation] 🔧 Tool call result preview: {result_preview}...")
                    
                    event_dict = {
                        "type": "tool_call",
                        "name": tool_name,
                        "args": tool_args,
                        "result": tool_result
                    }
                    events.append(event_dict)
                
                logger.info(
                    f"[AgentInvocation] ✅ Tool calls executed: {len(events)} calls | "
                    f"Tools used: {', '.join(tool_call_names)}"
                )
            else:
                logger.debug(
                    f"[AgentInvocation] 🔍 No tool calls found in async run_output. "
                    f"Agent has {len(self._agent.tools)} tools attached. "
                    f"Checked: run_output.tool_calls={hasattr(run_output, 'tool_calls')}, "
                    f"run_output.messages={hasattr(run_output, 'messages')}"
                )
                if hasattr(run_output, 'tool_calls'):
                    logger.debug(
                        f"[AgentInvocation] 🔍 run_output.tool_calls value: {run_output.tool_calls} "
                        f"(type: {type(run_output.tool_calls)})"
                    )
                if hasattr(run_output, 'messages'):
                    logger.debug(
                        f"[AgentInvocation] 🔍 run_output.messages: {len(run_output.messages)} messages, "
                        f"checking each for tool_calls..."
                    )
                    for idx, msg in enumerate(run_output.messages):
                        if hasattr(msg, 'tool_calls'):
                            logger.debug(
                                f"[AgentInvocation] 🔍 Message {idx}: has tool_calls={bool(msg.tool_calls)}, "
                                f"value={msg.tool_calls}"
                            )
        else:
            logger.debug(f"[AgentInvocation] 🔍 Agent has no tools attached (tools={self._agent.tools})")
            # Use sync execution for agents without tools (original behavior)
            run_output, events = run_agent_with_events(
                self._agent,
                telemetry_context=telemetry_context,
                input=enriched_input,
                **run_kwargs,
            )
            
            # 🔥 BRUTAL SINGLE-TRACKING: Track usage ONCE after LLM completes (non-chat only)
            if self._agent_config.agent_type != "chat":
                await self._track_usage_once(run_output)
            
            # 🔍 DEBUG: Raw run_output dump after execution (no tools path)
            tool_calls_list = []
            if hasattr(run_output, 'tool_calls') and run_output.tool_calls:
                tool_calls_list = list(run_output.tool_calls) if not isinstance(run_output.tool_calls, list) else run_output.tool_calls
            elif hasattr(run_output, 'messages') and run_output.messages:
                for msg in run_output.messages:
                    if hasattr(msg, 'tool_calls') and msg.tool_calls:
                        if isinstance(msg.tool_calls, list):
                            tool_calls_list.extend(msg.tool_calls)
                        else:
                            tool_calls_list.append(msg.tool_calls)
            
            logger.debug(f"[AgentInvocation] RAW run_output structure: {json.dumps({
                'type': type(run_output).__name__,
                'attributes': [attr for attr in dir(run_output) if not attr.startswith('_')],
                'content_preview': str(run_output.content)[:500] if hasattr(run_output, 'content') else 'N/A',
                'tool_calls': [{
                    'name': getattr(tc, 'name', 'unknown'),
                    'args': getattr(tc, 'args', {})
                } for tc in tool_calls_list]
            }, indent=2)}")
        
        # Step 3: Execute Post Actions
        if self._invocation_config.post_actions:
            await self._execute_post_actions(run_output, events)
        
        return AgentInvocationResult(run_output=run_output, events=events)
    
    async def _execute_streaming(
        self, 
        enriched_input: Any, 
        **run_kwargs: Any
    ) -> AsyncGenerator[str, None]:
        """
        Execute agent in streaming mode using Agno's native streaming.
        
        Yields SSE-formatted chunks: data: {json}\n\n
        
        Usage Tracking:
        - Non-chat agents track usage via _track_usage_once() after streaming completes
        - Uses run_id for idempotency to prevent duplicate logs
        - Chat agents are excluded from usage tracking
        """
        from agno.run.agent import RunOutput
        from app.models.agno_run_event_model import AgnoRunEvent
        
        try:
            # Track start time and build telemetry context
            start_time = datetime.now()
            telemetry_context = self._build_telemetry_context()
            
            # Use Agno's native streaming: agent.arun(stream=True)
            full_response = ""
            final_run_output = None
            
            async for chunk in self._agent.arun(
                enriched_input,
                stream=True,  # Enable Agno streaming
                **run_kwargs
            ):
                # Check if this is the final RunOutput
                if isinstance(chunk, RunOutput):
                    final_run_output = chunk
                    # Store for usage tracking at agent_factory level
                    self._final_run_output = final_run_output
                    continue  # Don't yield RunOutput as SSE
                
                # Format as SSE
                chunk_data = json.dumps({"type": "content", "data": chunk.content})
                yield f"data: {chunk_data}\n\n"
                
                # Accumulate for result tracking
                full_response += chunk.content
            
            # Ensure final_run_output is stored even if not found in stream
            if final_run_output:
                self._final_run_output = final_run_output
            
            # Track completion
            end_time = datetime.now()
            execution_time = (end_time - start_time).total_seconds()
            
            # Yield completion event
            complete_data = json.dumps({
                "type": "complete",
                "data": {
                    "execution_time": execution_time,
                    "response_length": len(full_response)
                }
            })
            yield f"data: {complete_data}\n\n"
            
            # Final DONE marker
            yield "data: [DONE]\n\n"
            
            # 🔥 BRUTAL SINGLE-TRACKING: Track usage ONCE after streaming completes (non-chat only)
            # Uses run_id for idempotency - prevents duplicates from retries or recursive calls
            if final_run_output and self._agent_config.agent_type != "chat":
                await self._track_usage_once(final_run_output)
            
            # 🔧 CRITICAL FIX: Track tool calls in Convex for streaming path (matches non-streaming pattern)
            if final_run_output:
                from app.agents.shared.run_event_logger import _log_tool_calls_async
                _log_tool_calls_async(final_run_output, telemetry_context)
                
                # 🔍 DEBUG: Log tool calls for streaming execution
                if hasattr(final_run_output, 'tool_calls') and final_run_output.tool_calls:
                    tool_call_names = [getattr(tc, 'name', 'unknown') for tc in final_run_output.tool_calls]
                    logger.info(
                        f"[AgentInvocation:Stream] ✅ Tool calls executed: {len(final_run_output.tool_calls)} calls | "
                        f"Tools used: {', '.join(tool_call_names)}"
                    )
                else:
                    logger.debug(
                        f"[AgentInvocation:Stream] 🔍 No tool calls found in streaming run_output. "
                        f"Agent has {len(self._agent.tools)} tools attached."
                    )
            
            # Track prompt blocks for learning (if used)
            if self._prompt_blocks_used:
                logger.info(
                    f"[AgentInvocation:Stream] Used {len(self._prompt_blocks_used)} prompt blocks"
                )
            
            # ✨ CRITICAL FIX: Execute post-actions after streaming completes
            # Post-actions run in background (non-blocking for the response)
            if self._invocation_config.post_actions:
                # Use final_run_output if available, otherwise build mock
                if final_run_output:
                    run_output = final_run_output
                else:
                    class MockRunOutput:
                        def __init__(self, content):
                            self.content = content
                    run_output = MockRunOutput(full_response)
                
                events: List[AgnoRunEvent] = []  # No events in streaming mode (could add later)
                
                # Fire-and-forget post-actions (don't block response) - safe with error handling
                from app.utility.async_task_manager import safe_create_task
                safe_create_task(
                    self._execute_post_actions(run_output, events),
                    task_name="post_actions_execution",
                    logger_instance=logger
                )
                logger.debug(f"[AgentInvocation:Stream] Triggered {len(self._invocation_config.post_actions)} post-actions")
            
        except Exception as e:
            logger.error(f"[AgentInvocation:Stream] Error: {e}", exc_info=True)
            error_data = json.dumps({"type": "error", "data": str(e)})
            yield f"data: {error_data}\n\n"
    
    def get_last_prompt_blocks(self) -> List[Any]:
        """Get the prompt blocks used in last execution (for learning loop)."""
        return self._prompt_blocks_used
    
    def _build_telemetry_context(self) -> Dict[str, Any]:
        """Build telemetry context from config and agent metadata."""
        return {
            k: v
            for k, v in {
                "agentType": self._agent_config.agent_type,
                "userId": self._invocation_config.user_id,
                "sessionId": self._invocation_config.session_id,
                "agentId": getattr(self._agent, "id", None),
                "agentName": getattr(self._agent, "name", None),
                **(self._agent_config.telemetry_context or {}),
                **(self._invocation_config.telemetry_context or {}),
            }.items()
            if v is not None
        }
    
    async def _enrich_context_minimal(self, user_message: str) -> Dict[str, Any]:
        """Minimal context enrichment - ONLY A2A notes (for agents without context_profile)."""
        from app.agents.shared.context_enrichment_service import context_enrichment_service
        
        # Extract project_id and conversation_id from invocation_config if available
        project_id = self._invocation_config.project_id
        conversation_id = self._invocation_config.session_id
        
        logger.info(
            f"[AgentInvocation] 🔍 Minimal context enrichment (A2A notes only) - "
            f"agent_type={self._agent_config.agent_type}, project={project_id}, conversation={conversation_id}"
        )
        
        # Fetch ONLY A2A notes (10 most recent) - critical for agent coordination
        enrichment_result = await context_enrichment_service.enrich_context(
            user_id=self._invocation_config.user_id,
            user_message=user_message,
            use_vector_search=False,  # Skip vector search
            include_user_info=False,  # Skip user info
            project_id=project_id,
            conversation_id=conversation_id,
            include_widgets=False,
            include_artifacts=False,
            include_cognitive_field=False,
            include_a2a_notes=True,  # ✅ ALWAYS include A2A notes
            a2a_notes_limit=10  # ✅ Get 10 most recent (user requested)
        )
        
        a2a_count = len(enrichment_result.get("a2a_notes", []))
        logger.info(
            f"[AgentInvocation] ✅ Minimal context enriched - "
            f"A2A notes: {a2a_count}"
        )
        
        return enrichment_result
    
    async def _enrich_context(self, user_message: str) -> Dict[str, Any]:
        """Enrich context based on the profile configuration."""
        from app.agents.shared.context_enrichment_service import context_enrichment_service
        
        profile = self._invocation_config.context_profile
        overrides = profile.manual_overrides or {}
        
        project_id = overrides.get("project_id") or self._invocation_config.project_id
        conversation_id = overrides.get("conversation_id") or self._invocation_config.session_id
        
        logger.info(
            f"[AgentInvocation] 🔍 Full context enrichment - "
            f"agent_type={self._agent_config.agent_type}, project={project_id}, conversation={conversation_id} | "
            f"include_user_info={profile.include_user_info}, include_shards={profile.include_shards}, "
            f"include_project_items={profile.include_project_items}, include_a2a_notes=True"
        )
        
        # Call enrichment service with profile settings + manual overrides
        enrichment_result = await context_enrichment_service.enrich_context(
            user_id=self._invocation_config.user_id,
            user_message=user_message,
            use_vector_search=profile.include_shards or profile.include_project_items,
            vector_search_limit=overrides.get("vector_search_limit", 5),
            vector_search_threshold=overrides.get("vector_search_threshold", 0.35),
            content_types=overrides.get("content_types"),
            include_user_info=profile.include_user_info,
            project_id=project_id,
            conversation_id=conversation_id,
            include_widgets=overrides.get("include_widgets", False),
            include_artifacts=overrides.get("include_artifacts", False),
            include_cognitive_field=overrides.get("include_cognitive_field", True),
            include_a2a_notes=overrides.get("include_a2a_notes", True),  # A2A notes enabled by default
            a2a_notes_limit=overrides.get("a2a_notes_limit", 10)  # ✅ Increased to 10 most recent (user requested)
        )
        
        # Log what was enriched
        metadata = enrichment_result.get("enrichment_metadata", {})
        logger.info(
            f"[AgentInvocation] ✅ Context enriched - "
            f"user_info: {metadata.get('user_info_fetched', False)}, "
            f"vector_search: {metadata.get('vector_search_performed', False)} ({metadata.get('relevant_content_count', 0)} results), "
            f"project_items: {metadata.get('project_items_fetched', False)} ({metadata.get('project_items_count', 0)} items), "
            f"a2a_notes: {metadata.get('a2a_notes_fetched', False)} ({metadata.get('a2a_notes_count', 0)} notes)"
        )
        
        return enrichment_result
    
    def _build_enriched_input(self, original_input: str, enriched_context: Dict[str, Any]) -> str:
        """Build the final input with enriched context."""
        from app.agents.shared.context_enrichment_service import ContextEnrichmentService
        
        # Handle case when context_profile is None (minimal enrichment)
        include_vector_context = False
        include_shard_context = False
        include_project_items = False
        
        if self._invocation_config.context_profile:
            include_vector_context = self._invocation_config.context_profile.include_shards
            include_shard_context = self._invocation_config.context_profile.include_shards
            include_project_items = self._invocation_config.context_profile.include_project_items
        
        return ContextEnrichmentService.build_enriched_agent_input(
            user_message=original_input,
            enrichment_result=enriched_context,
            include_vector_context=include_vector_context,
            include_shard_context=include_shard_context,
            include_project_items=include_project_items
        )
    
    async def _execute_post_actions(self, run_output: Any, events: List[Any]) -> None:
        """Execute configured post-processing actions."""
        from app.agents.shared.post_actions import execute_post_actions
        
        # Build context for post actions (mutable so actions can add results)
        if not self._context_cache:
            self._context_cache = {}
            
        # Merge all context sources including run_kwargs
        # This now includes ALL fields that post-actions might need
        self._context_cache.update({
            "user_id": self._invocation_config.user_id,
            "session_id": self._invocation_config.session_id,
            "conversation_id": self._invocation_config.session_id,  # Alias for consistency (post-actions expect this)
            "agent_type": self._agent_config.agent_type,
            # Chat-specific fields from invocation_config
            "project_id": self._invocation_config.project_id,
            "widget_id": self._invocation_config.widget_id,
            "conversation_type": getattr(self._invocation_config, 'conversation_type', None),
            **(self._invocation_config.telemetry_context or {}),
            **(self._agent_config.additional_context or {}),
            **(getattr(self, '_run_kwargs', {}))  # Include run_kwargs passed to execute()
        })
        
        await execute_post_actions(
            action_names=self._invocation_config.post_actions,
            run_output=run_output,
            events=events,
            context=self._context_cache  # Pass mutable context
        )

