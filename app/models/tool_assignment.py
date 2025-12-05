"""
Tool Assignment Models

Defines immutable tool assignment plans for multi-agent widget execution.
"""

from pydantic import BaseModel, Field
from typing import Dict, Any, Optional


class ToolAssignmentPlan(BaseModel):
    """
    Immutable tool assignment plan for widget execution.
    
    Created by ToolAssignmentService, consumed by execution coordinators.
    Plan is immutable after creation (no state modification).
    
    Pattern: L:VI (Innovation), PT:5 (Centralized Abstraction)
    """
    agent_tool_map: Dict[str, str] = Field(
        default_factory=dict,
        description="Mapping of agent_id → tool_name"
    )
    tool_instances: Dict[str, Any] = Field(
        default_factory=dict,
        description="Mapping of agent_id → initialized tool_instance"
    )
    cached_results: Dict[str, Optional[Dict[str, Any]]] = Field(
        default_factory=dict,
        description="Mapping of agent_id → cached tool results (from A2A notes) or None"
    )
    
    def get_tool_for_agent(self, agent_id: str) -> Optional[Any]:
        """
        Get tool instance for a specific agent.
        
        Args:
            agent_id: Agent ID to get tool for
            
        Returns:
            Tool instance or None if agent has no tool
        """
        return self.tool_instances.get(agent_id)
    
    def get_cached_data_for_agent(self, agent_id: str) -> Optional[str]:
        """
        Get cached tool results for a specific agent (formatted for prompt injection).
        
        Pattern: PT:53 (A2A Note Formatting)
        
        Args:
            agent_id: Agent ID to get cached data for
            
        Returns:
            Formatted cached data string (ready for prompt injection) or None
        """
        cached_result = self.cached_results.get(agent_id)
        if cached_result is None:
            return None
        
        # Extract formatted string from cached_result dict
        # Format: {"formatted_context": "...", "raw_tool_data": {...}, ...}
        if isinstance(cached_result, dict):
            return cached_result.get("formatted_context")
        
        return None

