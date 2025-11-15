"""
Agent Execution Planner

Analyzes widget family's agent roster and generates execution plan with:
- Dependency graph (which agents depend on which)
- Spawn evaluation (which specialists to spawn)
- Execution order (dependency-sorted sequence)
"""

import logging
import re
import threading
import json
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
        user_id: str,
        conversation_id: Optional[str] = None  # NEW: For email context check (Phase 2)
    ) -> AgentExecutionPlan:
        """
        Generate execution plan for widget family with executionType routing.
        
        Routes to tool-based execution if executionType == "tool_based",
        otherwise uses standard execution path.
        
        Args:
            widget_config: Widget configuration (includes agent roster)
            existing_artifacts: Existing artifacts (for spawn condition eval)
            project_id: Project ID
            user_id: User ID
            conversation_id: Optional conversation ID for email context check (Phase 2)
        
        Returns:
            AgentExecutionPlan with dependency-sorted steps
        """
        try:
            # 🔍 DEBUG: Raw widget_config dump at entry
            logger.debug(f"[EXEC_PLANNER] RAW widget_config: {json.dumps({
                'familyIdentity': widget_config.get('familyIdentity'),
                'agentRoster': widget_config.get('agentRoster'),
                'widget_id': widget_config.get('_id') or widget_config.get('widget_id')
            }, indent=2)}")
            
            # Get conversation_id from widget_config if not provided (injected by widget_executor)
            if not conversation_id:
                conversation_id = widget_config.get("conversation_id")
            
            family_identity = widget_config.get("familyIdentity", {})
            execution_type = family_identity.get("executionType", "standard")
            
            # Route based on executionType
            if execution_type == "tool_based":
                return await self._plan_tool_based_execution(
                    widget_config=widget_config,
                    existing_artifacts=existing_artifacts,
                    project_id=project_id,
                    user_id=user_id,
                    conversation_id=conversation_id  # NEW: Pass conversation_id
                )
            else:
                # Standard execution path (existing logic)
                return await self._plan_standard_execution(
                    widget_config=widget_config,
                    existing_artifacts=existing_artifacts,
                    project_id=project_id,
                    user_id=user_id,
                    conversation_id=conversation_id  # NEW: Pass conversation_id
                )
        
        except Exception as e:
            logger.error(f"[EXEC_PLANNER] Planning failed: {e}", exc_info=True)
            raise
    
    async def _plan_standard_execution(
        self,
        widget_config: Dict[str, Any],
        existing_artifacts: List[Dict[str, Any]],
        project_id: str,
        user_id: str,
        conversation_id: Optional[str] = None  # NEW: For email context check (Phase 2)
    ) -> AgentExecutionPlan:
        """
        Standard execution planning (existing logic).
        """
        try:
            family_identity = widget_config.get("familyIdentity", {})
            agent_roster = widget_config.get("agentRoster", [])
            widget_id = widget_config.get("_id") or widget_config.get("widget_id")
            
            family_name = family_identity.get("familyName", "Unknown Family")
            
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
            
            # ====================================================================
            # EMAIL FETCHER DEPENDENCY: Add email fetcher as first dependency (Phase 2)
            # ====================================================================
            # Check if email context exists - if yes, add email fetcher as FIRST dependency
            # Pattern: Pattern 6 (Toolkit Usage) - use email context storage
            if conversation_id:
                try:
                    from app.services.email_context_storage import get_email_context_storage
                    storage = get_email_context_storage()
                    
                    if storage.has_email_context(user_id=user_id, conversation_id=conversation_id):
                        logger.info(
                            f"[EXEC_PLANNER] ✅ Email context exists - "
                            f"adding email_fetcher as first dependency for all artifact agents"
                        )
                        
                        # Email fetcher ID (virtual agent - already executed)
                        email_fetcher_id = "email_fetcher"
                        
                        # Add email fetcher as FIRST dependency for all artifact generation agents
                        # Artifact generation agents are those with artifactType defined
                        for agent_id, deps in dependency_graph.items():
                            agent = next((a for a in agent_roster if a.get("agentId") == agent_id), None)
                            if agent and agent.get("artifactType"):
                                # This is an artifact generation agent - add email fetcher as first dependency
                                if email_fetcher_id not in deps:
                                    dependency_graph[agent_id] = [email_fetcher_id] + deps
                                    logger.debug(
                                        f"[EXEC_PLANNER] Added email_fetcher dependency to "
                                        f"artifact agent {agent_id} ({agent.get('roleName')})"
                                    )
                    else:
                        logger.debug(f"[EXEC_PLANNER] No email context found - skipping email fetcher dependency")
                        
                except Exception as e:
                    logger.warning(
                        f"[EXEC_PLANNER] Failed to check email context: {e} - "
                        f"continuing without email fetcher dependency",
                        exc_info=True
                    )
                    # Continue without email fetcher dependency - graceful failure
            
            # Step 3: Topological sort (execution order)
            execution_order = self._topological_sort(dependency_graph)
            
            # Step 4: Assign existing artifacts to agents (CRITICAL: Always UPDATE if artifact exists)
            # 🔴 CRITICAL FIX (TASK 0.1): Log type of existing_artifacts when received
            logger.debug(
                f"[EXEC_PLANNER] Received existing_artifacts: "
                f"type={type(existing_artifacts).__name__}, "
                f"length={len(existing_artifacts) if isinstance(existing_artifacts, (list, dict)) else 'N/A'}"
            )
            
            # 🔴 CRITICAL FIX (TASK 0.1): Validate existing_artifacts is a list
            if not isinstance(existing_artifacts, list):
                logger.error(
                    f"[EXEC_PLANNER] CRITICAL: existing_artifacts is not a list, "
                    f"got {type(existing_artifacts).__name__}. "
                    f"Type details: {type(existing_artifacts)}, "
                    f"Value preview: {str(existing_artifacts)[:200]}"
                )
                # Convert dict to list if it's a dict (common case)
                if isinstance(existing_artifacts, dict):
                    # If it's a dict with "data" key, extract the list
                    if "data" in existing_artifacts and isinstance(existing_artifacts["data"], list):
                        logger.warning(
                            f"[EXEC_PLANNER] Found dict with 'data' key containing list. Extracting list."
                        )
                        existing_artifacts = existing_artifacts["data"]
                    else:
                        logger.error(
                            f"[EXEC_PLANNER] Cannot convert dict to list. Dict keys: {list(existing_artifacts.keys())}. "
                            f"Using empty list."
                        )
                        existing_artifacts = []
                else:
                    logger.error(
                        f"[EXEC_PLANNER] Unknown type for existing_artifacts: {type(existing_artifacts)}. Using empty list."
                    )
                    existing_artifacts = []
            
            artifact_assignments = self._assign_existing_artifacts(
                agent_roster=agent_roster,
                existing_artifacts=existing_artifacts,
                spawn_decisions=spawn_decisions,
                widget_config=widget_config
            )
            
            # Step 5: Generate execution steps
            steps = []
            for order_idx, agent_id in enumerate(execution_order):
                agent = next(a for a in agent_roster if a.get("agentId") == agent_id)
                
                # Get artifact assignment for this agent
                artifact_assignment = artifact_assignments.get(agent_id, {})
                assigned_artifact_id = artifact_assignment.get("artifact_id")
                artifact_type = artifact_assignment.get("artifact_type") or agent.get("artifactType")
                
                step = AgentExecutionStep(
                    agent_id=agent_id,
                    role_name=agent.get("roleName"),
                    spawn_condition=agent.get("spawnCondition"),
                    should_spawn=spawn_decisions[agent_id],
                    dependencies=dependency_graph.get(agent_id, []),
                    input_from=dependency_graph.get(agent_id, [None])[0] if dependency_graph.get(agent_id) else None,
                    output_key=f"{agent_id}_output",
                    assigned_artifact_id=assigned_artifact_id,  # NEW: Assigned existing artifact ID
                    artifact_type=artifact_type,  # NEW: Artifact type this agent will generate/update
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
            
            # 🔍 DEBUG: Raw execution_plan dump after planning
            logger.debug(f"[EXEC_PLANNER] RAW execution_plan: {json.dumps([{
                'agent_id': step.agent_id,
                'role_name': step.role_name,
                'artifact_type': getattr(step, 'artifact_type', None),
                'dependencies': getattr(step, 'dependencies', [])
            } for step in plan.steps], indent=2)}")
            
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
    
    def _resolve_artifact_name_to_id(
        self,
        existing_artifacts: List[Dict[str, Any]],
        artifact_name: Optional[str],
        artifact_type: Optional[str] = None
    ) -> Optional[str]:
        """
        Resolve artifact name to ID programmatically (like widget name resolution).
        
        CRITICAL: Never rely on LLM output IDs. Always resolve programmatically.
        
        Matching logic:
        1. Normalize artifact name (strip, lowercase, remove quotes)
        2. Match by title/name field (exact match, case-insensitive)
        3. Filter by artifact_type if provided (secondary filter)
        4. Return most recent artifact ID if multiple matches
        
        Args:
            existing_artifacts: List of artifact dicts
            artifact_name: Artifact name/title to match
            artifact_type: Optional artifact type filter
        
        Returns:
            Artifact ID (_id) or None if not found
        """
        if not artifact_name or not existing_artifacts:
            return None
        
        try:
            # Normalize input: strip whitespace, remove quotes, lowercase
            artifact_name_normalized = artifact_name.strip().strip('"').strip("'").lower()
            
            # Filter by type if provided
            candidates = existing_artifacts
            if artifact_type:
                candidates = [
                    a for a in existing_artifacts
                    if isinstance(a, dict) and (a.get("type") or a.get("artifactType")) == artifact_type
                ]
            
            # Search for matching artifact by title/name
            matches = []
            for artifact in candidates:
                if not isinstance(artifact, dict):
                    continue
                
                # Try multiple title fields (matches Convex schema)
                artifact_title = (
                    artifact.get("title") or 
                    artifact.get("name") or 
                    artifact.get("data", {}).get("title") or
                    ""
                ).strip()
                
                artifact_title_normalized = artifact_title.lower()
                
                # Exact match (case-insensitive, whitespace-normalized)
                if artifact_name_normalized == artifact_title_normalized:
                    artifact_id = artifact.get("_id") or artifact.get("artifact_id")
                    updated_at = artifact.get("updatedAt") or artifact.get("createdAt") or 0
                    if artifact_id:
                        matches.append((artifact_id, updated_at))
            
            # Return most recent match (highest updatedAt)
            if matches:
                matches.sort(key=lambda x: x[1], reverse=True)
                artifact_id = matches[0][0]
                logger.info(
                    f"[EXEC_PLANNER] ✅ Resolved artifact name '{artifact_name}' "
                    f"(normalized: '{artifact_name_normalized}') to ID '{artifact_id}' programmatically"
                )
                return artifact_id
            
            # Log available artifacts for debugging
            available_titles = [
                (a.get("title") or a.get("name") or "Unnamed").strip()
                for a in candidates[:10] if isinstance(a, dict)  # Limit to first 10
            ]
            logger.warning(
                f"[EXEC_PLANNER] Artifact name '{artifact_name}' (normalized: '{artifact_name_normalized}') "
                f"not found. Available artifacts: {available_titles}"
            )
            return None
            
        except Exception as e:
            logger.error(
                f"[EXEC_PLANNER] Error resolving artifact name '{artifact_name}': {e}",
                exc_info=True
            )
            return None
    
    def _assign_existing_artifacts(
        self,
        agent_roster: List[Dict[str, Any]],
        existing_artifacts: List[Dict[str, Any]],
        spawn_decisions: Dict[str, bool],
        widget_config: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Dict[str, str]]:
        """
        Assign existing artifacts to agents during planning.
        
        CRITICAL: Always assign programmatically using name-based matching FIRST.
        Never rely on LLM output IDs.
        
        Matching priority:
        1. Name-based resolution (if agent has artifactName/artifactTitle)
        2. Type-based matching (if name not available)
        3. Most recent artifact of matching type
        
        Args:
            agent_roster: Agent roster from widget config
            existing_artifacts: Existing artifacts in project
            spawn_decisions: Which agents will spawn
        
        Returns:
            Dict mapping agent_id → {"artifact_id": "...", "artifact_type": "..."}
        """
        assignments = {}
        
        # Build artifact lookup by type (most recent first) - for fallback
        artifacts_by_type: Dict[str, List[Dict[str, Any]]] = {}
        artifacts_without_type = []
        for artifact in existing_artifacts:
            if not isinstance(artifact, dict):
                logger.debug(
                    f"[EXEC_PLANNER] Skipping non-dict artifact item: type={type(artifact).__name__}"
                )
                continue
            # 🔴 CRITICAL FIX (TASK 0.3): Check multiple possible field names for artifact type
            # Convex schema uses "type" field, but check all possible variations
            artifact_type = (
                artifact.get("type") or 
                artifact.get("artifactType") or 
                artifact.get("artifact_type") or
                artifact.get("data_model", {}).get("layout") or
                artifact.get("dataModel", {}).get("layout")
            )
            if artifact_type:
                if artifact_type not in artifacts_by_type:
                    artifacts_by_type[artifact_type] = []
                artifacts_by_type[artifact_type].append(artifact)
            else:
                # 🔴 CRITICAL FIX (TASK 0.3): Log full artifact structure when type extraction fails
                artifacts_without_type.append(artifact)
                logger.warning(
                    f"[EXEC_PLANNER] Artifact type extraction failed. "
                    f"Artifact keys: {list(artifact.keys())[:20]}, "
                    f"Artifact preview: {str(artifact)[:200]}"
                )
        
        # Log summary of artifacts without type
        if artifacts_without_type:
            logger.error(
                f"[EXEC_PLANNER] CRITICAL: {len(artifacts_without_type)} artifacts have no type field. "
                f"This will cause '0 types found' error. "
                f"Sample artifact keys: {list(artifacts_without_type[0].keys())[:10] if artifacts_without_type else 'N/A'}"
            )
        
        # Sort each type's artifacts by updatedAt (most recent first)
        for artifact_type in artifacts_by_type:
            artifacts_by_type[artifact_type].sort(
                key=lambda a: a.get("updatedAt") or a.get("createdAt") or 0,
                reverse=True
            )
        
        logger.info(
            f"[EXEC_PLANNER] Assigning artifacts: "
            f"{len(existing_artifacts)} existing artifacts, "
            f"{len(artifacts_by_type)} types found"
        )
        
        # Assign artifacts to agents
        for agent in agent_roster:
            agent_id = agent.get("agentId")
            
            # Skip agents that won't spawn
            if not spawn_decisions.get(agent_id):
                continue
            
            # Get artifact type from agent config
            artifact_type = agent.get("artifactType") or agent.get("artifact_type")
            if not artifact_type:
                artifact_type = agent.get("widget_config", {}).get("defaultArtifactType")
            
            # NEW: Use intelligent default based on widget type
            if not artifact_type:
                if widget_config:
                    widget_type = widget_config.get("widget_type") or widget_config.get("widgetType")
                    if widget_type:
                        from app.agents.widget_agents.widget_operation_helpers import get_default_artifact_type
                        artifact_type = get_default_artifact_type(widget_type)
                        logger.info(
                            f"[EXEC_PLANNER] Assigned intelligent artifact type '{artifact_type}' "
                            f"to agent {agent_id} based on widget type '{widget_type}'"
                        )
            
            # Final fallback (should be rare)
            if not artifact_type:
                artifact_type = "structured_list"
                logger.warning(
                    f"[EXEC_PLANNER] No artifact type found for agent {agent_id}, "
                    f"using fallback 'structured_list'"
                )
            
            # Get artifact name from agent config (NEW: name-based matching)
            artifact_name = agent.get("artifactName") or agent.get("artifactTitle")
            
            artifact_id = None
            
            # PRIORITY 1: Name-based resolution (if name provided)
            if artifact_name:
                artifact_id = self._resolve_artifact_name_to_id(
                    existing_artifacts=existing_artifacts,
                    artifact_name=artifact_name,
                    artifact_type=artifact_type  # Use type as filter
                )
                if artifact_id:
                    logger.info(
                        f"[EXEC_PLANNER] ✅ Assigned artifact '{artifact_name}' "
                        f"({artifact_type}) to agent {agent_id} via name-based matching"
                    )
            
            # PRIORITY 2: Type-based matching (fallback if name not found)
            if not artifact_id and artifact_type:
                matching_artifacts = artifacts_by_type.get(artifact_type, [])
                if matching_artifacts:
                    # Assign most recent artifact of this type
                    assigned_artifact = matching_artifacts[0]
                    artifact_id = assigned_artifact.get("_id") or assigned_artifact.get("artifact_id")
                    
                    if artifact_id:
                        logger.info(
                            f"[EXEC_PLANNER] ✅ Assigned existing artifact {artifact_id} "
                            f"({artifact_type}) to agent {agent_id} via type-based matching"
                        )
            
            # Record assignment (even if None - agent will CREATE)
            assignments[agent_id] = {
                "artifact_id": artifact_id,
                "artifact_type": artifact_type or "structured_list"  # Default fallback
            }
            
            if not artifact_id:
                logger.info(
                    f"[EXEC_PLANNER] No existing {artifact_type} artifact found, "
                    f"agent {agent_id} will CREATE new artifact"
                )
        
        # Validation: Ensure all agents have assignments
        for agent in agent_roster:
            agent_id = agent.get("agentId")
            if spawn_decisions.get(agent_id) and agent_id not in assignments:
                logger.warning(
                    f"[EXEC_PLANNER] Agent {agent_id} spawned but has no artifact assignment"
                )
                # Create default assignment
                artifact_type = agent.get("artifactType") or "structured_list"
                assignments[agent_id] = {
                    "artifact_id": None,
                    "artifact_type": artifact_type
                }
        
        return assignments
    
    async def _plan_tool_based_execution(
        self,
        widget_config: Dict[str, Any],
        existing_artifacts: List[Dict[str, Any]],
        project_id: str,
        user_id: str,
        conversation_id: Optional[str] = None  # NEW: For email context check (Phase 2)
    ) -> AgentExecutionPlan:
        """
        Plan tool-based execution: tools from agent roster, tool-first prompts.
        
        Pattern 24: Tool-Based Agent Team
        """
        family_identity = widget_config.get("familyIdentity", {})
        agent_roster = widget_config.get("agentRoster", [])
        widget_id = widget_config.get("_id") or widget_config.get("widget_id")
        family_name = family_identity.get("familyName", "Unknown Family")
        
        if not agent_roster:
            raise ValueError(f"No agent roster found for widget {widget_id}")
        
        # Step 1: Evaluate spawn conditions (same as standard)
        spawn_decisions = await self._evaluate_spawn_conditions(
            agent_roster=agent_roster,
            existing_artifacts=existing_artifacts,
            widget_config=widget_config
        )
        
        # Step 2: Build dependency graph (same as standard)
        dependency_graph = self._build_dependency_graph(
            agent_roster=agent_roster,
            spawn_decisions=spawn_decisions
        )
        
        # ====================================================================
        # EMAIL FETCHER DEPENDENCY: Add email fetcher as first dependency (Phase 2)
        # ====================================================================
        # Check if email context exists - if yes, add email fetcher as FIRST dependency
        # Pattern: Pattern 6 (Toolkit Usage) - use email context storage
        if conversation_id:
            try:
                from app.services.email_context_storage import get_email_context_storage
                storage = get_email_context_storage()
                
                if storage.has_email_context(user_id=user_id, conversation_id=conversation_id):
                    logger.info(
                        f"[EXEC_PLANNER] ✅ Email context exists (tool-based) - "
                        f"adding email_fetcher as first dependency for all artifact agents"
                    )
                    
                    # Email fetcher ID (virtual agent - already executed)
                    email_fetcher_id = "email_fetcher"
                    
                    # Add email fetcher as FIRST dependency for all artifact generation agents
                    # Artifact generation agents are those with artifactType defined
                    for agent_id, deps in dependency_graph.items():
                        agent = next((a for a in agent_roster if a.get("agentId") == agent_id), None)
                        if agent and agent.get("artifactType"):
                            # This is an artifact generation agent - add email fetcher as first dependency
                            if email_fetcher_id not in deps:
                                dependency_graph[agent_id] = [email_fetcher_id] + deps
                                logger.debug(
                                    f"[EXEC_PLANNER] Added email_fetcher dependency to "
                                    f"artifact agent {agent_id} ({agent.get('roleName')})"
                                )
                else:
                    logger.debug(f"[EXEC_PLANNER] No email context found (tool-based) - skipping email fetcher dependency")
                    
            except Exception as e:
                logger.warning(
                    f"[EXEC_PLANNER] Failed to check email context (tool-based): {e} - "
                    f"continuing without email fetcher dependency",
                    exc_info=True
                )
                # Continue without email fetcher dependency - graceful failure
        
        # Step 3: Topological sort (same as standard)
        execution_order = self._topological_sort(dependency_graph)
        
        # Step 4: Assign existing artifacts (same as standard)
        if not isinstance(existing_artifacts, list):
            if isinstance(existing_artifacts, dict) and "data" in existing_artifacts:
                existing_artifacts = existing_artifacts["data"]
            else:
                existing_artifacts = []
        
        artifact_assignments = self._assign_existing_artifacts(
            agent_roster=agent_roster,
            existing_artifacts=existing_artifacts,
            spawn_decisions=spawn_decisions,
            widget_config=widget_config
        )
        
        # Step 5: Generate execution steps
        steps = []
        for order_idx, agent_id in enumerate(execution_order):
            agent = next(a for a in agent_roster if a.get("agentId") == agent_id)
            
            # Get artifact assignment
            artifact_assignment = artifact_assignments.get(agent_id, {})
            assigned_artifact_id = artifact_assignment.get("artifact_id")
            artifact_type = artifact_assignment.get("artifact_type") or agent.get("artifactType")
            
            step = AgentExecutionStep(
                agent_id=agent_id,
                role_name=agent.get("roleName"),
                spawn_condition=agent.get("spawnCondition"),
                should_spawn=spawn_decisions[agent_id],
                dependencies=dependency_graph.get(agent_id, []),
                input_from=dependency_graph.get(agent_id, [None])[0] if dependency_graph.get(agent_id) else None,
                output_key=f"{agent_id}_output",
                assigned_artifact_id=assigned_artifact_id,
                artifact_type=artifact_type,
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
        
        logger.debug(f"[EXEC_PLANNER] Tool-based execution plan: {len(spawned_steps)} agents")
        return plan


# Singleton instance
_agent_execution_planner: Optional['AgentExecutionPlanner'] = None
_planner_lock = threading.Lock()


def get_agent_execution_planner() -> AgentExecutionPlanner:
    """Get singleton planner instance (thread-safe)."""
    global _agent_execution_planner
    if _agent_execution_planner is None:
        with _planner_lock:
            if _agent_execution_planner is None:
                _agent_execution_planner = AgentExecutionPlanner()
    return _agent_execution_planner

