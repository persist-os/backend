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
            agent_type=self._agent_config.agent_type,
            user_input=input,
            provider=self._agent_config.provider  # For Azure jailbreak filter protection
        )
        
        enriched_input = input
        if result:
            composed_prompt, blocks_used = result
            enriched_input = composed_prompt
            self._prompt_blocks_used = blocks_used
            logger.info(f"[AgentInvocation] Composed prompt: {len(composed_prompt)} chars from {len(blocks_used)} blocks")
        else:
            logger.warning(f"[AgentInvocation] No prompt blocks found for agent '{self._agent_config.agent_type}'")
        
        # Step 1: Context Enrichment (if profile specified)
        if self._invocation_config.context_profile:
            enriched_context = await self._enrich_context(enriched_input)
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
        
        if has_tools:
            # Use async execution for agents with tools (avoids async/sync mismatch)
            logger.info(f"[AgentInvocation] Using async execution (agent has {len(self._agent.tools)} tools)")
            
            # Call agent.arun() directly for async tool support
            run_output = await self._agent.arun(
                enriched_input,
                stream=False,
                **run_kwargs
            )
            
            # 🔥 USAGE TRACKING: Tool-based agents bypass run_agent_with_events(), so we track here
            # This is NOT a duplicate - this is the ONLY tracking point for tool-based execution
            # NOTE: Using BLOCKING version to prevent task storm
            from app.agents.shared.run_event_logger import _log_usage_blocking
            await _log_usage_blocking(run_output, telemetry_context)
            
            # Extract tool call information from run_output for tracking
            events = []
            if hasattr(run_output, 'tool_calls') and run_output.tool_calls:
                # Convert tool calls to event format for consistent tracking
                for tool_call in run_output.tool_calls:
                    event_dict = {
                        "type": "tool_call",
                        "name": getattr(tool_call, 'name', 'unknown'),
                        "args": getattr(tool_call, 'args', {}),
                        "result": getattr(tool_call, 'result', None)
                    }
                    events.append(event_dict)
                logger.info(f"[AgentInvocation] Tracked {len(events)} tool calls from async execution")
            else:
                logger.debug(f"[AgentInvocation] No tool calls found in async run_output")
        else:
            # Use sync execution for agents without tools (original behavior)
            run_output, events = run_agent_with_events(
                self._agent,
                telemetry_context=telemetry_context,
                input=enriched_input,
                **run_kwargs,
            )
            
            # 🔥 USAGE TRACKING: Track after run_agent_with_events completes (BLOCKING)
            from app.agents.shared.run_event_logger import _log_usage_blocking
            await _log_usage_blocking(run_output, telemetry_context)
        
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
                    continue  # Don't yield RunOutput as SSE
                
                # Format as SSE
                chunk_data = json.dumps({"type": "content", "data": chunk.content})
                yield f"data: {chunk_data}\n\n"
                
                # Accumulate for result tracking
                full_response += chunk.content
            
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
            
            # ✅ USAGE TRACKING: For streaming, manually log since we bypass run_agent_with_events()
            # NOTE: Using BLOCKING version to prevent task storm
            if final_run_output:
                from app.agents.shared.run_event_logger import _log_usage_blocking
                await _log_usage_blocking(final_run_output, telemetry_context)
            else:
                logger.warning("[AgentInvocation:Stream] No final RunOutput captured for usage tracking")
            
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
                
                # Fire-and-forget post-actions (don't block response)
                import asyncio
                asyncio.create_task(self._execute_post_actions(run_output, events))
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
    
    async def _enrich_context(self, user_message: str) -> Dict[str, Any]:
        """Enrich context based on the profile configuration."""
        from app.agents.shared.context_enrichment_service import context_enrichment_service
        
        profile = self._invocation_config.context_profile
        overrides = profile.manual_overrides or {}
        
        # Call enrichment service with profile settings + manual overrides
        enrichment_result = await context_enrichment_service.enrich_context(
            user_id=self._invocation_config.user_id,
            user_message=user_message,
            use_vector_search=profile.include_shards or profile.include_project_items,
            vector_search_limit=overrides.get("vector_search_limit", 5),
            vector_search_threshold=overrides.get("vector_search_threshold", 0.35),
            content_types=overrides.get("content_types"),
            include_user_info=profile.include_user_info,
            project_id=overrides.get("project_id"),
            conversation_id=overrides.get("conversation_id"),
            include_widgets=overrides.get("include_widgets", False),
            include_artifacts=overrides.get("include_artifacts", False),
            include_cognitive_field=overrides.get("include_cognitive_field", True),
            include_a2a_notes=overrides.get("include_a2a_notes", True),  # A2A notes enabled by default
            a2a_notes_limit=overrides.get("a2a_notes_limit", 5)
        )
        
        return enrichment_result
    
    def _build_enriched_input(self, original_input: str, enriched_context: Dict[str, Any]) -> str:
        """Build the final input with enriched context."""
        from app.agents.shared.context_enrichment_service import ContextEnrichmentService
        
        return ContextEnrichmentService.build_enriched_agent_input(
            user_message=original_input,
            enrichment_result=enriched_context,
            include_vector_context=self._invocation_config.context_profile.include_shards,
            include_shard_context=self._invocation_config.context_profile.include_shards,
            include_project_items=self._invocation_config.context_profile.include_project_items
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

