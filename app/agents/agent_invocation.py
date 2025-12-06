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
import time
import asyncio
from datetime import datetime

from agno.agent import Agent
from app.models.agent_invocation_models import AgentInvocationConfig, AgentInvocationResult
from app.models.agno_run_event_model import AgnoRunEvent
from app.agents.shared.run_event_logger import run_agent_with_events

if TYPE_CHECKING:
    from app.agents.agent_registry import AgentType

logger = logging.getLogger(__name__)


class AgentInvocation:
    """Unified orchestration wrapper for executing agents with context enrichment and post-processing."""

    def __init__(
        self,
        *,
        agent: Agent,
        invocation_config: AgentInvocationConfig,
        agent_config: 'AgentType',  # Import from agent_registry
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
                agent_type=self._agent_config.name,
                metrics=metrics,
                provider=provider,
                model_id=model_id,
                session_id=self._invocation_config.session_id,
                project_id=self._invocation_config.project_id,
                run_id=run_id,  # 🔥 CRITICAL: Pass run_id for idempotency
            )
            logger.debug(f"[AgentInvocation] ✅ Usage tracked: {self._agent_config.name} (run_id={run_id})")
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
        from app.agents.prompt_composition_helper import compose_prompt_from_blocks
        
        result = await compose_prompt_from_blocks(
            invocation_config=self._invocation_config,
            agent_type=self._agent_config.name,
            user_input=input,
            provider=self._agent_config.default_provider  # For Azure jailbreak filter protection
        )
        
        enriched_input = input
        if result:
            composed_prompt, blocks_used = result
            enriched_input = composed_prompt
            self._prompt_blocks_used = blocks_used
            logger.info(f"[AgentInvocation] Composed prompt: {len(composed_prompt)} chars from {len(blocks_used)} blocks")
        else:
            logger.warning(f"[AgentInvocation] No prompt blocks found for agent '{self._agent_config.name}'")
        
        # CRITICAL: Inject tool usage instructions BEFORE artifact schema instructions
        # This ensures agents call tools first, then use tool results to populate artifact
        if self._agent.tools:
            tool_instructions = self._build_tool_usage_instructions(self._agent.tools)
            # Prepend tool instructions to the beginning of the prompt (before JSON schema instructions)
            enriched_input = f"{tool_instructions}\n\n{enriched_input}"
            logger.info(f"[AgentInvocation] ✅ Injected tool usage instructions ({len(tool_instructions)} chars) at beginning of prompt")
        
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
        
        # DEBUG: Inspect agent tools configuration
        logger.info(f"[AgentInvocation] 🔍 Agent tool inspection:")
        logger.info(f"   - has_tools: {has_tools}")
        logger.info(f"   - self._agent.tools: {self._agent.tools}")
        logger.info(f"   - self._agent.tools type: {type(self._agent.tools)}")
        logger.info(f"   - self._agent.tools length: {len(self._agent.tools) if self._agent.tools else 0}")
        if hasattr(self._agent, 'tool_choice'):
            logger.info(f"   - self._agent.tool_choice: {self._agent.tool_choice}")
        if self._agent.tools:
            for i, tool in enumerate(self._agent.tools):
                logger.info(f"   - Tool {i+1}: {type(tool).__name__} | {getattr(tool, '__name__', 'no name')} | module: {type(tool).__module__}")
        
        if has_tools:
            # Use async execution for agents with tools (avoids async/sync mismatch)
            tool_names = [getattr(tool, '__name__', str(type(tool).__name__)) for tool in self._agent.tools]
            logger.info(
                f"[AgentInvocation] 🔧 Using async execution (agent has {len(self._agent.tools)} tools): {tool_names}"
            )
            
            # DEBUG: Log prompt being sent
            logger.info("=" * 80)
            logger.info("[AgentInvocation] 📝 PROMPT BEING SENT TO MODEL")
            logger.info("=" * 80)
            prompt_preview = str(enriched_input)[:1000] if enriched_input else "None"
            logger.info(f"Prompt length: {len(str(enriched_input)) if enriched_input else 0} chars")
            logger.info(f"Prompt preview (first 1000 chars):\n{prompt_preview}...")
            logger.info("=" * 80)
            
            # DEBUG: Inspect tool schemas being sent
            logger.info("=" * 80)
            logger.info("[AgentInvocation] 🔧 TOOL SCHEMAS BEING SENT")
            logger.info("=" * 80)
            for i, tool in enumerate(self._agent.tools):
                logger.info(f"Tool {i+1}: {type(tool).__name__}")
                # Try to get tool functions/schemas
                if hasattr(tool, 'functions'):
                    logger.info(f"   Functions: {tool.functions}")
                if hasattr(tool, 'tools'):
                    logger.info(f"   Tools: {tool.tools}")
                if hasattr(tool, 'get_tools'):
                    try:
                        tool_list = tool.get_tools()
                        logger.info(f"   get_tools() returned: {len(tool_list) if tool_list else 0} tools")
                        if tool_list:
                            for j, t in enumerate(tool_list[:3]):  # First 3
                                logger.info(f"      Tool {j+1}: {getattr(t, '__name__', type(t).__name__)}")
                    except Exception as e:
                        logger.warning(f"   get_tools() failed: {e}")
                # Check if tool has schema
                if hasattr(tool, 'schema'):
                    logger.info(f"   Schema: {tool.schema}")
                # Check model capabilities
                if hasattr(self._agent, 'model'):
                    model_info = f"{type(self._agent.model).__name__}"
                    if hasattr(self._agent.model, 'name'):
                        model_info += f" ({self._agent.model.name})"
                    logger.info(f"   Model: {model_info}")
            logger.info("=" * 80)
            
            # Call agent.arun() directly for async tool support
            # NOTE: This bypasses run_agent_with_events() which only supports sync execution
            try:
                # ✅ FIX: Add timeout to prevent indefinite hangs (L:VII compliance)
                # CRITICAL: LLM calls can hang indefinitely without timeout protection
                logger.info(
                    f"[AgentInvocation] 🚀 Calling agent.arun() - "
                    f"input_length={len(str(enriched_input))}, "
                    f"provider={getattr(self._agent, 'provider', 'unknown')}, "
                    f"model={getattr(self._agent.model, 'name', 'unknown') if hasattr(self._agent, 'model') else 'unknown'}"
                )
                
                # 60 second timeout for LLM calls (prevents indefinite hangs)
                run_output = await asyncio.wait_for(
                    self._agent.arun(
                        enriched_input,
                        stream=False,
                        **run_kwargs
                    ),
                    timeout=60.0
                )
                
                logger.info(f"[AgentInvocation] ✅ agent.arun() completed successfully")
                
                # DEBUG: Inspect raw run_output structure
                logger.info("=" * 80)
                logger.info("[AgentInvocation] 📦 RAW RUN_OUTPUT STRUCTURE")
                logger.info("=" * 80)
                logger.info(f"run_output type: {type(run_output)}")
                logger.info(f"run_output dir (first 30): {[attr for attr in dir(run_output) if not attr.startswith('__')][:30]}")
                
                # Check all possible tool call attributes
                tool_call_attrs = ['tool_calls', 'tool_calls_', 'tool_call', 'tool_call_', 'calls', 'function_calls', 'function_calls_']
                for attr in tool_call_attrs:
                    if hasattr(run_output, attr):
                        value = getattr(run_output, attr)
                        logger.info(f"   ✅ Has {attr}: {type(value)} = {value}")
                
                # Check messages (agno might store tool calls in messages)
                if hasattr(run_output, 'messages'):
                    logger.info(f"   ✅ Has messages: {len(run_output.messages) if run_output.messages else 0} messages")
                    for i, msg in enumerate(run_output.messages[:5]):  # First 5
                        logger.info(f"      Message {i+1}: role={getattr(msg, 'role', 'unknown')}, type={type(msg).__name__}")
                        if hasattr(msg, 'tool_calls'):
                            logger.info(f"         ✅ Message has tool_calls: {msg.tool_calls}")
                        if hasattr(msg, 'content'):
                            content_preview = str(msg.content)[:200] if msg.content else "None"
                            logger.info(f"         Content preview: {content_preview}...")
                
                # Check content
                if hasattr(run_output, 'content'):
                    content_preview = str(run_output.content)[:500] if run_output.content else "None"
                    logger.info(f"   Content preview (first 500 chars):\n{content_preview}...")
                
                # Check if run_output has response attribute (some models)
                if hasattr(run_output, 'response'):
                    logger.info(f"   ✅ Has response: {type(run_output.response)}")
                
                logger.info("=" * 80)
            except asyncio.TimeoutError:
                logger.error(
                    f"[AgentInvocation] ❌ LLM call timed out after 60s | "
                    f"Tools: {tool_names} | "
                    f"Provider: {getattr(self._agent, 'provider', 'unknown')} | "
                    f"Model: {getattr(self._agent.model, 'name', 'unknown') if hasattr(self._agent, 'model') else 'unknown'}"
                )
                # Raise HTTPException-compatible error for FastAPI
                from fastapi import HTTPException
                raise HTTPException(
                    status_code=504,
                    detail="LLM request timed out after 60 seconds. Please try again."
                )
            except Exception as e:
                logger.error(
                    f"[AgentInvocation] ❌ Tool execution failed: {e} | Tools: {tool_names}",
                    exc_info=True
                )
                raise
            
            # 🔥 BRUTAL SINGLE-TRACKING: Track usage ONCE after LLM completes (non-chat only)
            if self._agent_config.name != "chat":
                await self._track_usage_once(run_output)
            
            # Extract tool call information from run_output for tracking and debugging
            # CRITICAL: Tool calls are in messages, not run_output.tool_calls
            events = []
            tool_calls_found = False
            tool_calls_list = []
            
            # Check messages first (where agno stores tool calls)
            if hasattr(run_output, 'messages'):
                for msg in run_output.messages:
                    if hasattr(msg, 'tool_calls') and msg.tool_calls:
                        tool_calls_found = True
                        for idx, tc in enumerate(msg.tool_calls):
                            # Handle both dict and object formats
                            if isinstance(tc, dict):
                                tool_name = tc.get('function', {}).get('name', 'unknown')
                                tool_args_str = tc.get('function', {}).get('arguments', '{}')
                                try:
                                    tool_args = json.loads(tool_args_str) if isinstance(tool_args_str, str) else tool_args_str
                                except:
                                    tool_args = tool_args_str
                            else:
                                func = getattr(tc, 'function', None)
                                if func:
                                    tool_name = getattr(func, 'name', 'unknown')
                                    tool_args_str = getattr(func, 'arguments', '{}')
                                    try:
                                        tool_args = json.loads(tool_args_str) if isinstance(tool_args_str, str) else tool_args_str
                                    except:
                                        tool_args = tool_args_str
                                else:
                                    tool_name = getattr(tc, 'name', 'unknown')
                                    tool_args = getattr(tc, 'arguments', {})
                            
                            tool_calls_list.append(tool_name)
                            
                            # Enhanced logging for debugging
                            logger.info(
                                f"[AgentInvocation] 🔧 Tool call #{len(events) + 1}: {tool_name} | "
                                f"Args: {json.dumps(tool_args, default=str)[:200]}"
                            )
                            
                            # Create AgnoRunEvent object (required by AgentInvocationResult)
                            event = AgnoRunEvent(
                                event_type="ToolCallStarted",
                                event={
                                    "name": tool_name,
                                    "args": tool_args,
                                    "result": None  # Result comes in later message
                                },
                                run_id=getattr(run_output, 'run_id', None),
                                created_at=int(time.time() * 1000)
                            )
                            events.append(event)
            
            # Fallback: Check run_output.tool_calls (some formats)
            if not tool_calls_found and hasattr(run_output, 'tool_calls') and run_output.tool_calls:
                tool_calls_found = True
                for idx, tool_call in enumerate(run_output.tool_calls):
                    tool_name = getattr(tool_call, 'name', 'unknown')
                    tool_args = getattr(tool_call, 'args', {})
                    tool_result = getattr(tool_call, 'result', None)
                    
                    tool_calls_list.append(tool_name)
                    
                    logger.info(
                        f"[AgentInvocation] 🔧 Tool call #{len(events) + 1}: {tool_name} | "
                        f"Args: {json.dumps(tool_args, default=str)[:200]} | "
                        f"Result type: {type(tool_result).__name__}"
                    )
                    
                    # Create AgnoRunEvent object (required by AgentInvocationResult)
                    event = AgnoRunEvent(
                        event_type="ToolCallCompleted",
                        event={
                            "name": tool_name,
                            "args": tool_args,
                            "result": tool_result
                        },
                        run_id=getattr(run_output, 'run_id', None),
                        created_at=int(time.time() * 1000)
                    )
                    events.append(event)
            
            if tool_calls_found:
                logger.info(
                    f"[AgentInvocation] ✅ Tracked {len(events)} tool calls from async execution | "
                    f"Tools called: {tool_calls_list}"
                )
            else:
                logger.warning(
                    f"[AgentInvocation] ⚠️ No tool calls found in async run_output | "
                    f"Tools available: {tool_names} | "
                    f"Agent may not have invoked tools"
                )
                
                # DEBUG: Process of elimination - check all failure reasons
                logger.info("=" * 80)
                logger.info("[AgentInvocation] 🔍 PROCESS OF ELIMINATION - TOOL CALL FAILURE ANALYSIS")
                logger.info("=" * 80)
                
                # Check 1: Model supports tool calling?
                if hasattr(self._agent, 'model'):
                    model_name = getattr(self._agent.model, 'name', 'unknown')
                    logger.info(f"1. Model: {model_name}")
                    # Llama models may not support tool calling well
                    if 'llama' in model_name.lower() or 'scout' in model_name.lower():
                        logger.warning(f"   ⚠️ Model '{model_name}' may not support tool calling well")
                        logger.warning(f"   💡 SUGGESTION: Try Gemini (gemini-2.0-flash-exp) which has excellent tool calling")
                    else:
                        logger.info(f"   ✅ Model should support tool calling")
                
                # Check 2: Tool choice is correct?
                tool_choice = getattr(self._agent, 'tool_choice', None)
                logger.info(f"2. Tool choice: {tool_choice}")
                if tool_choice == "none":
                    logger.error(f"   ❌ tool_choice is 'none' - tools will NOT be called!")
                elif tool_choice == "auto":
                    logger.info(f"   ✅ tool_choice is 'auto' - should allow tool calls")
                else:
                    logger.warning(f"   ⚠️ tool_choice is '{tool_choice}' - may restrict tool calls")
                
                # Check 3: Tools are properly formatted?
                logger.info(f"3. Tools format:")
                for i, tool in enumerate(self._agent.tools):
                    tool_type = type(tool).__name__
                    logger.info(f"   Tool {i+1}: {tool_type}")
                    # Check if it's a Toolkit (needs special handling)
                    from agno.tools import Toolkit
                    if isinstance(tool, Toolkit):
                        logger.info(f"      ✅ Is Toolkit instance")
                        if hasattr(tool, 'functions'):
                            logger.info(f"      ✅ Has {len(tool.functions)} functions")
                        else:
                            logger.warning(f"      ⚠️ Toolkit missing 'functions' attribute")
                    else:
                        logger.warning(f"      ⚠️ Not a Toolkit instance - may need to be wrapped")
                
                # Check 4: Prompt instructs tool usage?
                prompt_str = str(enriched_input) if enriched_input else ""
                has_tool_instructions = any(keyword in prompt_str.lower() for keyword in [
                    'use the tools', 'call the tools', 'gmailtools', 'available tools', 'mandatory tool'
                ])
                logger.info(f"4. Prompt has tool instructions: {has_tool_instructions}")
                if not has_tool_instructions:
                    logger.warning(f"   ⚠️ Prompt may not explicitly instruct tool usage")
                
                # Check 5: Response content analysis
                if hasattr(run_output, 'content'):
                    content = str(run_output.content)
                    has_placeholder = any(word in content.lower() for word in ['unknown', 'placeholder', 'n/a', 'tbd'])
                    logger.info(f"5. Response contains placeholders: {has_placeholder}")
                    if has_placeholder:
                        logger.warning(f"   ⚠️ Response has placeholder values - tool likely NOT called")
                
                logger.info("=" * 80)
        else:
            # Use sync execution for agents without tools (original behavior)
            run_output, events = run_agent_with_events(
                self._agent,
                telemetry_context=telemetry_context,
                input=enriched_input,
                **run_kwargs,
            )
            
            # 🔥 BRUTAL SINGLE-TRACKING: Track usage ONCE after LLM completes (non-chat only)
            if self._agent_config.name != "chat":
                await self._track_usage_once(run_output)
        
        # Step 3: Execute Post Actions
        logger.info(
            f"[AgentInvocation] 🔍 Post-actions check | "
            f"post_actions={self._invocation_config.post_actions} | "
            f"post_actions type={type(self._invocation_config.post_actions)} | "
            f"post_actions length={len(self._invocation_config.post_actions) if self._invocation_config.post_actions else 0} | "
            f"agent_type={self._agent_config.name}"
        )
        if self._invocation_config.post_actions:
            logger.info(
                f"[AgentInvocation] ✅ Executing {len(self._invocation_config.post_actions)} post-actions: {self._invocation_config.post_actions}"
            )
            await self._execute_post_actions(run_output, events)
        else:
            logger.warning(
                f"[AgentInvocation] ⚠️ No post-actions configured for agent_type={self._agent_config.name} | "
                f"post_actions={self._invocation_config.post_actions}"
            )
        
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
            if final_run_output and self._agent_config.name != "chat":
                await self._track_usage_once(final_run_output)
            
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
                "agentType": self._agent_config.name,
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
            f"agent_type={self._agent_config.name}, project={project_id}, conversation={conversation_id}"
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
            f"agent_type={self._agent_config.name}, project={project_id}, conversation={conversation_id} | "
            f"include_user_info={profile.include_user_info}, include_shards={profile.include_shards}, "
            f"include_project_items={profile.include_project_items}, include_a2a_notes=True"
        )
        
        # Determine agent_type for retrieval strategy
        # Check ContextProfile.retrieval_strategy first (set by PrecisionContextSystem)
        # Fall back to agent_config.name if not set (backward compatibility)
        retrieval_agent_type = profile.retrieval_strategy if profile and profile.retrieval_strategy else self._agent_config.name
        
        # Call enrichment service with profile settings + manual overrides
        # Pass agent_type to use strategy-based retrieval system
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
            a2a_notes_limit=overrides.get("a2a_notes_limit", 10),  # ✅ Increased to 10 most recent (user requested)
            agent_type=retrieval_agent_type  # Use strategy-based retrieval system (from ContextProfile or agent_config)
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
    
    def _build_tool_usage_instructions(self, tools: List[Any]) -> str:
        """
        Build tool usage instructions to inject at the beginning of prompts.
        
        CRITICAL: These instructions MUST come BEFORE artifact schema instructions
        to ensure agents call tools first, then use tool results to populate artifacts.
        """
        if not tools:
            return ""
        
        # Extract tool names
        tool_names = []
        for tool in tools:
            # Handle Toolkit instances (like GmailTools)
            if hasattr(tool, 'functions'):
                # Toolkit instance - get function names
                func_names = list(tool.functions.keys()) if hasattr(tool.functions, 'keys') else []
                tool_names.append(f"{type(tool).__name__} ({', '.join(func_names[:3])}{'...' if len(func_names) > 3 else ''})")
            else:
                # Single tool
                tool_name = getattr(tool, '__name__', str(type(tool).__name__))
                tool_names.append(tool_name)
        
        instructions = f"""**STEP 1 - REQUIRED: TOOL USAGE (MANDATORY FIRST STEP)**

**🔧 AVAILABLE TOOLS (CRITICAL - USE THESE FIRST):**
You have {len(tools)} tool(s) available: {', '.join(tool_names)}

**MANDATORY TOOL USAGE:**
1. **YOU MUST CALL THE TOOLS IMMEDIATELY** to fetch real data before generating any artifact
2. **WAIT FOR TOOL RESULT** - Do not proceed until you have real data from the tool
3. **USE REAL DATA** from tool result - Do NOT use placeholder values like 'Unknown', 'TBD', or 'N/A'
4. **Example:** If you have GmailTools, call GmailTools.get_latest_emails() NOW, wait for result, then use that data
5. **Tool results are REAL DATA** - use them to populate artifact fields with actual values

**CRITICAL:** You MUST see tool execution in your response BEFORE generating artifact JSON. Do NOT generate JSON without calling tools first.

**ONLY AFTER TOOL CALL COMPLETES:** Use the tool result data to populate the artifact structure (see STEP 2 below).

---

"""
        return instructions
    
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
        
        logger.info(
            f"[AgentInvocation] 🚀 _execute_post_actions called | "
            f"post_actions={self._invocation_config.post_actions} | "
            f"events={len(events)} | "
            f"agent_type={self._agent_config.name}"
        )
        
        # Build context for post actions (mutable so actions can add results)
        if not self._context_cache:
            self._context_cache = {}
            
        # Merge all context sources including run_kwargs
        # This now includes ALL fields that post-actions might need
        self._context_cache.update({
            "user_id": self._invocation_config.user_id,
            "session_id": self._invocation_config.session_id,
            "conversation_id": self._invocation_config.session_id,  # Alias for consistency (post-actions expect this)
            "agent_type": self._agent_config.name,
            # Chat-specific fields from invocation_config
            "project_id": self._invocation_config.project_id,
            "widget_id": self._invocation_config.widget_id,
            "conversation_type": getattr(self._invocation_config, 'conversation_type', None),
            **(self._invocation_config.telemetry_context or {}),
            **(self._agent_config.additional_context or {}),
            **(getattr(self, '_run_kwargs', {}))  # Include run_kwargs passed to execute()
        })
        
        logger.info(
            f"[AgentInvocation] 📤 Calling execute_post_actions | "
            f"action_names={self._invocation_config.post_actions} | "
            f"context keys={list(self._context_cache.keys())}"
        )
        
        await execute_post_actions(
            action_names=self._invocation_config.post_actions,
            run_output=run_output,
            events=events,
            context=self._context_cache  # Pass mutable context
        )
        
        logger.info(f"[AgentInvocation] ✅ Post-actions execution completed")

