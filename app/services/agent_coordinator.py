"""
Agent Coordinator

Executes multi-agent plans with dependency management.

Flow:
1. Receive execution plan (from planner)
2. Execute agents in dependency order
3. Pass outputs between dependent agents
4. Aggregate final results
"""

import logging
import asyncio
import threading
from typing import Dict, Any, List, Optional
from datetime import datetime

from app.agents.agent_factory import run_agent
from app.services.tool_assignment_service import get_tool_assignment_service
from app.models.agent_coordination import (
    AgentExecutionPlan,
    AgentExecutionStep,
    AgentOutput
)
from app.models.artifact_registry import ArtifactRegistry
from app.agents.shared.precision_context_system import PrecisionContextSystem
from app.agents.widget_agents.conversational_entity_factory import get_conversational_factory
from app.services.widget_prompt_generator import get_widget_prompt_generator
from app.services.widget_context_coordinator import get_widget_context_coordinator
from app.services.agent_output_parser import get_agent_output_parser
from app.services.artifact_validator import get_artifact_validator
from app.services.artifact_type_resolver import get_artifact_type_resolver
from app.services.artifact_normalizer import get_artifact_normalizer
from app.services.artifact_persistence_service import get_artifact_persistence_service
from app.services.agent_prompt_builder import get_agent_prompt_builder

logger = logging.getLogger(__name__)


# ============================================================================
# CENTRALIZED SERVICES (Phase 1-3 Refactor)
# ============================================================================
# All artifact helpers, validation, normalization, persistence, and prompt building
# have been extracted into centralized services for reuse and maintainability.
# See: AgentOutputParser, ArtifactValidator, ArtifactTypeResolver, ArtifactNormalizer,
#      ArtifactPersistenceService, AgentPromptBuilder


class AgentCoordinator:
    """
    Coordinates multi-agent execution with dependency management.
    """
    
    async def execute_plan(
        self,
        plan: AgentExecutionPlan,
        widget_config: Dict[str, Any],
        existing_artifacts: List[Dict[str, Any]],
        sibling_families: List[Dict[str, Any]],
        project_id: str,
        user_id: str,
        conversation_id: str,  # REQUIRED: Chat always provides conversation_id
        execution_prompt: Optional[str] = None,
        session_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Execute multi-agent plan.
        
        Executes agents in dependency order, passing outputs between them.
        
        Args:
            plan: Execution plan with dependency-sorted steps
            widget_config: Widget configuration
            existing_artifacts: Existing artifacts (context)
            sibling_families: Sibling widget families (context)
            project_id: Project ID
            user_id: User ID
            execution_prompt: Optional execution context
        
        Returns:
            Dict with:
                - final_output: Aggregated output from all agents
                - agent_outputs: Individual agent outputs
                - execution_time_seconds: Total time
        """
        start_time = datetime.now()
        
        # Generate session ID if not provided (for tracking multi-agent conversation)
        if not session_id:
            widget_id = widget_config.get("_id") or widget_config.get("widget_id", "unknown")
            session_id = f"multiagent_{widget_id}_{int(start_time.timestamp())}"
        
        # Generate execution_id (use session_id or create one)
        widget_id = widget_config.get("_id") or widget_config.get("widget_id", "unknown")
        execution_id = session_id or f"exec_{widget_id}_{int(start_time.timestamp())}"
        
        # Get coordinator instance
        coordinator = get_widget_context_coordinator()
        
        # Initialize context with existing artifacts
        await coordinator.initialize_context(
            project_id=project_id,
            user_id=user_id,
            execution_id=execution_id,
            initial_artifacts=existing_artifacts
        )
        
        logger.info(
            f"[AGENT_COORD] Executing plan for {plan.family_name}: "
            f"{plan.total_agents} agents, {plan.max_depth} depth, session={session_id}, execution={execution_id}"
        )
        
        # Phase 3 & 4: Create tool assignment plan (centralized service)
        # ✅ TeamLeaderCoordinator removed (Phase 3.5) - using AgentCoordinator for widget execution
        service = get_tool_assignment_service()
        assignment_plan = await service.create_assignment_plan(
            widget_config=widget_config,
            agent_roster=[],  # Empty roster for legacy path (no agent-level tools)
            user_id=user_id,
            conversation_id=conversation_id
        )
        
        # Extract tool instances from plan (list format for legacy compatibility)
        # For legacy path: If no agent_tool_map (empty roster), check for assignedTool directly
        tool_instances = []
        if assignment_plan.agent_tool_map:
            # Extract tools from plan (plan has agent_id → tool_instance mapping)
            for agent_id, tool_instance in assignment_plan.tool_instances.items():
                if tool_instance:
                    tool_instances.append(tool_instance)
        else:
            # Legacy path: Empty roster but might have assignedTool - initialize directly
            # This handles the case where service doesn't assign tools to empty roster
            assigned_tool = widget_config.get("assignedTool") or widget_config.get("assigned_tool")
            if assigned_tool:
                from app.services.tool_initialization_service import initialize_tool
                try:
                    tool_instance = await initialize_tool(assigned_tool, user_id)
                    if tool_instance:
                        tool_instances = [tool_instance]
                except Exception as e:
                    logger.warning(
                        f"[AGENT_COORD] ❌ Legacy tool initialization failed: {assigned_tool} | "
                        f"Error: {e}",
                        exc_info=True
                    )
        
        if tool_instances:
            logger.info(
                f"[AGENT_COORD] ✅ Initialized {len(tool_instances)} tools via service | "
                f"Family: {plan.family_name} | "
                f"Passing to {plan.total_agents} agents"
            )
        
        # Storage for agent outputs (keyed by output_key)
        agent_outputs: Dict[str, AgentOutput] = {}
        
        # Track session summary across agent executions
        current_session_summary = None
        
        try:
            # Group agents by dependency level for parallel execution
            # Agents at the same level (same dependencies satisfied) can execute in parallel
            remaining_steps = list(plan.steps)
            executed_step_ids = set()
            
            while remaining_steps:
                # Find agents ready to execute (all dependencies satisfied)
                ready_steps = [
                    step for step in remaining_steps
                    if not step.dependencies or all(dep in executed_step_ids for dep in step.dependencies)
                ]
                
                if not ready_steps:
                    # No agents ready - check for circular dependencies
                    logger.error(
                        f"[AGENT_COORD] Circular dependency detected or missing dependencies. "
                        f"Remaining steps: {[s.agent_id for s in remaining_steps]}"
                    )
                    break
                
                # Execute ready agents in parallel (if multiple) or sequentially (if single)
                if len(ready_steps) > 1:
                    logger.info(
                        f"[AGENT_COORD] Executing {len(ready_steps)} agents in parallel: "
                        f"{[s.agent_id for s in ready_steps]}"
                    )
                    # Execute in parallel using asyncio.gather
                    async def execute_step(step):
                        """Helper to execute a single step."""
                        # Get input from dependency (if exists)
                        # CRITICAL: input_from contains agent_id, but agent_outputs is keyed by output_key (agent_id_output)
                        agent_input = None
                        if step.input_from:
                            input_output_key = f"{step.input_from}_output"
                            if input_output_key in agent_outputs:
                                dep_output = agent_outputs[input_output_key]
                                agent_input = dep_output.output_data
                        
                        # Collect artifact IDs from dependencies
                        # CRITICAL: dependencies contains agent_ids, but agent_outputs is keyed by output_key (agent_id_output)
                        dependency_artifact_ids = []
                        for dep_agent_id in step.dependencies:
                            dep_output_key = f"{dep_agent_id}_output"
                            if dep_output_key in agent_outputs:
                                dep_output = agent_outputs[dep_output_key]
                                if dep_output.artifact_id:
                                    dependency_artifact_ids.append(dep_output.artifact_id)
                        
                        assigned_artifact_id = step.assigned_artifact_id if hasattr(step, 'assigned_artifact_id') else None
                        
                        # Execute agent with artifact persistence
                        execution_result = await self.execute_agent_with_artifact_persistence(
                            step=step,
                            agent_input=agent_input,
                            widget_config=widget_config,
                            coordinator=coordinator,
                            sibling_families=sibling_families,
                            project_id=project_id,
                            user_id=user_id,
                            conversation_id=conversation_id,
                            execution_prompt=execution_prompt,
                            session_id=session_id,
                            execution_id=execution_id,
                            session_summary=current_session_summary,
                            dependency_artifact_ids=dependency_artifact_ids,
                            assigned_artifact_id=assigned_artifact_id,
                            all_steps=plan.steps,
                            tools=tool_instances if tool_instances else None
                        )
                        
                        agent_result = execution_result.get("agent_output")
                        artifact_id = execution_result.get("artifact_id")
                        artifact_type = execution_result.get("artifact_type")
                        
                        if artifact_id:
                            agent_result.artifact_id = artifact_id
                            agent_result.artifact_type = artifact_type
                        
                        new_session_summary = None
                        if hasattr(agent_result, 'session_summary') and agent_result.session_summary:
                            new_session_summary = agent_result.session_summary
                        
                        return agent_result, artifact_id, artifact_type, new_session_summary
                    
                    execution_tasks = [execute_step(step) for step in ready_steps]
                    results = await asyncio.gather(*execution_tasks, return_exceptions=True)
                    
                    # Process results
                    for step, result in zip(ready_steps, results):
                        if isinstance(result, Exception):
                            logger.error(
                                f"[AGENT_COORD] Agent {step.agent_id} execution failed with exception: {result}",
                                exc_info=result
                            )
                            # CRITICAL: Create failed output and mark as executed to prevent infinite loop
                            failed_output = AgentOutput(
                                agent_id=step.agent_id,
                                role_name=step.role_name,
                                output_data={},
                                execution_time_seconds=0.0,
                                success=False,
                                error=str(result)
                            )
                            agent_outputs[step.output_key] = failed_output
                            executed_step_ids.add(step.agent_id)
                            remaining_steps.remove(step)
                            continue
                        
                        agent_result, artifact_id, artifact_type, new_session_summary = result
                        
                        # Store output
                        agent_outputs[step.output_key] = agent_result
                        
                        # Update session summary (use latest from any parallel execution)
                        if new_session_summary:
                            current_session_summary = new_session_summary
                        
                        if not agent_result.success:
                            logger.error(
                                f"[AGENT_COORD] Agent {step.agent_id} failed: {agent_result.error}"
                            )
                        elif artifact_id:
                            logger.info(
                                f"[AGENT_COORD] Agent {step.agent_id} completed with artifact {artifact_id} "
                                f"(type: {artifact_type})"
                            )
                            # Register artifact in coordinator
                            await coordinator.register_artifact(
                                artifact_id=artifact_id,
                                artifact_type=artifact_type,
                                agent_id=step.agent_id,
                                project_id=project_id,
                                execution_id=execution_id
                            )
                        
                        executed_step_ids.add(step.agent_id)
                        remaining_steps.remove(step)
                else:
                    # Single agent - execute sequentially (original logic)
                    step = ready_steps[0]
                    logger.info(
                        f"[AGENT_COORD] Executing agent {step.agent_id} ({step.role_name})"
                    )
                    
                    # Get input from dependency (if exists)
                    # CRITICAL: input_from contains agent_id, but agent_outputs is keyed by output_key (agent_id_output)
                    agent_input = None
                    if step.input_from:
                        input_output_key = f"{step.input_from}_output"
                        if input_output_key in agent_outputs:
                            dep_output = agent_outputs[input_output_key]
                            agent_input = dep_output.output_data
                            logger.info(
                                f"[AGENT_COORD] Agent {step.agent_id} receiving input from {step.input_from}"
                            )
                    
                    # Collect artifact IDs from dependencies
                    # CRITICAL: dependencies contains agent_ids, but agent_outputs is keyed by output_key (agent_id_output)
                    dependency_artifact_ids = []
                    for dep_agent_id in step.dependencies:
                        dep_output_key = f"{dep_agent_id}_output"
                        if dep_output_key in agent_outputs:
                            dep_output = agent_outputs[dep_output_key]
                            # Check if dependency produced an artifact
                            if dep_output.artifact_id:
                                dependency_artifact_ids.append(dep_output.artifact_id)
                    
                    # CRITICAL: Use assigned artifact ID from plan (if exists)
                    # This ensures agents UPDATE existing artifacts instead of creating duplicates
                    assigned_artifact_id = step.assigned_artifact_id if hasattr(step, 'assigned_artifact_id') else None
                    
                    # Execute agent with artifact persistence (Phase 3: Use coordinator)
                    execution_result = await self.execute_agent_with_artifact_persistence(
                        step=step,
                        agent_input=agent_input,
                        widget_config=widget_config,
                        coordinator=coordinator,
                        sibling_families=sibling_families,
                        project_id=project_id,
                        user_id=user_id,
                        conversation_id=conversation_id,  # REQUIRED: Chat always provides conversation_id
                        execution_prompt=execution_prompt,
                        session_id=session_id,
                        execution_id=execution_id,
                        session_summary=current_session_summary,
                        dependency_artifact_ids=dependency_artifact_ids,
                        assigned_artifact_id=assigned_artifact_id,  # NEW: Pass assigned artifact ID from plan
                        all_steps=plan.steps,  # Pass all steps to check for concurrent artifact edits
                        tools=tool_instances if tool_instances else None  # PT:57: Multiple tools (parallel execution)
                    )
                    
                    # Extract agent output and artifact info
                    agent_result = execution_result.get("agent_output")
                    artifact_id = execution_result.get("artifact_id")
                    artifact_type = execution_result.get("artifact_type")
                    
                    # Store artifact ID in agent output for dependency tracking (Phase 5)
                    if artifact_id:
                        agent_result.artifact_id = artifact_id
                        agent_result.artifact_type = artifact_type
                    
                    # Store output
                    agent_outputs[step.output_key] = agent_result
                    
                    # Update session summary for next agent (if available)
                    if hasattr(agent_result, 'session_summary') and agent_result.session_summary:
                        current_session_summary = agent_result.session_summary
                        logger.info(
                            f"[AGENT_COORD] Updated session summary from {step.agent_id}"
                        )
                    
                    if not agent_result.success:
                        logger.error(
                            f"[AGENT_COORD] Agent {step.agent_id} failed: {agent_result.error}"
                        )
                        # Continue with other agents (graceful degradation)
                    elif artifact_id:
                        logger.info(
                            f"[AGENT_COORD] Agent {step.agent_id} completed with artifact {artifact_id} "
                            f"(type: {artifact_type})"
                        )
                        # Register artifact in coordinator
                        await coordinator.register_artifact(
                            artifact_id=artifact_id,
                            artifact_type=artifact_type,
                            agent_id=step.agent_id,
                            project_id=project_id,
                            execution_id=execution_id
                        )
                    
                    executed_step_ids.add(step.agent_id)
                    remaining_steps.remove(step)
                
                # Refresh artifacts after each batch of agents
                await coordinator.refresh_artifacts(
                    project_id=project_id,
                    user_id=user_id,
                    execution_id=execution_id
                )
            
            # Aggregate final output (last agent's output)
            final_step = plan.steps[-1]
            final_output = agent_outputs.get(final_step.output_key)
            
            execution_time = (datetime.now() - start_time).total_seconds()
            
            logger.info(
                f"[AGENT_COORD] Plan execution complete: "
                f"{len(agent_outputs)} agents executed, {execution_time:.2f}s"
            )
            
            # Cleanup coordinator context
            await coordinator.cleanup(project_id=project_id, execution_id=execution_id)
            
            # Collect artifact IDs from all agents
            artifact_ids = []
            for output in agent_outputs.values():
                if output.artifact_id:
                    artifact_ids.append(output.artifact_id)
            
            return {
                "success": True,
                "final_output": final_output.output_data if final_output else {},
                "agent_outputs": {k: v.output_data for k, v in agent_outputs.items()},
                "artifact_ids": artifact_ids,  # Phase 5: Include artifact IDs
                "execution_time_seconds": execution_time,
                "agents_executed": len(agent_outputs),
                "plan": plan
            }
            
        except Exception as e:
            logger.error(f"[AGENT_COORD] Execution failed: {e}", exc_info=True)
            return {
                "success": False,
                "error": str(e),
                "agent_outputs": {k: v.output_data for k, v in agent_outputs.items()},
                "execution_time_seconds": (datetime.now() - start_time).total_seconds()
            }
    
    async def _execute_single_agent(
        self,
        step: AgentExecutionStep,
        agent_input: Optional[Dict[str, Any]],
        widget_config: Dict[str, Any],
        existing_artifacts: List[Dict[str, Any]],
        sibling_families: List[Dict[str, Any]],
        project_id: str,
        user_id: str,
        execution_prompt: Optional[str],
        session_id: Optional[str] = None,
        session_summary: Optional[Any] = None
    ) -> AgentOutput:
        """
        Execute a single agent.
        
        Generates role-specific prompt and calls run_agent.
        """
        start_time = datetime.now()
        
        try:
            # PHASE 3: Use centralized AgentPromptBuilder service
            # Build agent-specific prompt with session context
            # NOTE: _execute_single_agent doesn't have coordinator, so create a minimal coordinator or skip coordinator context
            # For now, using prompt builder without coordinator context (legacy method)
            prompt_builder = get_agent_prompt_builder()
            # Get coordinator if available (fallback to None if not available)
            coordinator = get_widget_context_coordinator()
            prompt = await prompt_builder.build_agent_prompt(
                step=step,
                agent_input=agent_input,
                widget_config=widget_config,
                coordinator=coordinator,
                sibling_families=sibling_families,
                execution_prompt=execution_prompt,
                session_summary=session_summary,
                artifact_type="report",  # Default for legacy method
                project_id=project_id,
                user_id=user_id,
                execution_id="",  # Empty for legacy method
                dependency_artifact_ids=[]  # Empty for legacy method
            )
            
            # Execute agent via unified run_agent with session tracking
            # Extract feedback signals automatically (NO NEW LLM CALLS - uses pattern matching)
            # CRITICAL: Include full context profile for widget execution (vector search, project items, A2A notes)
            logger.info(
                f"[AGENT_COORD] 🎯 Executing widget agent {step.agent_id} ({step.role_name}) "
                f"with full context profile - project={project_id}, conversation={widget_config.get('conversation_id')}"
            )
            result = await run_agent(
                user_id=user_id,
                input=prompt,
                agent_type=f"widget_agent_{step.agent_id}",
                provider="azure",
                model_id="llama-4-scout-17b-16e",
                project_id=project_id,
                widget_id=widget_config.get("_id") or widget_config.get("widget_id"),
                session_id=session_id,  # Pass session ID for continuity
                tools=None,  # Phase 3: Tools passed via execute_agent_with_artifact_persistence (legacy method not used in multi-agent path)
                context_profile=PrecisionContextSystem.get_default_context_profile(
                    agent_type="widget_artifact_executor",
                    project_id=project_id,
                    conversation_id=widget_config.get("conversation_id"),
                    vector_search_limit=10
                ),
                extract_feedback=True,  # NEW: Extract feedback signals from widget execution
                agent_id=step.agent_id  # ✅ Pass agent_id for agent-specific prompts
            )
            
            execution_time = (datetime.now() - start_time).total_seconds()
            
            # Store feedback signals for prompt learning if available
            if hasattr(result, 'feedback_signals') and result.feedback_signals:
                widget_id = widget_config.get("_id") or widget_config.get("widget_id")
                
                # Infer operation from step responsibilities/role_name
                operation = "widget_execution"  # Default
                role_lower = step.role_name.lower()
                responsibilities_lower = " ".join(step.responsibilities).lower()
                
                if "plan" in role_lower or "plan" in responsibilities_lower:
                    operation = "planning"
                elif "generate" in role_lower or "generate" in responsibilities_lower or "create" in responsibilities_lower:
                    operation = "artifact_generation"
                elif "validate" in role_lower or "review" in role_lower or "check" in responsibilities_lower:
                    operation = "validation"
                elif "information" in role_lower or "check" in role_lower:
                    operation = "information_check"
                
                from app.services.unified_feedback_service import get_unified_feedback_service
                unified_feedback_service = get_unified_feedback_service()
                
                # Store general feedback (for any entity tracking)
                # Note: Widget execution doesn't have a specific entity_id, so we skip general feedback
                # General feedback is stored for artifacts/widgets with specific IDs
                
                # Store prompt learning feedback (widget-specific for prompt improvement)
                await unified_feedback_service.store_prompt_feedback(
                    widget_id=widget_id,
                    operation=operation,
                    feedback_signals=result.feedback_signals,
                    user_id=user_id
                )
                logger.info(
                    f"[AGENT_COORD] ✅ Stored feedback signals for prompt learning - "
                    f"widget={widget_id}, operation={operation}, sentiment={result.feedback_signals.sentiment}"
                )
            
            # Parse output
            output_data = result.run_output.content if hasattr(result.run_output, 'content') else {}
            
            # Extract session summary if available
            session_summary_value = None
            if hasattr(result, 'run_output') and hasattr(result.run_output, 'session_summary'):
                session_summary_value = result.run_output.session_summary
            
            return AgentOutput(
                agent_id=step.agent_id,
                role_name=step.role_name,
                output_data=output_data if isinstance(output_data, dict) else {"content": output_data},
                execution_time_seconds=execution_time,
                success=True,
                session_summary=session_summary_value
            )
            
        except Exception as e:
            execution_time = (datetime.now() - start_time).total_seconds()
            logger.error(f"[AGENT_COORD] Agent {step.agent_id} failed: {e}", exc_info=True)
            
            return AgentOutput(
                agent_id=step.agent_id,
                role_name=step.role_name,
                output_data={},
                execution_time_seconds=execution_time,
                success=False,
                error=str(e),
                session_summary=None
            )
    
    # PHASE 3: Helper methods moved to centralized services
    # _build_agent_prompt → AgentPromptBuilder service (get_agent_prompt_builder())
    # _suggest_artifact_type_from_context → ArtifactTypeResolver service (get_artifact_type_resolver())
    
    async def execute_agent_with_artifact_persistence(
        self,
        step: AgentExecutionStep,
        agent_input: Optional[Dict[str, Any]],
        widget_config: Dict[str, Any],
        coordinator: Any,  # WidgetContextCoordinator
        sibling_families: List[Dict[str, Any]],
        project_id: str,
        user_id: str,
        conversation_id: str,  # REQUIRED: Chat always provides conversation_id
        execution_prompt: Optional[str] = None,
        session_id: Optional[str] = None,
        execution_id: str = None,  # Execution ID for coordinator
        session_summary: Optional[Any] = None,
        dependency_artifact_ids: List[str] = [],
        assigned_artifact_id: Optional[str] = None,  # NEW: Artifact ID assigned during planning
        all_steps: Optional[List[AgentExecutionStep]] = None,  # All steps in plan (for checking concurrent edits)
        tools: Optional[List[Any]] = None  # Phase 3: Direct tool injection
    ) -> Dict[str, Any]:
        """
        Execute agent with immediate artifact generation and persistence.
        
        Orchestrates multi-agent execution using centralized services:
        1. Resolve artifact type (ArtifactTypeResolver)
        2. Build agent prompt (AgentPromptBuilder)
        3. Execute agent (run_agent)
        4. Parse LLM output (AgentOutputParser)
        5. Normalize artifact (ArtifactNormalizer)
        6. Validate artifact (ArtifactValidator - done in normalizer)
        7. Persist artifact (ArtifactPersistenceService)
        8. Post to chat (conversational_factory)
        """
        start_time = datetime.now()
        
        # Get artifacts from coordinator
        context = await coordinator.get_context_for_agent(
            agent_id=step.agent_id,
            step=step.role_name,
            dependencies=dependency_artifact_ids,
            project_id=project_id,
            user_id=user_id,
            execution_id=execution_id
        )
        existing_artifacts = context.get("existing_artifacts", [])
        
        try:
            logger.info(
                f"[AGENT_COORD] Executing agent {step.agent_id} ({step.role_name}) "
                f"with artifact persistence"
            )
            
            # Step 1: Generate prompt using widget prompt generator (Phase 2 integration)
            # Try widget prompt generator first, fallback to manual prompt building
            prompt = None
            prompt_generator = get_widget_prompt_generator()
            
            # Infer operation from agent role/responsibilities
            operation = "artifact_generation"
            if any("plan" in r.lower() for r in step.responsibilities):
                operation = "planning"
            elif any("validate" in r.lower() or "review" in r.lower() for r in step.responsibilities):
                operation = "validation"
            
            try:
                # ✅ FIX: Generate prompt per agent (not per operation) - pass agent_id
                generated_prompt_id = await prompt_generator.generate_widget_prompt(
                    widget_config=widget_config,
                    operation=operation,
                    user_id=user_id,
                    agent_id=step.agent_id  # ✅ ADD: Pass agent_id for agent-specific prompts
                )
                
                if generated_prompt_id:
                    logger.info(
                        f"[AGENT_COORD] Generated prompt ID {generated_prompt_id} "
                        f"for agent {step.agent_id} (operation: {operation})"
                    )
                    # Note: Prompt ID is stored, but we still need prompt content for execution
                    # Universal Prompt System will fetch prompt blocks during run_agent()
                    # For now, we'll use manual prompt as the actual input
                    # Future refinement: Fetch prompt content by ID and use it directly
            except Exception as e:
                logger.warning(
                    f"[AGENT_COORD] Prompt generation failed for agent {step.agent_id}: {e}. "
                    f"Using manual prompt fallback."
                )
            
            # PHASE 3: Use centralized services for artifact type resolution and prompt building
            # Step 1.5: Extract artifact type BEFORE execution (for schema enforcement)
            type_resolver = get_artifact_type_resolver()
            artifact_type = type_resolver.resolve_artifact_type(
                step=step,
                widget_config=widget_config,
                existing_artifacts=existing_artifacts
            )
            
            # Validate artifact type and get model
            try:
                artifact_model = ArtifactRegistry.get_ai_model(artifact_type)
            except KeyError:
                logger.error(
                    f"[AGENT_COORD] Invalid artifact type '{artifact_type}' for agent {step.agent_id}, "
                    f"falling back to structured_list"
                )
                artifact_type = "structured_list"
                artifact_model = ArtifactRegistry.get_ai_model(artifact_type)
            
            # Build agent-specific prompt with session context (fallback/primary)
            prompt_builder = get_agent_prompt_builder()
            prompt = await prompt_builder.build_agent_prompt(
                step=step,
                agent_input=agent_input,
                widget_config=widget_config,
                coordinator=coordinator,
                sibling_families=sibling_families,
                execution_prompt=execution_prompt,
                session_summary=session_summary,
                artifact_type=artifact_type,
                project_id=project_id,
                user_id=user_id,
                execution_id=execution_id,
                dependency_artifact_ids=dependency_artifact_ids,
                tools=tools  # Phase 4: Pass tools to prompt builder for tool usage instructions
            )
            
            # Step 2: Execute agent via unified run_agent with session tracking
            # PT:54 (Dual Executor Architecture): Single-stage executor selection with fallback
            # Select executor based on tool availability (tools → tool_artifact_executor, no tools → placeholder_artifact_executor)
            # Automatic fallback: tool_artifact_executor → placeholder_artifact_executor on failure
            
            # ✅ PT:60: Use PrecisionContextSystem for centralized defaults (CEO vision compliant)
            shared_context_profile = PrecisionContextSystem.get_default_context_profile(
                agent_type="widget_artifact_executor",
                project_id=project_id,
                conversation_id=conversation_id,
                vector_search_limit=10
            )
            
            # Shared telemetry context
            shared_telemetry_context = {
                "agent_id": step.agent_id,
                "role_name": step.role_name
            }
            
            # PT:54: Executor selection with automatic fallback
            result = None
            executor_used = None
            
            # Check if tools available
            if tools and len(tools) > 0:
                # Try tool_artifact_executor first (tools + artifacts in single pass)
                tool_names = [getattr(tool, '__name__', str(type(tool).__name__)) for tool in tools]
                logger.info(
                    f"[AGENT_COORD] 🔧 Executing tool_artifact_executor for {step.agent_id} with tools: {tool_names}"
                )
                
                try:
                    result = await run_agent(
                        user_id=user_id,
                        input=prompt,
                        agent_type="tool_artifact_executor",  # PT:54: Single-stage executor with tools
                        provider="google",
                        model_id="gemini-2.0-flash-exp",
                        project_id=project_id,
                        widget_id=widget_config.get("_id") or widget_config.get("widget_id"),
                        session_id=session_id,
                        operation=operation,  # Pass operation for Universal Prompt System
                        artifact_type=artifact_type,  # CRITICAL: Pass artifact_type to load artifact-specific prompts
                        tools=tools,  # Pass tools directly - no A2A notes bridge needed
                        context_profile=shared_context_profile,
                        telemetry_context={
                            **shared_telemetry_context,
                            "executor": "tool_artifact_executor"
                        },
                        agent_id=step.agent_id  # ✅ Pass agent_id for agent-specific prompts
                    )
                    executor_used = "tool_artifact_executor"
                    logger.info(
                        f"[AGENT_COORD] ✅ tool_artifact_executor completed successfully for {step.agent_id}"
                    )
                except Exception as e:
                    # Fallback to placeholder_artifact_executor on failure
                    logger.warning(
                        f"[AGENT_COORD] ⚠️ tool_artifact_executor failed for {step.agent_id}: {e} | "
                        f"Falling back to placeholder_artifact_executor"
                    )
                    result = await run_agent(
                        user_id=user_id,
                        input=prompt,
                        agent_type="placeholder_artifact_executor",  # PT:54: Fallback executor
                        provider="google",
                        model_id="gemini-2.0-flash-exp",
                        project_id=project_id,
                        widget_id=widget_config.get("_id") or widget_config.get("widget_id"),
                        session_id=session_id,
                        operation=operation,
                        artifact_type=artifact_type,
                        tools=None,  # No tools - uses placeholders
                        context_profile=shared_context_profile,
                        telemetry_context={
                            **shared_telemetry_context,
                            "executor": "placeholder_artifact_executor",
                            "fallback_reason": str(e)
                        },
                        agent_id=step.agent_id  # ✅ Pass agent_id for agent-specific prompts
                    )
                    executor_used = "placeholder_artifact_executor"
            else:
                # No tools - use placeholder_artifact_executor
                logger.info(
                    f"[AGENT_COORD] 🎨 Executing placeholder_artifact_executor for {step.agent_id} | "
                    f"Artifact type: {artifact_type} | Operation: {operation} | No tools available"
                )
                
                result = await run_agent(
                    user_id=user_id,
                    input=prompt,
                    agent_type="placeholder_artifact_executor",  # PT:54: Placeholder executor for no-tool artifacts
                    provider="google",
                    model_id="gemini-2.0-flash-exp",
                    project_id=project_id,
                    widget_id=widget_config.get("_id") or widget_config.get("widget_id"),
                    session_id=session_id,
                    operation=operation,
                    artifact_type=artifact_type,
                    tools=None,  # No tools - uses placeholders
                    context_profile=shared_context_profile,
                    telemetry_context={
                        **shared_telemetry_context,
                        "executor": "placeholder_artifact_executor"
                    },
                    agent_id=step.agent_id  # ✅ Pass agent_id for agent-specific prompts
                )
                executor_used = "placeholder_artifact_executor"
            
            execution_time = (datetime.now() - start_time).total_seconds()
            
            # PHASE 1: Use centralized AgentOutputParser service
            # Parse output using centralized service (eliminates 250 lines of duplication)
            output_parser = get_agent_output_parser()
            
            # Extract raw output from result
            raw_output = result.run_output.content if hasattr(result.run_output, 'content') else result.run_output
            
            # Use service to parse output
            output_data = None
            if artifact_model:
                output_data = output_parser.parse_llm_output(
                    raw_output=raw_output,
                    artifact_model=artifact_model,
                    artifact_type=artifact_type,
                    context=f"agent_{step.agent_id}"
                )
                
                # Fallback if service returns None (shouldn't happen, but safety check)
                if output_data is None:
                    logger.warning(f"[AGENT_COORD] ⚠️ Service returned None, using raw output fallback")
                    output_data = {"raw_content": raw_output}
            else:
                # No artifact_model - extract raw content
                output_data = raw_output if hasattr(raw_output, 'content') else {}
                if not isinstance(output_data, dict):
                    output_data = {"content": output_data}
            
            # Extract session summary if available
            session_summary_value = None
            if hasattr(result, 'run_output') and hasattr(result.run_output, 'session_summary'):
                session_summary_value = result.run_output.session_summary
            
            # Step 3: Validate output matches artifact schema (fallback validation)
            # Note: Normalization service handles full validation, this is just a safety check
            # ✅ SKIP validation if output_data already has correct structure with data
            if artifact_model and output_data and isinstance(output_data, dict):
                # Check if already correctly structured (from transformation)
                if output_data.get("type") and output_data.get("dataModel") and output_data.get("data") is not None:
                    # Already correctly structured - skip validation to avoid re-stripping data
                    logger.info(f"[AGENT_COORD] ✅ output_data already correctly structured - skipping redundant validation")
                else:
                    # Need to validate
                    try:
                        validated_data = artifact_model.model_validate(output_data)
                        output_data = validated_data.model_dump(by_alias=True)
                        logger.info(f"[AGENT_COORD] Output validated against {artifact_type} schema (fallback validation)")
                    except Exception as e:
                        logger.error(
                            f"[AGENT_COORD] Output validation failed for {artifact_type}: {e}. "
                            f"Output: {str(output_data)[:200]}"
                        )
                        # Don't fail - use output_data as-is but log warning
            
            # Create AgentOutput
            agent_output = AgentOutput(
                agent_id=step.agent_id,
                role_name=step.role_name,
                output_data=output_data,
                execution_time_seconds=execution_time,
                success=True,
                session_summary=session_summary_value
            )
            
            # PHASE 3: Use centralized ArtifactPersistenceService for artifact ID resolution
            # Step 4: Resolve artifact ID using service
            persistence_service = get_artifact_persistence_service()
            existing_artifact_id = persistence_service.resolve_artifact_id(
                assigned_id=assigned_artifact_id,
                step=step,
                widget_config=widget_config,
                            existing_artifacts=existing_artifacts,
                            artifact_type=artifact_type
            )
            
            if existing_artifact_id:
                # Check if other agents in this execution are also editing this artifact
                other_agents_editing = []
                if all_steps:
                    other_agents_editing = [
                        s.agent_id for s in all_steps
                        if s.agent_id != step.agent_id
                        and hasattr(s, 'assigned_artifact_id')
                        and s.assigned_artifact_id == existing_artifact_id
                    ]
                if other_agents_editing:
                    logger.info(
                        f"[AGENT_COORD] ✅ Agent {step.agent_id} will UPDATE existing artifact {existing_artifact_id} "
                        f"(type: {artifact_type}). NOTE: {len(other_agents_editing)} other agent(s) will also edit this artifact: {other_agents_editing}"
                    )
                else:
                    logger.info(
                        f"[AGENT_COORD] ✅ Agent {step.agent_id} will UPDATE existing artifact {existing_artifact_id} "
                        f"(type: {artifact_type})"
                    )
            else:
                logger.info(
                    f"[AGENT_COORD] Agent {step.agent_id} will CREATE new {artifact_type} artifact "
                    f"(no existing artifact found)"
                )
            
            # PHASE 3: Use centralized ArtifactNormalizer service
            # Step 5: Normalize output_data to BaseArtifactAIGenerated
            widget_id = widget_config.get("_id") or widget_config.get("widget_id", "")
            widget_title = widget_config.get("widget_name") or widget_config.get("widgetName") or ""
            normalizer = get_artifact_normalizer()
            ai_artifact = normalizer.normalize_to_ai_generated(
                output_data=output_data,
                artifact_type=artifact_type,
                widget_title=widget_title
            )
            
            # PHASE 3: Use centralized ArtifactPersistenceService for persistence
            # Step 5: Persist artifact to Convex
            artifact_id = await persistence_service.persist_artifact(
                ai_artifact=ai_artifact,
                artifact_id=existing_artifact_id,
                project_id=project_id,
                user_id=user_id,
                widget_id=widget_id,
                artifact_type=artifact_type
                    )
            
            # Step 6: Post artifact creation to chat immediately
            if artifact_id:
                factory = get_conversational_factory()
                family_identity = widget_config.get("familyIdentity", {})
                family_name = family_identity.get("familyName", "Widget")
                widget_id = widget_config.get("_id") or widget_config.get("widget_id")
                
                post_result = await factory.post_artifact_creation(
                    project_id=project_id,
                    user_id=user_id,
                    artifact_id=artifact_id,
                    artifact_type=artifact_type,
                    artifact_title=f"{step.role_name} Output",
                    widget_id=widget_id,
                    family_name=family_name,
                    conversation_id=conversation_id  # Pass conversation_id from chat
                )
                
                if post_result.success:
                    logger.info(
                        f"[AGENT_COORD] Posted artifact {artifact_id} to conversation"
                    )
                else:
                    logger.warning(
                        f"[AGENT_COORD] Failed to post artifact to chat: {post_result.error}"
                    )
            
            return {
                "agent_output": agent_output,
                "artifact_id": artifact_id,
                "artifact_type": artifact_type,
                "success": True
            }
            
        except Exception as e:
            execution_time = (datetime.now() - start_time).total_seconds()
            logger.error(
                f"[AGENT_COORD] Agent {step.agent_id} execution failed: {e}",
                exc_info=True
            )
            
            # Return failed AgentOutput
            failed_output = AgentOutput(
                agent_id=step.agent_id,
                role_name=step.role_name,
                output_data={},
                execution_time_seconds=execution_time,
                success=False,
                error=str(e),
                session_summary=None
            )
            
            return {
                "agent_output": failed_output,
                "artifact_id": None,
                "artifact_type": None,
                "success": False
            }


# Singleton instance
_agent_coordinator: Optional['AgentCoordinator'] = None
_coordinator_lock = threading.Lock()


def get_agent_coordinator() -> AgentCoordinator:
    """Get singleton coordinator instance (thread-safe)."""
    global _agent_coordinator
    if _agent_coordinator is None:
        with _coordinator_lock:
            if _agent_coordinator is None:
                _agent_coordinator = AgentCoordinator()
    return _agent_coordinator
