"""
Team Leader Coordinator

Orchestrates team coordination with concurrent execution, shared artifact state, and incremental building.
Extracted from Agno Teams patterns - no external dependency.

Pattern: PT:4 (Atomicity), PT:2 (Backend-to-Convex Bridge), L:IV (Atomicity Principle), L:II (API Integration)
"""

import logging
import asyncio
from typing import Dict, Any, List, Optional, Tuple
from datetime import datetime

from app.models.agent_coordination import AgentExecutionPlan, AgentExecutionStep, AgentOutput
from app.services.agent_coordinator import AgentCoordinator
from app.services.shared_artifact_state import SharedArtifactState, create_shared_artifact_state
from app.services.artifact_merge_service import ArtifactMergeService, get_artifact_merge_service

logger = logging.getLogger(__name__)


class TeamLeaderCoordinator:
    """
    Coordinates team members with concurrent execution for independent agents.
    
    Pattern extracted from Agno Teams:
    - Detects independent agents (no dependencies)
    - Executes independent agents concurrently (asyncio.gather)
    - Executes dependent agents sequentially (after dependencies)
    """
    
    def __init__(self):
        """Initialize team leader coordinator."""
        self.agent_coordinator = AgentCoordinator()
        self.merge_service = get_artifact_merge_service()
        # Track which tools have been called in current execution (for deduplication)
        self._called_tools: Dict[str, str] = {}  # tool_name → agent_id that called it
    
    def _build_dependency_graph(self, steps: List[AgentExecutionStep]) -> Dict[str, List[str]]:
        """
        Build dependency graph from execution steps.
        
        Args:
            steps: List of agent execution steps
            
        Returns:
            Dictionary mapping agent_id -> list of dependency agent_ids
        """
        graph: Dict[str, List[str]] = {}
        
        for step in steps:
            # Get dependencies from step
            dependencies = step.dependencies.copy()
            
            # Add input_from as dependency if exists
            if step.input_from:
                dependencies.append(step.input_from)
            
            # Remove duplicates
            dependencies = list(set(dependencies))
            
            graph[step.agent_id] = dependencies
        
        return graph
    
    async def _get_existing_tool_results(
        self,
        tool_name: str,
        conversation_id: str,
        limit: int = 10
    ) -> Optional[Dict[str, Any]]:
        """
        Get existing tool results from A2A notes for a specific tool.
        
        Pattern: PT:51 (Dynamic Tool-to-Artifact Pipeline), PT:53 (A2A Note Formatting)
        
        Args:
            tool_name: Tool identifier (e.g., "GmailTools")
            conversation_id: Conversation ID to filter A2A notes
            limit: Maximum number of A2A notes to check
            
        Returns:
            Dictionary with tool results if found, None otherwise
            Format: {
                "raw_tool_data": {...},
                "agent_id": "...",
                "tool_calls": [...]
            }
        """
        try:
            from app.convex_toolkit.api.a2a_notes_convex import get_latest_a2a_notes
            
            # Query A2A notes for this conversation
            a2a_response = await get_latest_a2a_notes(
                conversation_id=conversation_id,
                limit=limit
            )
            
            if not a2a_response.success or not a2a_response.data:
                return None
            
            notes = a2a_response.data if isinstance(a2a_response.data, list) else []
            
            # Find A2A note with tool results matching this tool_name
            for note in notes:
                report = note.get("report", {})
                raw_tool_data = report.get("raw_tool_data")
                
                if not raw_tool_data:
                    continue
                
                # Check if any tool calls match this tool_name
                tool_calls = raw_tool_data.get("tool_calls", [])
                matching_calls = [
                    tc for tc in tool_calls
                    if tc.get("tool_name") == tool_name
                ]
                
                if matching_calls:
                    # Found existing tool results for this tool
                    return {
                        "raw_tool_data": raw_tool_data,
                        "agent_id": note.get("agentId", "unknown"),
                        "tool_calls": matching_calls,
                        "content": raw_tool_data.get("content", "")
                    }
            
            return None
            
        except Exception as e:
            logger.warning(
                f"[TeamLeaderCoordinator] Failed to get existing tool results for {tool_name}: {e}",
                exc_info=True
            )
            return None
    
    def _format_existing_tool_results(self, tool_results: Dict[str, Any]) -> str:
        """
        Format existing tool results for agent context.
        
        Pattern: PT:53 (A2A Note Formatting for Tool Data)
        
        Args:
            tool_results: Dictionary with raw_tool_data, tool_calls, content
            
        Returns:
            Formatted string for agent prompt
        """
        raw_tool_data = tool_results.get("raw_tool_data", {})
        tool_calls = tool_results.get("tool_calls", [])
        content = tool_results.get("content", "")
        agent_id = tool_results.get("agent_id", "unknown")
        
        context_parts = []
        context_parts.append("   ⚠️ === TOOL EXECUTION RESULTS (USE THIS DATA) ===")
        context_parts.append("   🔧 Tool execution has already completed. The data below is ready to use.")
        context_parts.append(f"   📊 Tools Called: {len(tool_calls)} (by agent {agent_id})")
        
        # Show tool call summary
        for tc_idx, tc in enumerate(tool_calls[:5], 1):
            tool_name = tc.get("tool_name", "unknown")
            args = tc.get("args", {})
            context_parts.append(f"      {tc_idx}. {tool_name}({args})")
        
        # Display raw tool data content prominently
        if content:
            context_parts.append("   📦 RAW TOOL DATA CONTENT (Extract from here):")
            context_parts.append("   ┌─────────────────────────────────────────────────────────┐")
            # Show up to 200 lines
            content_lines = content.split('\n')
            for line in content_lines[:200]:
                context_parts.append(f"   │ {line}")
            if len(content_lines) > 200:
                context_parts.append(f"   │ ... (truncated, total {len(content_lines)} lines) ...")
            context_parts.append("   └─────────────────────────────────────────────────────────┘")
            context_parts.append("   ⚠️ IMPORTANT: Use the content above. Do NOT try to call tools.")
            context_parts.append(f"   📊 Content length: {len(content)} chars")
        else:
            context_parts.append("   ⚠️ WARNING: raw_tool_data.content is empty")
        
        return "\n".join(context_parts)
    
    def _topological_sort(self, dependency_graph: Dict[str, List[str]]) -> List[List[str]]:
        """
        Topological sort of agents by dependency level.
        
        Returns agents grouped by dependency level (independent agents first, dependent agents later).
        Agents in the same level can execute concurrently.
        
        Args:
            dependency_graph: Dictionary mapping agent_id -> list of dependency agent_ids
            
        Returns:
            List of lists, where each inner list contains agent_ids that can execute in parallel
        """
        # Build in-degree map (how many dependencies each agent has)
        in_degree: Dict[str, int] = {agent_id: 0 for agent_id in dependency_graph}
        
        # Count dependencies
        for agent_id, dependencies in dependency_graph.items():
            for dep in dependencies:
                if dep in in_degree:
                    in_degree[dep] = in_degree.get(dep, 0) + 1
        
        # Actually, we need to count how many dependencies each agent HAS, not how many depend on it
        # Fix: Count incoming edges
        in_degree = {agent_id: len(dependencies) for agent_id, dependencies in dependency_graph.items()}
        
        # Build execution levels
        execution_levels: List[List[str]] = []
        remaining = set(dependency_graph.keys())
        
        while remaining:
            # Find agents with no dependencies (in_degree == 0)
            current_level = [
                agent_id for agent_id in remaining
                if in_degree.get(agent_id, 0) == 0
            ]
            
            if not current_level:
                # Circular dependency or error - break
                logger.warning(
                    f"[TeamLeaderCoordinator] Circular dependency detected. Remaining: {remaining}"
                )
                # Add remaining agents as final level (will execute sequentially)
                current_level = list(remaining)
            
            execution_levels.append(current_level)
            remaining -= set(current_level)
            
            # Decrease in-degree for agents that depend on current level
            for agent_id in current_level:
                for other_agent_id, dependencies in dependency_graph.items():
                    if agent_id in dependencies and other_agent_id in remaining:
                        in_degree[other_agent_id] = in_degree.get(other_agent_id, 0) - 1
        
        return execution_levels
    
    async def _execute_agent_step(
        self,
        step: AgentExecutionStep,
        agent_outputs: Dict[str, AgentOutput],
        widget_config: Dict[str, Any],
        existing_artifacts: List[Dict[str, Any]],
        sibling_families: List[Dict[str, Any]],
        project_id: str,
        user_id: str,
        conversation_id: str,
        execution_prompt: Optional[str],
        session_id: Optional[str],
        execution_id: str,
        coordinator: Any,
        tool_instances: Optional[Dict[str, Any]],
        current_session_summary: Optional[Any],
        all_steps: List[AgentExecutionStep]
    ) -> Tuple[str, AgentOutput, Optional[str], Optional[str]]:
        """
        Execute a single agent step.
        
        Returns:
            Tuple of (agent_id, agent_output, artifact_id, artifact_type)
        """
        logger.info(
            f"[TeamLeaderCoordinator] Executing agent {step.agent_id} ({step.role_name})"
        )
        
        # Get input from dependency (if exists)
        agent_input = None
        if step.input_from and step.input_from in agent_outputs:
            dep_output = agent_outputs[step.input_from]
            agent_input = dep_output.output_data
            logger.info(
                f"[TeamLeaderCoordinator] Agent {step.agent_id} receiving input from {step.input_from}"
            )
        
        # Collect artifact IDs from dependencies
        dependency_artifact_ids = []
        for dep_key in step.dependencies:
            if dep_key in agent_outputs:
                dep_output = agent_outputs[dep_key]
                if dep_output.artifact_id:
                    dependency_artifact_ids.append(dep_output.artifact_id)
        
        # Use assigned artifact ID from plan (if exists)
        assigned_artifact_id = step.assigned_artifact_id if hasattr(step, 'assigned_artifact_id') else None
        
        # Extract agent-specific tool from tool_instances dict
        agent_tool = None
        tool_name = None
        existing_tool_results = None
        
        if tool_instances and isinstance(tool_instances, dict):
            agent_tool = tool_instances.get(step.agent_id)
            if agent_tool:
                # Get tool name from class name (e.g., "GmailTools")
                tool_name = type(agent_tool).__name__
                logger.info(
                    f"[TeamLeaderCoordinator] Agent {step.agent_id} using agent-specific tool: {tool_name}"
                )
                
                # Check for existing tool results (deduplication)
                # Check if tool was already called by another agent in this execution
                if tool_name in self._called_tools:
                    previous_agent_id = self._called_tools[tool_name]
                    logger.info(
                        f"[TeamLeaderCoordinator] 🔄 Tool {tool_name} already called by {previous_agent_id}, "
                        f"checking A2A notes for existing results"
                    )
                
                # Query A2A notes for existing tool results
                existing_tool_results = await self._get_existing_tool_results(
                    tool_name=tool_name,
                    conversation_id=conversation_id,
                    limit=10
                )
                
                if existing_tool_results:
                    logger.info(
                        f"[TeamLeaderCoordinator] ✅ Found existing tool results for {tool_name} "
                        f"(from agent {existing_tool_results.get('agent_id')}) - using instead of calling tool"
                    )
                    # Format tool results for agent context
                    tool_results_context = self._format_existing_tool_results(existing_tool_results)
                    # Append to execution_prompt (agent will see tool results in context)
                    if execution_prompt:
                        execution_prompt = f"{execution_prompt}\n\n{tool_results_context}"
                    else:
                        execution_prompt = tool_results_context
                    # Don't pass tool to agent (tool already executed)
                    agent_tool = None
                else:
                    # No existing results - agent will call tool (first time)
                    # Mark tool as called for deduplication
                    self._called_tools[tool_name] = step.agent_id
                    logger.info(
                        f"[TeamLeaderCoordinator] 🔧 Tool {tool_name} not found in A2A notes - "
                        f"agent {step.agent_id} will call tool (first time)"
                    )
        
        # Execute agent with artifact persistence
        execution_result = await self.agent_coordinator.execute_agent_with_artifact_persistence(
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
            all_steps=all_steps,
            tools=[agent_tool] if agent_tool else None
        )
        
        # Extract agent output and artifact info
        agent_result = execution_result.get("agent_output")
        artifact_id = execution_result.get("artifact_id")
        artifact_type = execution_result.get("artifact_type")
        
        # Store artifact ID in agent output for dependency tracking
        if artifact_id:
            agent_result.artifact_id = artifact_id
            agent_result.artifact_type = artifact_type
        
        return (step.agent_id, agent_result, artifact_id, artifact_type)
    
    async def execute_plan_concurrent(
        self,
        plan: AgentExecutionPlan,
        widget_config: Dict[str, Any],
        existing_artifacts: List[Dict[str, Any]],
        sibling_families: List[Dict[str, Any]],
        project_id: str,
        user_id: str,
        conversation_id: str,
        execution_prompt: Optional[str] = None,
        session_id: Optional[str] = None,
        tool_instances: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Execute multi-agent plan with concurrent execution for independent agents.
        
        Pattern: PT:4 (Atomicity), L:IV (Atomicity Principle)
        - Independent agents execute concurrently (asyncio.gather)
        - Dependent agents execute sequentially (after dependencies)
        
        Args:
            plan: Execution plan with steps
            widget_config: Widget configuration
            existing_artifacts: Existing artifacts (context)
            sibling_families: Sibling widget families (context)
            project_id: Project ID
            user_id: User ID
            conversation_id: Conversation ID
            execution_prompt: Optional execution context
            session_id: Optional session ID
            tool_instances: Optional tool instances
            
        Returns:
            Dict with:
                - final_output: Aggregated output from all agents
                - agent_outputs: Individual agent outputs
                - execution_time_seconds: Total time
        """
        start_time = datetime.now()
        
        # Generate session ID if not provided
        if not session_id:
            widget_id = widget_config.get("_id") or widget_config.get("widget_id", "unknown")
            session_id = f"multiagent_{widget_id}_{int(start_time.timestamp())}"
        
        # Generate execution_id
        widget_id = widget_config.get("_id") or widget_config.get("widget_id", "unknown")
        execution_id = session_id or f"exec_{widget_id}_{int(start_time.timestamp())}"
        
        # Get coordinator instance (for artifact management)
        from app.services.widget_context_coordinator import get_widget_context_coordinator
        coordinator = get_widget_context_coordinator()
        
        # Initialize context with existing artifacts
        await coordinator.initialize_context(
            project_id=project_id,
            user_id=user_id,
            execution_id=execution_id,
            initial_artifacts=existing_artifacts
        )
        
        # Build dependency graph
        dependency_graph = self._build_dependency_graph(plan.steps)
        
        # Topological sort (group by dependency level)
        execution_levels = self._topological_sort(dependency_graph)
        
        logger.info(
            f"[TeamLeaderCoordinator] Execution plan: {len(execution_levels)} levels, "
            f"{sum(len(level) for level in execution_levels)} total agents"
        )
        
        # Track outputs and session summary
        agent_outputs: Dict[str, AgentOutput] = {}
        current_session_summary = None
        
        # Reset called_tools tracking for this execution (deduplication)
        self._called_tools = {}
        
        # Create step lookup
        step_lookup: Dict[str, AgentExecutionStep] = {
            step.agent_id: step for step in plan.steps
        }
        
        try:
            # Execute by level (concurrent within level, sequential across levels)
            for level_idx, level_agent_ids in enumerate(execution_levels):
                logger.info(
                    f"[TeamLeaderCoordinator] Level {level_idx + 1}/{len(execution_levels)}: "
                    f"Executing {len(level_agent_ids)} agents concurrently: {level_agent_ids}"
                )
                
                # Get steps for this level
                level_steps = [step_lookup[agent_id] for agent_id in level_agent_ids if agent_id in step_lookup]
                
                # Execute agents in this level concurrently
                async def execute_step(step: AgentExecutionStep) -> Tuple[str, AgentOutput, Optional[str], Optional[str]]:
                    return await self._execute_agent_step(
                        step=step,
                        agent_outputs=agent_outputs,
                        widget_config=widget_config,
                        existing_artifacts=existing_artifacts,
                        sibling_families=sibling_families,
                        project_id=project_id,
                        user_id=user_id,
                        conversation_id=conversation_id,
                        execution_prompt=execution_prompt,
                        session_id=session_id,
                        execution_id=execution_id,
                        coordinator=coordinator,
                        tool_instances=tool_instances,
                        current_session_summary=current_session_summary,
                        all_steps=plan.steps
                    )
                
                # Concurrent execution for this level (PT:4, L:IV)
                results = await asyncio.gather(*[execute_step(step) for step in level_steps])
                
                # Process results with shared state and merge service
                for agent_id, agent_output, artifact_id, artifact_type in results:
                    # Store output
                    step = step_lookup[agent_id]
                    agent_outputs[step.output_key] = agent_output
                    
                    # Update session summary
                    if hasattr(agent_output, 'session_summary') and agent_output.session_summary:
                        current_session_summary = agent_output.session_summary
                        logger.info(
                            f"[TeamLeaderCoordinator] Updated session summary from {agent_id}"
                        )
                    
                    if not agent_output.success:
                        logger.error(
                            f"[TeamLeaderCoordinator] Agent {agent_id} failed: {agent_output.error}"
                        )
                    elif artifact_id:
                        logger.info(
                            f"[TeamLeaderCoordinator] Agent {agent_id} completed with artifact {artifact_id} "
                            f"(type: {artifact_type})"
                        )
                        
                        # PHASE 3 & 4: Integrate shared state and merge service
                        # Get shared artifact state
                        shared_state = create_shared_artifact_state(
                            artifact_id=artifact_id,
                            user_id=user_id
                        )
                        
                        # Get current artifact state (all agents see current state)
                        current_state = await shared_state.get_current_state()
                        
                        if current_state and agent_output.output_data:
                            # PHASE 4: Merge outputs incrementally (preserve all contributions)
                            merged_result = self.merge_service.merge_incremental(
                                existing_data=current_state.get("data"),
                                new_data=agent_output.output_data.get("data") if isinstance(agent_output.output_data, dict) else agent_output.output_data,
                                existing_data_model=current_state.get("data_model"),
                                new_data_model=agent_output.output_data.get("data_model") if isinstance(agent_output.output_data, dict) else None,
                                existing_tags=current_state.get("tags"),
                                new_tags=agent_output.output_data.get("tags") if isinstance(agent_output.output_data, dict) else None
                            )
                            
                            # PHASE 3: Update shared state incrementally (merge, don't overwrite)
                            widget_id = widget_config.get("_id") or widget_config.get("widget_id", "unknown")
                            update_success = await shared_state.update_incremental(
                                merged_data=merged_result,
                                updated_by=widget_id,
                                edit_source="widget"
                            )
                            
                            if update_success:
                                logger.info(
                                    f"[TeamLeaderCoordinator] ✅ Merged and updated artifact {artifact_id} "
                                    f"incrementally (preserved all contributions)"
                                )
                            else:
                                logger.warning(
                                    f"[TeamLeaderCoordinator] ⚠️ Failed to update artifact {artifact_id} "
                                    f"(version conflict or error)"
                                )
                        
                        # Register artifact in coordinator
                        await coordinator.register_artifact(
                            artifact_id=artifact_id,
                            artifact_type=artifact_type,
                            agent_id=agent_id,
                            project_id=project_id,
                            execution_id=execution_id
                        )
                
                # Refresh artifacts after each level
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
                f"[TeamLeaderCoordinator] ✅ Plan execution complete: "
                f"{len(agent_outputs)} agents, {execution_time:.2f}s"
            )
            
            return {
                "final_output": final_output,
                "agent_outputs": agent_outputs,
                "execution_time_seconds": execution_time
            }
            
        except Exception as e:
            logger.error(
                f"[TeamLeaderCoordinator] ❌ Plan execution failed: {e}",
                exc_info=True
            )
            raise
    
    async def coordinate_team(
        self,
        plan: AgentExecutionPlan,
        widget_config: Dict[str, Any],
        existing_artifacts: List[Dict[str, Any]],
        sibling_families: List[Dict[str, Any]],
        project_id: str,
        user_id: str,
        conversation_id: str,
        execution_prompt: Optional[str] = None,
        session_id: Optional[str] = None,
        tool_instances: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Coordinate team execution with concurrent execution, shared state, and incremental building.
        
        Main coordination method that orchestrates all patterns:
        - Concurrent execution (independent agents)
        - Shared artifact state (all agents see current state)
        - Incremental building (merge outputs, preserve contributions)
        
        Pattern: PT:4 (Atomicity), PT:2 (Backend-to-Convex Bridge), L:IV, L:II
        
        Args:
            plan: Execution plan with steps (from AgentExecutionPlanner or team leader delegation)
            widget_config: Widget configuration
            existing_artifacts: Existing artifacts (context)
            sibling_families: Sibling widget families (context)
            project_id: Project ID
            user_id: User ID
            conversation_id: Conversation ID
            execution_prompt: Optional execution context
            session_id: Optional session ID
            tool_instances: Optional tool instances
            
        Returns:
            Dict with:
                - final_output: Aggregated output from all agents
                - agent_outputs: Individual agent outputs
                - execution_time_seconds: Total time
        """
        # Delegate to execute_plan_concurrent (already integrates all patterns)
        return await self.execute_plan_concurrent(
            plan=plan,
            widget_config=widget_config,
            existing_artifacts=existing_artifacts,
            sibling_families=sibling_families,
            project_id=project_id,
            user_id=user_id,
            conversation_id=conversation_id,
            execution_prompt=execution_prompt,
            session_id=session_id,
            tool_instances=tool_instances
        )

