"""
Prompt Formatters Service

Reusable formatters for converting data into prompt-ready text.

Extracted from artifact_executor_v2.py to eliminate duplication and provide
consistent formatting across all widget operations.

Pattern:
- Pure functions (no side effects)
- Defensive (handles None, empty lists gracefully)
- Consistent output format
- Easily testable
"""

import json
from typing import Dict, Any, List, Optional


class PromptFormatters:
    """
    Static utility class for formatting data into prompt text.
    
    All methods are @staticmethod for easy reuse without instantiation.
    """
    
    @staticmethod
    def format_family_identity(
        family_identity: Optional[Dict[str, Any]],
        agent_roster: Optional[List[Dict[str, Any]]] = None
    ) -> str:
        """
        Format family identity and agent roster for context.
        
        Args:
            family_identity: Widget family identity dict (familyName, mission, etc.)
            agent_roster: List of agent role definitions
            
        Returns:
            Formatted family identity string
        """
        if not family_identity:
            # Fallback for widgets without family identity (backward compatibility)
            return "WIDGET IDENTITY:\n- Legacy widget (no family identity)"
        
        lines = ["FAMILY IDENTITY:"]
        lines.append(f"- Family Name: {family_identity.get('familyName', 'Unknown')}")
        lines.append(f"- Mission: {family_identity.get('mission', 'No mission defined')}")
        lines.append(f"- Collaboration Style: {family_identity.get('collaborationStyle', 'No style defined')}")
        lines.append(f"- Quality Standard: {family_identity.get('qualityStandard', 'No standard defined')}")
        
        if agent_roster:
            lines.append("\nAGENT ROSTER (You can spawn these agents as needed):")
            for agent in agent_roster:
                lines.append(f"\n  {agent.get('roleName', 'Unknown Role')}:")
                lines.append(f"  - Personality: {agent.get('personality', 'N/A')}")
                lines.append(f"  - Responsibilities: {', '.join(agent.get('responsibilities', []))}")
                lines.append(f"  - Spawn Condition: {agent.get('spawnCondition', 'N/A')}")
        else:
            lines.append("\nAGENT ROSTER: No agents defined")
        
        return "\n".join(lines)
    
    @staticmethod
    def format_siblings(sibling_families: Optional[List[Dict[str, Any]]]) -> str:
        """
        Format sibling family information for context.
        
        Args:
            sibling_families: List of sibling widget configs
            
        Returns:
            Formatted sibling families string
        """
        if not sibling_families:
            return "SIBLING FAMILIES:\nNo sibling families in this project. You are the only family."
        
        lines = ["SIBLING FAMILIES:"]
        for sibling in sibling_families:
            family_identity = sibling.get("familyIdentity", {})
            title = sibling.get("title", "Unknown Widget")
            family_name = family_identity.get("familyName", title)
            mission = family_identity.get("mission", "No mission")
            
            lines.append(f"- {family_name}: {mission}")
        
        return "\n".join(lines)
    
    @staticmethod
    def format_artifacts_summary(artifacts: Optional[List[Dict[str, Any]]]) -> str:
        """
        Format artifacts as brief summary (for information check).
        
        Args:
            artifacts: List of artifact dicts (or strings/other types - handled defensively)
            
        Returns:
            Formatted artifacts summary
        """
        if not artifacts:
            return "EXISTING ARTIFACTS:\nNo existing artifacts in this project."
        
        summary_lines = ["EXISTING ARTIFACTS:"]
        for artifact in artifacts:
            # Defensive: handle strings, None, or other types
            if isinstance(artifact, str):
                summary_lines.append(f"- {artifact} (unknown type)")
                continue
            
            if not isinstance(artifact, dict):
                summary_lines.append(f"- Unknown artifact format: {type(artifact).__name__}")
                continue
            
            artifact_type = artifact.get("artifactType") or artifact.get("artifact_type", "unknown")
            widget_id = artifact.get("widgetId") or artifact.get("widget_id", "unknown")
            
            summary_lines.append(f"- {artifact_type} (created by widget {widget_id})")
        
        return "\n".join(summary_lines)
    
    @staticmethod
    def format_artifacts_detail(artifacts: Optional[List[Dict[str, Any]]]) -> str:
        """
        Format artifacts with full detail (for generation context).
        
        Args:
            artifacts: List of artifact dicts
            
        Returns:
            Formatted artifacts with full detail
        """
        if not artifacts:
            return "EXISTING ARTIFACTS:\nNo existing artifacts. You are starting fresh."
        
        detail_lines = ["EXISTING ARTIFACTS:"]
        for idx, artifact in enumerate(artifacts, 1):
            artifact_type = artifact.get("artifactType", "unknown")
            artifact_data = artifact.get("artifactData", {})
            artifact_id = artifact.get("_id", "unknown")
            
            detail_lines.append(f"\n{idx}. {artifact_type.upper()} (ID: {artifact_id})")
            # Truncate data for readability
            data_str = str(artifact_data)[:200]
            if len(str(artifact_data)) > 200:
                data_str += "..."
            detail_lines.append(f"   Data: {data_str}")
        
        return "\n".join(detail_lines)
    
    @staticmethod
    def format_execution_context(
        user_prompt: Optional[str] = None,
        additional_context: Optional[str] = None
    ) -> str:
        """
        Format user execution prompt and additional context.
        
        Args:
            user_prompt: The user's execution prompt
            additional_context: Additional context to include
            
        Returns:
            Formatted execution context
        """
        lines = []
        
        if user_prompt:
            lines.append("USER'S EXECUTION PROMPT:")
            lines.append(user_prompt)
        
        if additional_context:
            if lines:
                lines.append("")  # Add spacing
            lines.append("ADDITIONAL CONTEXT:")
            lines.append(additional_context)
        
        return "\n".join(lines) if lines else "No execution context provided."
    
    @staticmethod
    def format_project_context(project_data: Optional[Dict[str, Any]]) -> str:
        """
        Format project-level context.
        
        Args:
            project_data: Project metadata dict
            
        Returns:
            Formatted project context
        """
        if not project_data:
            return "PROJECT CONTEXT:\nNo project context available."
        
        lines = ["PROJECT CONTEXT:"]
        
        # Project name
        if "name" in project_data:
            lines.append(f"- Project: {project_data['name']}")
        
        # Project description
        if "description" in project_data:
            lines.append(f"- Description: {project_data['description']}")
        
        # Fingerprint dimensions (if available)
        if "fingerprint" in project_data:
            lines.append("- Key Characteristics:")
            fingerprint = project_data["fingerprint"]
            for key, value in list(fingerprint.items())[:5]:  # First 5 dimensions
                lines.append(f"  - {key}: {value}")
        
        return "\n".join(lines)
    
    @staticmethod
    def format_dict(data: Dict[str, Any], max_depth: int = 2) -> str:
        """
        Format a dictionary as pretty JSON.
        
        Args:
            data: Dictionary to format
            max_depth: Maximum nesting depth to show
            
        Returns:
            Formatted JSON string
        """
        try:
            return json.dumps(data, indent=2)
        except (TypeError, ValueError):
            # Fallback if JSON serialization fails
            return str(data)
    
    @staticmethod
    def format_list(items: List[Any], bullet: str = "-") -> str:
        """
        Format a list as bulleted items.
        
        Args:
            items: List of items to format
            bullet: Bullet character to use
            
        Returns:
            Formatted bulleted list
        """
        if not items:
            return "- (empty list)"
        
        return "\n".join(f"{bullet} {item}" for item in items)
    
    @staticmethod
    def format(key: str, value: Any, **kwargs) -> str:
        """
        Dispatcher method - routes to appropriate formatter based on key.
        
        This provides a simple API for prompt composition:
        formatter.format("family_identity", family_data)
        formatter.format("siblings", siblings_list)
        
        Args:
            key: The type of data to format
            value: The data to format
            **kwargs: Additional formatter-specific arguments
            
        Returns:
            Formatted string
        """
        # Map keys to formatter methods
        formatters = {
            "family_identity": PromptFormatters.format_family_identity,
            "siblings": PromptFormatters.format_siblings,
            "artifacts": PromptFormatters.format_artifacts_summary,
            "artifacts_detail": PromptFormatters.format_artifacts_detail,
            "execution_context": PromptFormatters.format_execution_context,
            "project_context": PromptFormatters.format_project_context,
            "dict": PromptFormatters.format_dict,
            "list": PromptFormatters.format_list,
        }
        
        # Get the appropriate formatter
        formatter_func = formatters.get(key)
        
        if not formatter_func:
            # Fallback: just convert to string
            return str(value)
        
        # Handle different argument patterns
        try:
            # Try calling with value and kwargs
            return formatter_func(value, **kwargs)
        except TypeError:
            # If that fails, try with just value
            try:
                return formatter_func(value)
            except TypeError:
                # Last resort: string conversion
                return str(value)


# Convenience function for quick access
def format_prompt_data(key: str, value: Any, **kwargs) -> str:
    """
    Convenience function for formatting without instantiating class.
    
    Usage:
        formatted = format_prompt_data("siblings", siblings_list)
    """
    return PromptFormatters.format(key, value, **kwargs)

