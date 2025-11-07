"""
Agent Execution Planner

Analyzes widget family's agent roster and generates execution plan with:
- Dependency graph (which agents depend on which)
- Spawn evaluation (which specialists to spawn)
- Execution order (dependency-sorted sequence)
"""

import logging
import re
from typing import Dict, Any, List, Optional
from app.models.agent_coordination import (
    AgentExecutionPlan,
    AgentExecutionStep
)

logger = logging.getLogger(__name__)


class AgentExecutionPlanner:
    """
    Plans multi-agent execution for widget families.
    
    Takes agent roster + task context → generates execution plan.
    """
    
    async def plan_execution(
        self,
        widget_config: Dict[str, Any],
        existing_artifacts: List[Dict[str, Any]],
        project_id: str,
        user_id: str
    ) -> AgentExecutionPlan:
        """
        Generate execution plan for widget family.
        
        Steps:
        1. Extract agent roster from widget config
        2. Evaluate spawn conditions (which specialists to spawn)
        3. Analyze dependencies (which agents depend on which)
        4. Sort by dependencies (topological sort)
        5. Generate execution plan
        
        Args:
            widget_config: Widget configuration (includes agent roster)
            existing_artifacts: Existing artifacts (for spawn condition eval)
            project_id: Project ID
            user_id: User ID
        
        Returns:
            AgentExecutionPlan with dependency-sorted steps
        """
        try:
            family_identity = widget_config.get("familyIdentity", {})
            agent_roster = widget_config.get("agentRoster", [])
            widget_id = widget_config.get("_id") or widget_config.get("widget_id")
            
            family_name = family_identity.get("familyName", "Unknown Family")
            
            logger.info(
                f"[EXEC_PLANNER] Planning execution for {family_name} "
                f"with {len(agent_roster)} agents in roster"
            )
            
            if not agent_roster:
                raise ValueError(f"No agent roster found for widget {widget_id}")
            
            # Step 1: Evaluate spawn conditions
            spawn_decisions = await self._evaluate_spawn_conditions(
                agent_roster=agent_roster,
                existing_artifacts=existing_artifacts,
                widget_config=widget_config
            )
            
            # Step 2: Build dependency graph
            dependency_graph = self._build_dependency_graph(
                agent_roster=agent_roster,
                spawn_decisions=spawn_decisions
            )
            
            # Step 3: Topological sort (execution order)
            execution_order = self._topological_sort(dependency_graph)
            
            # Step 4: Generate execution steps
            steps = []
            for order_idx, agent_id in enumerate(execution_order):
                agent = next(a for a in agent_roster if a.get("agentId") == agent_id)
                
                step = AgentExecutionStep(
                    agent_id=agent_id,
                    role_name=agent.get("roleName"),
                    spawn_condition=agent.get("spawnCondition"),
                    should_spawn=spawn_decisions[agent_id],
                    dependencies=dependency_graph.get(agent_id, []),
                    input_from=dependency_graph.get(agent_id, [None])[0] if dependency_graph.get(agent_id) else None,
                    output_key=f"{agent_id}_output",
                    responsibilities=agent.get("responsibilities", []),
                    execution_order=order_idx
                )
                steps.append(step)
            
            # Only keep agents that should spawn
            spawned_steps = [s for s in steps if s.should_spawn]
            
            plan = AgentExecutionPlan(
                widget_id=widget_id,
                family_name=family_name,
                steps=spawned_steps,
                total_agents=len(spawned_steps),
                core_agents=sum(1 for s in spawned_steps if "always" in s.spawn_condition.lower()),
                specialist_agents=sum(1 for s in spawned_steps if "always" not in s.spawn_condition.lower()),
                has_dependencies=any(len(s.dependencies) > 0 for s in spawned_steps),
                max_depth=max((s.execution_order for s in spawned_steps), default=0) + 1
            )
            
            logger.info(
                f"[EXEC_PLANNER] Generated plan: {plan.total_agents} agents, "
                f"{plan.core_agents} core, {plan.specialist_agents} specialists, "
                f"max depth: {plan.max_depth}"
            )
            
            return plan
            
        except Exception as e:
            logger.error(f"[EXEC_PLANNER] Planning failed: {e}", exc_info=True)
            raise
    
    async def _evaluate_spawn_conditions(
        self,
        agent_roster: List[Dict[str, Any]],
        existing_artifacts: List[Dict[str, Any]],
        widget_config: Dict[str, Any]
    ) -> Dict[str, bool]:
        """
        Evaluate which agents should spawn based on conditions.
        
        Spawn conditions:
        - "always" → Always spawn
        - "if_conflicting_data" → Spawn if data conflicts detected
        - "if_complex" → Spawn if task complexity high
        - "if_artifact_exceeds_N" → Spawn if artifact size > threshold
        
        Returns:
            Dict mapping agent_id → should_spawn (bool)
        """
        decisions = {}
        
        for agent in agent_roster:
            agent_id = agent.get("agentId")
            spawn_condition = agent.get("spawnCondition", "always").lower()
            
            # Evaluate condition
            if "always" in spawn_condition:
                should_spawn = True
            elif "if_conflicting" in spawn_condition:
                # Check if existing artifacts have conflicts
                should_spawn = self._check_for_conflicts(existing_artifacts)
            elif "if_complex" in spawn_condition:
                # Check task complexity
                should_spawn = self._check_complexity(widget_config)
            elif "if_artifact_exceeds" in spawn_condition:
                # Check artifact size
                should_spawn = self._check_artifact_size(existing_artifacts)
            else:
                # Unknown condition → spawn by default
                should_spawn = True
            
            decisions[agent_id] = should_spawn
            logger.info(
                f"[EXEC_PLANNER] Agent {agent_id}: "
                f"condition='{spawn_condition}', spawn={should_spawn}"
            )
        
        return decisions
    
    def _check_for_conflicts(self, artifacts: List[Dict]) -> bool:
        """Check if artifacts contain conflicting data (placeholder)."""
        # TODO: Implement conflict detection logic
        return len(artifacts) > 3  # Simple heuristic for now
    
    def _check_complexity(self, widget_config: Dict) -> bool:
        """Check if task is complex (placeholder)."""
        # TODO: Implement complexity analysis
        mission = widget_config.get("familyIdentity", {}).get("mission", "")
        return len(mission) > 100  # Simple heuristic
    
    def _check_artifact_size(self, artifacts: List[Dict]) -> bool:
        """Check if artifacts exceed size threshold (placeholder)."""
        # TODO: Implement size checking
        return any(len(str(a.get("data", {}))) > 1000 for a in artifacts)
    
    def _build_dependency_graph(
        self,
        agent_roster: List[Dict[str, Any]],
        spawn_decisions: Dict[str, bool]
    ) -> Dict[str, List[str]]:
        """
        Build dependency graph from agent roster.
        
        Dependencies inferred from:
        1. Explicit dependencies (if stored in roster)
        2. Implicit dependencies (agents that spawn conditionally depend on always-spawning agents)
        3. Semantic dependencies parsed from spawn conditions (e.g., "when agent X completes")
        
        Returns:
            Dict mapping agent_id → [dependency_agent_ids]
        """
        graph = {}
        
        # Build agent lookup by role name and ID
        agent_by_id = {a.get("agentId"): a for a in agent_roster}
        agent_by_role = {
            a.get("roleName", "").lower().replace(" ", "_"): a.get("agentId")
            for a in agent_roster
        }
        
        # Get always-spawning (core) agents
        core_agents = [
            a.get("agentId")
            for a in agent_roster
            if spawn_decisions.get(a.get("agentId")) and "always" in a.get("spawnCondition", "").lower()
        ]
        
        logger.debug(
            f"[EXEC_PLANNER] Building dependency graph. "
            f"Core agents: {core_agents}, "
            f"Spawning agents: {[aid for aid, spawn in spawn_decisions.items() if spawn]}"
        )
        
        for agent in agent_roster:
            agent_id = agent.get("agentId")
            
            # Skip agents that won't spawn
            if not spawn_decisions.get(agent_id):
                logger.debug(f"[EXEC_PLANNER] Skipping non-spawning agent {agent_id}")
                continue
            
            spawn_condition = agent.get("spawnCondition", "").lower()
            role_name = agent.get("roleName", "")
            
            # Try to parse semantic dependencies from spawn condition
            dependencies = self._parse_semantic_dependencies(
                spawn_condition=spawn_condition,
                agent_by_role=agent_by_role,
                agent_by_id=agent_by_id,
                core_agents=core_agents
            )
            
            if dependencies:
                graph[agent_id] = dependencies
                logger.debug(
                    f"[EXEC_PLANNER] Agent {agent_id} ({role_name}) "
                    f"depends on: {dependencies}"
                )
            else:
                # No semantic dependencies found
                # Implicit dependency: specialists depend on core agents
                if "always" not in spawn_condition and core_agents:
                    # Specialist depends on first core agent (fallback)
                    graph[agent_id] = [core_agents[0]]
                    logger.debug(
                        f"[EXEC_PLANNER] Agent {agent_id} ({role_name}) "
                        f"has no semantic deps, defaulting to first core agent: {core_agents[0]}"
                    )
                else:
                    # Core agent has no dependencies
                    graph[agent_id] = []
                    logger.debug(
                        f"[EXEC_PLANNER] Agent {agent_id} ({role_name}) "
                        f"has no dependencies (core agent)"
                    )
        
        # Validate all dependencies exist in spawning set
        spawning_agent_ids = {aid for aid, spawn in spawn_decisions.items() if spawn}
        for agent_id, deps in graph.items():
            for dep in deps:
                if dep not in spawning_agent_ids:
                    logger.warning(
                        f"[EXEC_PLANNER] Agent {agent_id} depends on {dep}, "
                        f"but {dep} is not spawning. This may cause cycle detection issues."
                    )
        
        logger.info(f"[EXEC_PLANNER] Built dependency graph: {graph}")
        return graph
    
    def _parse_semantic_dependencies(
        self,
        spawn_condition: str,
        agent_by_role: Dict[str, str],
        agent_by_id: Dict[str, Dict[str, Any]],
        core_agents: List[str]
    ) -> List[str]:
        """
        Parse semantic dependencies from spawn condition text.
        
        Examples:
        - "when the insight weaver completes" → depends on "insight_weaver"
        - "after historical_data_miner finishes" → depends on "historical_data_miner"
        
        Returns:
            List of agent IDs this agent depends on
        """
        dependencies = []
        
        # Common patterns for semantic dependencies
        # Match multi-word role names (e.g., "insight weaver", "historical data miner")
        patterns = [
            r"when\s+(?:the\s+)?([a-z\s_]+?)\s+(?:completes|finishes|done)",
            r"after\s+(?:the\s+)?([a-z\s_]+?)\s+(?:completes|finishes|done)",
            r"following\s+(?:the\s+)?([a-z\s_]+)",
            r"depends?\s+on\s+(?:the\s+)?([a-z\s_]+)",
        ]
        
        for pattern in patterns:
            matches = re.findall(pattern, spawn_condition, re.IGNORECASE)
            for match in matches:
                # Clean up match (strip whitespace, normalize)
                role_key = match.strip().lower().replace(" ", "_")
                
                # Try exact match first
                if role_key in agent_by_role:
                    dep_id = agent_by_role[role_key]
                    if dep_id not in dependencies:
                        dependencies.append(dep_id)
                        logger.debug(
                            f"[EXEC_PLANNER] Parsed semantic dependency: "
                            f"'{match}' → agent {dep_id}"
                        )
                else:
                    # Try partial matches (e.g., "insight_weaver" matches "insight weaver")
                    for role_name, agent_id in agent_by_role.items():
                        if role_key in role_name or role_name in role_key:
                            if agent_id not in dependencies:
                                dependencies.append(agent_id)
                                logger.debug(
                                    f"[EXEC_PLANNER] Parsed semantic dependency (partial match): "
                                    f"'{match}' → agent {agent_id} (role: {role_name})"
                                )
                                break
        
        return dependencies
    
    def _topological_sort(self, graph: Dict[str, List[str]]) -> List[str]:
        """
        Topological sort of dependency graph.
        
        Returns agents in execution order (dependencies first).
        """
        logger.debug(f"[EXEC_PLANNER] Topological sort input graph: {graph}")
        
        # Calculate in-degree for each agent
        # In-degree = how many dependencies this agent has (not how many depend on it)
        # graph[agent] = [dependencies] means this agent depends on those agents
        in_degree = {}
        for agent_id, dependencies in graph.items():
            # Count only dependencies that are in the graph (spawning)
            valid_deps = [dep for dep in dependencies if dep in graph]
            in_degree[agent_id] = len(valid_deps)
            if len(valid_deps) < len(dependencies):
                missing = set(dependencies) - set(valid_deps)
                logger.warning(
                    f"[EXEC_PLANNER] Agent {agent_id} depends on {missing}, "
                    f"but those agents are not in the graph (may not be spawning)"
                )
        
        logger.debug(f"[EXEC_PLANNER] Calculated in-degrees: {in_degree}")
        
        # Queue of agents with no dependencies
        queue = [agent for agent, degree in in_degree.items() if degree == 0]
        sorted_order = []
        
        logger.debug(f"[EXEC_PLANNER] Initial queue (agents with no dependencies): {queue}")
        
        while queue:
            agent = queue.pop(0)
            sorted_order.append(agent)
            
            # When we process an agent, reduce in-degree of agents that depend on it
            # Find all agents that have this agent in their dependency list
            for dependent, deps in graph.items():
                if agent in deps:
                    # This dependent agent depends on the current agent
                    # We've processed the dependency, so reduce the dependent's in-degree
                    in_degree[dependent] -= 1
                    if in_degree[dependent] == 0:
                        queue.append(dependent)
                        logger.debug(
                            f"[EXEC_PLANNER] Agent {dependent} now has no dependencies, "
                            f"added to queue"
                        )
        
        # Check for cycles
        if len(sorted_order) != len(graph):
            unprocessed = set(graph.keys()) - set(sorted_order)
            logger.error(
                f"[EXEC_PLANNER] Cycle detected! Graph: {graph}, "
                f"In-degrees: {in_degree}, "
                f"Sorted order: {sorted_order}, "
                f"Unprocessed agents: {unprocessed}"
            )
            raise ValueError(
                f"Dependency cycle detected in agent roster. "
                f"Unprocessed agents: {unprocessed}. "
                f"Graph: {graph}, In-degrees: {in_degree}"
            )
        
        logger.debug(f"[EXEC_PLANNER] Topological sort complete: {sorted_order}")
        return sorted_order


# Singleton instance
_agent_execution_planner: Optional['AgentExecutionPlanner'] = None


def get_agent_execution_planner() -> AgentExecutionPlanner:
    """Get singleton planner instance."""
    global _agent_execution_planner
    if _agent_execution_planner is None:
        _agent_execution_planner = AgentExecutionPlanner()
    return _agent_execution_planner

