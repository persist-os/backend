"""
Precision Context System - Centralized ContextProfile defaults aligned with CEO vision.

Pattern: PT:60 (Precision Context System), L:VI (Centralization)

CEO Vision Alignment:
- One conversation = one project (design constraint)
- Scoped retrieval (messages within current conversation only, no "conversation" in content_types)
- Layered context synthesis (Fingerprint → Shards/Stardust → Cognitive Fields)

This system eliminates 150+ lines of manual ContextProfile configuration across 12+ files
by providing intelligent defaults per agent type.
"""

from typing import Optional, Dict, Any, List
from app.models.agent_invocation_models import ContextProfile


class PrecisionContextSystem:
    """
    Centralized system for generating default ContextProfile configurations.
    
    Enforces CEO vision:
    - NEVER includes "conversation" in content_types (violates scoped retrieval)
    - ALWAYS includes "message" if conversation_id provided (scoped to current conversation)
    - ALWAYS includes Assignment Fingerprint if project_id provided
    - Distinguishes Shards (global) from Stardust (project-specific)
    """
    
    # Base content types (CEO vision compliant - no "conversation", no "cognitive_field" by default)
    BASE_CONTENT_TYPES = ["message", "note", "shard", "stardust"]
    
    @staticmethod
    def get_default_context_profile(
        agent_type: str,
        project_id: Optional[str] = None,
        conversation_id: Optional[str] = None,
        **kwargs
    ) -> ContextProfile:
        """
        Get default ContextProfile for agent type aligned with CEO vision.
        
        Args:
            agent_type: Agent type from agent_registry (e.g., "chat", "orchestrator")
            project_id: Optional project ID (enables fingerprint, project_items, stardust)
            conversation_id: Optional conversation ID (enables message search scoped to conversation)
            **kwargs: Additional overrides (e.g., include_notepad, include_files)
        
        Returns:
            ContextProfile with intelligent defaults for agent type
        """
        # Build manual_overrides with CEO vision compliance
        manual_overrides: Dict[str, Any] = {}
        
        # Base content types (CEO vision: no "conversation", no "cognitive_field" by default)
        content_types = list(PrecisionContextSystem.BASE_CONTENT_TYPES)
        
        # Ensure "message" included if conversation_id provided (scoped retrieval)
        if conversation_id and "message" not in content_types:
            content_types.append("message")
        
        # Add project_id and conversation_id to overrides if provided
        if project_id:
            manual_overrides["project_id"] = project_id
            # Assignment Fingerprint always included when project_id provided
            manual_overrides["include_assignment_fingerprint"] = True
        
        if conversation_id:
            manual_overrides["conversation_id"] = conversation_id
        
        # Set content_types in overrides
        manual_overrides["content_types"] = content_types
        
        # Default vector search settings
        manual_overrides["vector_search_limit"] = kwargs.get("vector_search_limit", 5)
        manual_overrides["vector_search_threshold"] = kwargs.get("vector_search_threshold", 0.35)
        
        # Agent type-specific defaults
        # Auto-populate retrieval_strategy (strategy factory maps agent_type to strategy)
        if agent_type in ["chat", "orchestrator", "widget_artifact_executor"]:
            # Full context agents: user_info, shards, stardust, project_items, A2A notes, fingerprint
            return ContextProfile(
                include_user_info=True,
                include_shards=True,
                include_stardust=True,
                include_project_items=bool(project_id),
                include_notepad=kwargs.get("include_notepad", False),
                include_files=kwargs.get("include_files", False),
                include_artifacts=kwargs.get("include_artifacts", False),
                manual_overrides=manual_overrides,
                retrieval_strategy=agent_type  # Use strategy-based retrieval system
            )
        
        elif agent_type == "tool_artifact_executor":
            # Tool executor: Minimal context (A2A notes only, tools required)
            # Note: A2A notes are always included by default in enrichment service
            return ContextProfile(
                include_user_info=False,
                include_shards=False,
                include_stardust=False,
                include_project_items=False,
                include_notepad=False,
                include_files=False,
                include_artifacts=False,
                manual_overrides=manual_overrides,
                retrieval_strategy=agent_type  # Use strategy-based retrieval system
            )
        
        elif agent_type in ["ambient_insights", "intent_analyzer"]:
            # Analysis agents: User info + shards + stardust
            return ContextProfile(
                include_user_info=True,
                include_shards=True,
                include_stardust=True,
                include_project_items=False,
                include_notepad=False,
                include_files=False,
                include_artifacts=False,
                manual_overrides=manual_overrides,
                retrieval_strategy=agent_type if agent_type == "ambient_insights" else None  # ambient_insights has strategy, intent_analyzer doesn't yet
            )
        
        elif agent_type.startswith("cognitive_field_"):
            # Cognitive field agents: Cognitive field + user info
            # Add cognitive_field to content_types for these agents
            if "cognitive_field" not in content_types:
                content_types.append("cognitive_field")
            manual_overrides["content_types"] = content_types
            manual_overrides["include_cognitive_field"] = True
            
            return ContextProfile(
                include_user_info=True,
                include_shards=False,
                include_stardust=False,
                include_project_items=False,
                include_notepad=False,
                include_files=False,
                include_artifacts=False,
                manual_overrides=manual_overrides
            )
        
        elif agent_type == "conversation_title":
            # Conversation title: Minimal context (conversation_id only)
            return ContextProfile(
                include_user_info=False,
                include_shards=False,
                include_stardust=False,
                include_project_items=False,
                include_notepad=False,
                include_files=False,
                include_artifacts=False,
                manual_overrides=manual_overrides
            )
        
        elif agent_type == "artifact_first_generator":
            # Artifact first generator: Truly minimal context (project creation, no data yet)
            # Override content_types to empty (no content to search yet)
            minimal_overrides = manual_overrides.copy()
            minimal_overrides["content_types"] = []
            minimal_overrides["vector_search_limit"] = 0
            return ContextProfile(
                include_user_info=True,  # User info needed for project creation
                include_shards=False,  # No shards during project creation
                include_stardust=False,  # No stardust during project creation
                include_project_items=False,  # No project items yet
                include_notepad=False,
                include_files=False,
                include_artifacts=False,
                manual_overrides=minimal_overrides
            )
        
        else:
            # Default fallback: User info + A2A notes
            # Only set retrieval_strategy for known strategies (factory handles fallback)
            known_strategies = ["chat", "orchestrator", "widget_artifact_executor", "tool_artifact_executor", "ambient_insights"]
            retrieval_strategy = agent_type if agent_type in known_strategies else None
            
            return ContextProfile(
                include_user_info=True,
                include_shards=False,
                include_stardust=False,
                include_project_items=False,
                include_notepad=False,
                include_files=False,
                include_artifacts=False,
                manual_overrides=manual_overrides,
                retrieval_strategy=retrieval_strategy
            )

