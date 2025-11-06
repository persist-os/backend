"""
Agent Execution Planner

Analyzes widget family's agent roster and generates execution plan with:
- Dependency graph (which agents depend on which)
- Spawn evaluation (which specialists to spawn)
- Execution order (dependency-sorted sequence)
"""

import logging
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
        
        Returns:
            Dict mapping agent_id → [dependency_agent_ids]
        """
        graph = {}
        
        # Get always-spawning (core) agents
        core_agents = [
            a.get("agentId")
            for a in agent_roster
            if spawn_decisions.get(a.get("agentId")) and "always" in a.get("spawnCondition", "").lower()
        ]
        
        for agent in agent_roster:
            agent_id = agent.get("agentId")
            
            # Skip agents that won't spawn
            if not spawn_decisions.get(agent_id):
                continue
            
            spawn_condition = agent.get("spawnCondition", "").lower()
            
            # Implicit dependency: specialists depend on core agents
            if "always" not in spawn_condition and core_agents:
                # Specialist depends on first core agent
                graph[agent_id] = [core_agents[0]]
            else:
                # Core agent has no dependencies
                graph[agent_id] = []
        
        return graph
    
    def _topological_sort(self, graph: Dict[str, List[str]]) -> List[str]:
        """
        Topological sort of dependency graph.
        
        Returns agents in execution order (dependencies first).
        """
        # Calculate in-degree for each agent
        in_degree = {agent: 0 for agent in graph}
        for dependencies in graph.values():
            for dep in dependencies:
                if dep in in_degree:
                    in_degree[dep] += 1
        
        # Queue of agents with no dependencies
        queue = [agent for agent, degree in in_degree.items() if degree == 0]
        sorted_order = []
        
        while queue:
            agent = queue.pop(0)
            sorted_order.append(agent)
            
            # Reduce in-degree for dependent agents
            for dependent, deps in graph.items():
                if agent in deps:
                    in_degree[dependent] -= 1
                    if in_degree[dependent] == 0:
                        queue.append(dependent)
        
        # Check for cycles
        if len(sorted_order) != len(graph):
            raise ValueError("Dependency cycle detected in agent roster")
        
        return sorted_order


# Singleton instance
_agent_execution_planner: Optional['AgentExecutionPlanner'] = None


def get_agent_execution_planner() -> AgentExecutionPlanner:
    """Get singleton planner instance."""
    global _agent_execution_planner
    if _agent_execution_planner is None:
        _agent_execution_planner = AgentExecutionPlanner()
    return _agent_execution_planner

