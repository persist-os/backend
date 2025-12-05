"""
Tool Assignment Service - Centralized tool assignment, initialization, and cache checking.

Pattern: L:VI (Innovation Principle), PT:5 (Centralized Abstraction), PT:58 (Agent-Level Tool Assignment)

This service provides single source of truth for tool assignment logic:
- Resolves agent→tool mappings (roster extraction OR fallback)
- Initializes tools (with error handling)
- Checks cache (A2A notes lookup)
- Returns immutable ToolAssignmentPlan
"""

import logging
from typing import Dict, Any, Optional, List
from app.services.tool_initialization_service import initialize_tool
from app.models.tool_assignment import ToolAssignmentPlan

logger = logging.getLogger(__name__)


class ToolAssignmentService:
    """
    Centralized service for tool assignment and initialization.
    
    Provides single source of truth for tool logic:
    - Assignment (roster extraction OR fallback)
    - Initialization (with error handling)
    - Cache checking (A2A notes lookup)
    
    Singleton pattern - global instance.
    """
    
    def __init__(self):
        """Initialize service."""
        pass
    
    async def create_assignment_plan(
        self,
        widget_config: Dict[str, Any],
        agent_roster: List[Dict[str, Any]],
        user_id: str,
        conversation_id: str
    ) -> ToolAssignmentPlan:
        """
        Create immutable tool assignment plan.
        
        Handles:
        1. Assignment (roster extraction OR fallback)
        2. Initialization (with error handling)
        3. Cache checking (A2A notes) - Phase 2
        
        Pattern: PT:58 (Agent-Level Tool Assignment), PT:5 (Centralized Abstraction)
        
        Args:
            widget_config: Widget configuration (contains assignedTool)
            agent_roster: List of agent configs from widget roster
            user_id: User ID for tool initialization
            conversation_id: Conversation ID for cache checking
            
        Returns:
            Immutable ToolAssignmentPlan (no state modification after creation)
        """
        # 1. Resolve agent→tool mappings
        agent_tool_map = self._resolve_tool_assignments(widget_config, agent_roster)
        
        # 2. Initialize tools (with error handling)
        tool_instances = await self._initialize_tools(agent_tool_map, user_id)
        
        # 3. Check cache (A2A notes lookup)
        cached_results = await self._check_cached_results(tool_instances, conversation_id)
        
        # 4. Build immutable plan
        return ToolAssignmentPlan(
            agent_tool_map=agent_tool_map,
            tool_instances=tool_instances,
            cached_results=cached_results
        )
    
    def _resolve_tool_assignments(
        self,
        widget_config: Dict[str, Any],
        agent_roster: List[Dict[str, Any]]
    ) -> Dict[str, str]:
        """
        Resolve agent→tool mappings from roster OR fallback to family-level tool.
        
        Pattern: PT:58 (Agent-Level Tool Assignment)
        
        Process:
        1. Extract agent-level tools from roster (toolName field)
        2. If no agent-level tools, fallback to family-level assignedTool
        
        Args:
            widget_config: Widget configuration (contains assignedTool)
            agent_roster: List of agent configs from widget roster
            
        Returns:
            Mapping of agent_id → tool_name (empty dict if no tools)
        """
        agent_tool_map: Dict[str, str] = {}
        
        if agent_roster:
            # Extract agent-level tools from roster
            for agent in agent_roster:
                agent_id = agent.get("agentId")
                tool_name = agent.get("toolName")  # Agent-level tool override
                
                if agent_id and tool_name:
                    agent_tool_map[agent_id] = tool_name
                    logger.info(
                        f"[ToolAssignment] Agent {agent_id} has agent-level tool: {tool_name}"
                    )
        
        # Fallback to family-level tool if no agent-level tools
        if not agent_tool_map:
            assigned_tool = widget_config.get("assignedTool") or widget_config.get("assigned_tool")
            if assigned_tool and agent_roster:
                # Assign family tool to all agents in roster
                for agent in agent_roster:
                    agent_id = agent.get("agentId")
                    if agent_id:
                        agent_tool_map[agent_id] = assigned_tool
                logger.info(
                    f"[ToolAssignment] Fallback: Using family-level tool '{assigned_tool}' "
                    f"for all {len(agent_tool_map)} agents"
                )
        
        return agent_tool_map
    
    async def _initialize_tools(
        self,
        agent_tool_map: Dict[str, str],
        user_id: str
    ) -> Dict[str, Any]:
        """
        Initialize tools for each agent.
        
        Pattern: PT:5 (Centralized Abstraction)
        
        Process:
        1. Iterate through agent_tool_map
        2. Call initialize_tool() for each agent
        3. Handle errors gracefully (continue without tool for failed agents)
        
        Args:
            agent_tool_map: Mapping of agent_id → tool_name
            user_id: User ID for tool initialization
            
        Returns:
            Mapping of agent_id → tool_instance (may be empty for some agents)
        """
        tool_instances: Dict[str, Any] = {}
        
        if agent_tool_map:
            for agent_id, tool_name in agent_tool_map.items():
                try:
                    tool_instance = await initialize_tool(tool_name, user_id)
                    if tool_instance:
                        tool_instances[agent_id] = tool_instance
                        logger.info(
                            f"[ToolAssignment] ✅ Initialized tool '{tool_name}' for agent {agent_id}"
                        )
                    else:
                        logger.warning(
                            f"[ToolAssignment] ❌ Failed to initialize tool '{tool_name}' "
                            f"for agent {agent_id} (returned None)"
                        )
                except Exception as e:
                    logger.error(
                        f"[ToolAssignment] ❌ Tool initialization failed for agent {agent_id}: "
                        f"tool={tool_name}, error={e}",
                        exc_info=True
                    )
                    # Continue without tool for this agent (graceful degradation)
        
        return tool_instances
    
    async def _check_cached_results(
        self,
        tool_instances: Dict[str, Any],
        conversation_id: str,
        limit: int = 10
    ) -> Dict[str, Optional[Dict[str, Any]]]:
        """
        Check A2A notes for existing tool results for each agent.
        
        Pattern: PT:59 (Tool Coordination), PT:53 (A2A Note Formatting)
        
        Process:
        1. Query A2A notes for conversation
        2. For each agent, extract tool_name from tool_instance
        3. Find matching A2A note with tool results
        4. Format and store cached data
        
        Args:
            tool_instances: Mapping of agent_id → tool_instance
            conversation_id: Conversation ID to filter A2A notes
            limit: Maximum number of A2A notes to check
            
        Returns:
            Mapping of agent_id → cached_data dict (with formatted_context) or None
        """
        cached_results: Dict[str, Optional[Dict[str, Any]]] = {}
        
        if not tool_instances or not conversation_id:
            # No tools or no conversation - all agents have no cache
            return {}
        
        try:
            from app.convex_toolkit.api.a2a_notes_convex import get_latest_a2a_notes
            
            # Query A2A notes for this conversation (once)
            a2a_response = await get_latest_a2a_notes(
                conversation_id=conversation_id,
                limit=limit
            )
            
            if not a2a_response.success or not a2a_response.data:
                # No A2A notes - all agents have no cache
                return {agent_id: None for agent_id in tool_instances.keys()}
            
            notes = a2a_response.data if isinstance(a2a_response.data, list) else []
            
            # For each agent, check if their tool has cached results
            for agent_id, tool_instance in tool_instances.items():
                # Extract tool_name from tool_instance
                tool_name = type(tool_instance).__name__
                
                # Find A2A note with tool results matching this tool_name
                cached_data = None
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
                        cached_data = {
                            "raw_tool_data": raw_tool_data,
                            "agent_id": note.get("agentId", "unknown"),
                            "tool_calls": matching_calls,
                            "content": raw_tool_data.get("content", "")
                        }
                        # Format cached data for prompt injection
                        formatted_context = self._format_cached_results(cached_data)
                        cached_data["formatted_context"] = formatted_context
                        break
                
                cached_results[agent_id] = cached_data
            
            return cached_results
            
        except Exception as e:
            logger.warning(
                f"[ToolAssignment] Failed to check cached results: {e}",
                exc_info=True
            )
            # On error, all agents have no cache (graceful degradation)
            return {agent_id: None for agent_id in tool_instances.keys()}
    
    def _format_cached_results(self, tool_results: Dict[str, Any]) -> str:
        """
        Format cached tool results for agent context.
        
        Pattern: PT:53 (A2A Note Formatting for Tool Data)
        
        Prominently displays raw_tool_data.content with visual markers.
        Tells agent to use cached data, not call tools.
        
        Args:
            tool_results: Dictionary with raw_tool_data, tool_calls, content
            
        Returns:
            Formatted string for agent prompt injection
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


# Global singleton instance
_tool_assignment_service_instance: Optional[ToolAssignmentService] = None


def get_tool_assignment_service() -> ToolAssignmentService:
    """
    Get global tool assignment service instance (singleton).
    
    Returns:
        ToolAssignmentService instance
    """
    global _tool_assignment_service_instance
    if _tool_assignment_service_instance is None:
        _tool_assignment_service_instance = ToolAssignmentService()
    return _tool_assignment_service_instance


# Convenience function
async def create_tool_assignment_plan(
    widget_config: Dict[str, Any],
    agent_roster: List[Dict[str, Any]],
    user_id: str,
    conversation_id: str
) -> ToolAssignmentPlan:
    """
    Create tool assignment plan.
    
    Convenience function that uses the global tool assignment service.
    
    Args:
        widget_config: Widget configuration (contains assignedTool)
        agent_roster: List of agent configs from widget roster
        user_id: User ID for tool initialization
        conversation_id: Conversation ID for cache checking
        
    Returns:
        Immutable ToolAssignmentPlan
    """
    service = get_tool_assignment_service()
    return await service.create_assignment_plan(
        widget_config=widget_config,
        agent_roster=agent_roster,
        user_id=user_id,
        conversation_id=conversation_id
    )

