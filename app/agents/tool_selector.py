"""
Tool Selector - Centralized tool selection system.

Intelligently selects tools for agents based on:
- agent_type: Type of agent (chat, orchestrator, widget_artifact_executor)
- operation: Operation being performed (artifact_generation, information_check)
- context: Additional context (artifact_type, project_type, user_intent)

Pattern: Mirrors agent_factory.py - centralized, declarative, extensible.
"""
from typing import List, Dict, Any, Optional
from agno.tools import Toolkit
import logging

from app.services.tool_initialization_service import ToolInitializationService

logger = logging.getLogger(__name__)


class ToolSelector:
    """
    Centralized tool selection system.
    
    Intelligently selects tools for agents based on:
    - agent_type: Type of agent (chat, orchestrator, widget_artifact_executor)
    - operation: Operation being performed (artifact_generation, information_check)
    - context: Additional context (artifact_type, project_type, user_intent)
    
    Pattern: Mirrors agent_factory.py - centralized, declarative, extensible.
    """
    
    # Tool Registry: Declarative mapping of tools to agent types/operations
    TOOL_REGISTRY: Dict[str, Dict[str, List[str]]] = {
        "orchestrator": {
            "default": [],  # Orchestrator doesn't use tools
        },
        "tool_executor": {
            "default": ["google_search", "gmail"],  # Tool executor handles all tool execution
            "tool_execution": ["google_search", "gmail"],  # Execute tools and post to A2A notes
        },
        "widget_artifact_executor": {
            "default": [],  # Artifact generators need search for facts
            "artifact_generation": [],  # Verify facts, get current data
        },
        "widget_agent": {
            "default": ["google_search"],  # Multi-agent teams need search for coordination
            "artifact_generation": ["google_search"],  # Verify facts, get current data
            "planning": ["google_search"],  # Research for planning
            "information_check": ["google_search"],  # Verify information
        },
        "chat": {
            "default": [],  # Chat agent doesn't need tools (for now)
        },
    }
    
    @staticmethod
    async def select_tools(
        agent_type: str,
        operation: Optional[str] = None,
        context: Optional[Dict[str, Any]] = None,
        user_id: Optional[str] = None
    ) -> List[Toolkit]:
        """
        Select tools for an agent based on type, operation, and context.
        
        Args:
            agent_type: Type of agent (chat, orchestrator, widget_artifact_executor, artifact_generator_*)
            operation: Operation being performed (artifact_generation, information_check)
            context: Additional context (artifact_type, project_type, user_intent)
            user_id: User ID for user-specific tools (required for gmail, calendar)
        
        Returns:
            List of Toolkit instances to pass to agent
        """
        context = context or {}
        
        # Normalize agent_type for registry lookup
        # Handle artifact_generator_* pattern (matches widget_artifact_executor registry)
        # Handle widget_agent_* pattern (matches widget_agent registry)
        registry_agent_type = agent_type
        if agent_type.startswith("artifact_generator_"):
            registry_agent_type = "widget_artifact_executor"
        elif agent_type.startswith("widget_agent_"):
            registry_agent_type = "widget_agent"
        
        # Get default tools for agent type
        agent_tools = ToolSelector.TOOL_REGISTRY.get(registry_agent_type, {}).get("default", [])
        
        # Add operation-specific tools (if any defined for this agent type and operation)
        if operation:
            operation_tools = ToolSelector.TOOL_REGISTRY.get(registry_agent_type, {}).get(operation, [])
            agent_tools.extend(operation_tools)
        
        # Deduplicate tool names (in case default and operation have same tools)
        agent_tools = list(dict.fromkeys(agent_tools))  # Preserves order while removing duplicates
        
        # Filter by context (e.g., only search tools for research-heavy artifacts)
        filtered_tools = ToolSelector._filter_tools_by_context(agent_tools, context)
        
        # Instantiate toolkits using initialization service
        toolkits = []
        for tool_name in filtered_tools:
            toolkit = await ToolInitializationService.initialize_toolkit(
                tool_name=tool_name,
                user_id=user_id,
                context=context
            )
            if toolkit:
                toolkits.append(toolkit)
        
        logger.info(
            f"[ToolSelector] Selected {len(toolkits)} tools for {agent_type}/{operation}: "
            f"{[t.name for t in toolkits]}"
        )
        
        return toolkits
    
    @staticmethod
    def _filter_tools_by_context(
        tool_names: List[str],
        context: Dict[str, Any]
    ) -> List[str]:
        """
        Filter tools based on context.
        
        Examples:
        - Only enable search for research-heavy artifact types (summary, research, analysis)
        - Disable tools for simple artifact types (tracker, timeline, checklist)
        """
        if not tool_names:
            return tool_names
        
        artifact_type = context.get("artifact_type")
        
        # If no artifact_type in context, return all tools (no filtering)
        if not artifact_type:
            return tool_names
        
        # Research-heavy artifacts need search
        research_artifacts = ["summary", "research", "analysis"]
        if artifact_type in research_artifacts:
            # Return all tools (research artifacts benefit from all tools)
            return tool_names
        
        # Simple artifacts don't need tools
        simple_artifacts = ["tracker", "timeline", "checklist"]
        if artifact_type in simple_artifacts:
            return []  # No tools for simple artifacts
        
        # Default: return all tools if no specific filtering matches
        return tool_names
    


# Singleton instance
_tool_selector: Optional[ToolSelector] = None

def get_tool_selector() -> ToolSelector:
    """Get singleton ToolSelector instance."""
    global _tool_selector
    if _tool_selector is None:
        _tool_selector = ToolSelector()
    return _tool_selector

