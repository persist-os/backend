"""
Artifact Type Resolver - Centralized Artifact Type Resolution Service

Resolves artifact type using 6-layer fallback chain:
1. step.artifact_type (assigned during planning)
2. agent config artifactType
3. context-aware suggestion (_suggest_artifact_type_from_context)
4. widget defaultArtifactType
5. intelligent default (get_default_artifact_type from widget_operation_helpers)
6. Final fallback: "structured_list"

Used by: agent_coordinator, any artifact processing pipeline
"""

import logging
import threading
from typing import Dict, Any, List, Optional

from app.models.agent_coordination import AgentExecutionStep
from app.models.artifact_registry import ArtifactRegistry, VALID_ARTIFACT_TYPES

logger = logging.getLogger(__name__)


class ArtifactTypeResolver:
    """
    Centralized service for resolving artifact types.
    
    Handles 6-layer fallback chain for artifact type resolution
    that was previously in agent_coordinator.py.
    """
    
    def _suggest_artifact_type_from_context(
        self,
        agent_responsibilities: List[str],
        existing_artifacts: List[Dict[str, Any]],
        widget_type: Optional[str] = None
    ) -> str:
        """
        Intelligently suggest artifact type based on agent responsibilities and context.
        
        Args:
            agent_responsibilities: List of agent responsibilities
            existing_artifacts: Existing artifacts in project
            widget_type: Widget type for fallback
        
        Returns:
            Suggested artifact type
        """
        # Analyze responsibilities for keywords
        responsibilities_text = " ".join(agent_responsibilities).lower()
        
        # Keyword-based type selection
        if any(word in responsibilities_text for word in ["track", "monitor", "progress", "milestone"]):
            return "tracker"
        elif any(word in responsibilities_text for word in ["timeline", "chronological", "history", "sequence"]):
            return "timeline"
        elif any(word in responsibilities_text for word in ["analyze", "insight", "compare", "evaluate"]):
            return "analysis"
        elif any(word in responsibilities_text for word in ["report", "summarize", "document"]):
            return "report"
        elif any(word in responsibilities_text for word in ["summary", "highlight", "key", "metric"]):
            return "summary"
        elif any(word in responsibilities_text for word in ["email", "compose", "draft", "outreach", "send", "message", "communication"]):
            return "email"
        elif any(word in responsibilities_text for word in ["list", "table", "inventory", "directory"]):
            return "structured_list"
        
        # Check existing artifacts for diversity
        existing_types = [a.get("type") for a in existing_artifacts if a.get("type")]
        type_counts = {}
        for art_type in existing_types:
            type_counts[art_type] = type_counts.get(art_type, 0) + 1
        
        # Prefer less common types for diversity
        if type_counts.get("structured_list", 0) > 2:
            # Too many structured lists, prefer other types
            if widget_type:
                from app.agents.widget_agents.widget_operation_helpers import get_default_artifact_type
                suggested = get_default_artifact_type(widget_type)
                if suggested != "structured_list":
                    return suggested
        
        # Fallback to widget type default
        if widget_type:
            from app.agents.widget_agents.widget_operation_helpers import get_default_artifact_type
            return get_default_artifact_type(widget_type)
        
        return "structured_list"  # Final fallback
    
    def resolve_artifact_type(
        self,
        step: AgentExecutionStep,
        widget_config: Dict[str, Any],
        existing_artifacts: List[Dict[str, Any]]
    ) -> str:
        """
        Resolve artifact type using 6-layer fallback chain.
        
        Args:
            step: Agent execution step
            widget_config: Widget configuration
            existing_artifacts: Existing artifacts (context)
            
        Returns:
            Resolved artifact type string
        """
        # Layer 1: Use artifact_type from step (assigned during planning) FIRST
        artifact_type = step.artifact_type if hasattr(step, 'artifact_type') and step.artifact_type else None
        
        # Layer 2: Fallback - Check agent config (from widget roster)
        agent_config = None
        if not artifact_type:
            agent_roster = widget_config.get("agentRoster", [])
            agent_config = next(
                (a for a in agent_roster if a.get("agentId") == step.agent_id),
                None
            )
            if agent_config:
                artifact_type = agent_config.get("artifactType")
        
        # Layer 3: Context-aware type selection if still missing
        if not artifact_type and agent_config:
            agent_responsibilities = agent_config.get("responsibilities", [])
            widget_type = widget_config.get("widget_type") or widget_config.get("widgetType")
            artifact_type = self._suggest_artifact_type_from_context(
                agent_responsibilities=agent_responsibilities,
                existing_artifacts=existing_artifacts,
                widget_type=widget_type
            )
            logger.info(
                f"[TYPE_RESOLVER] Context-suggested artifact type '{artifact_type}' "
                f"for agent {step.agent_id}"
            )

        # Layer 4: Fallback - Check widget config
        if not artifact_type:
            artifact_type = widget_config.get("defaultArtifactType")

        # Layer 5: Use intelligent default based on widget type
        if not artifact_type:
            widget_type = widget_config.get("widget_type") or widget_config.get("widgetType")
            if widget_type:
                from app.agents.widget_agents.widget_operation_helpers import get_default_artifact_type
                artifact_type = get_default_artifact_type(widget_type)
                logger.info(
                    f"[TYPE_RESOLVER] Assigned intelligent artifact type '{artifact_type}' "
                    f"based on widget type '{widget_type}'"
                )

        # Layer 6: Final fallback (should be rare)
        if not artifact_type:
            artifact_type = "structured_list"
            logger.warning(
                f"[TYPE_RESOLVER] No artifact type found, using fallback 'structured_list'"
            )
        
        # Validate artifact type
        try:
            ArtifactRegistry.get_ai_model(artifact_type)
        except KeyError:
            logger.error(
                f"[TYPE_RESOLVER] Invalid artifact type '{artifact_type}' for agent {step.agent_id}, "
                f"falling back to structured_list"
            )
            artifact_type = "structured_list"
        
        logger.info(
            f"[TYPE_RESOLVER] Using artifact type '{artifact_type}' for agent {step.agent_id}"
        )
        
        return artifact_type


# Singleton instance
_artifact_type_resolver: Optional[ArtifactTypeResolver] = None
_resolver_lock = threading.Lock()


def get_artifact_type_resolver() -> ArtifactTypeResolver:
    """Get singleton artifact type resolver instance (thread-safe)."""
    global _artifact_type_resolver
    if _artifact_type_resolver is None:
        with _resolver_lock:
            if _artifact_type_resolver is None:
                _artifact_type_resolver = ArtifactTypeResolver()
    return _artifact_type_resolver

