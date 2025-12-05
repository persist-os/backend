"""
Retrieval Strategy Pattern for Agent-Specific Context Retrieval

Provides strategy-based retrieval system for different agent types, enabling:
- Agent-specific context scoping
- Hybrid retrieval (BM25 + embeddings)
- Centralized retrieval logic

This replaces the monolithic enrich_context() with a strategy pattern.
"""

from abc import ABC, abstractmethod
from typing import Dict, Any, Optional
import logging

logger = logging.getLogger(__name__)


class RetrievalStrategy(ABC):
    """
    Abstract base class for retrieval strategies.
    
    Each agent type can have its own strategy that defines:
    - What context to retrieve (user info, vector search, A2A notes, project data)
    - How to scope the retrieval (project-scoped, conversation-scoped, global)
    - What content types to search (messages, notes, shards, stardust, cognitive fields)
    """
    
    @abstractmethod
    async def retrieve_context(
        self,
        query: str,
        user_id: str,
        agent_type: str,
        project_id: Optional[str] = None,
        conversation_id: Optional[str] = None,
        **kwargs
    ) -> Dict[str, Any]:
        """
        Retrieve context for an agent.
        
        Args:
            query: User query or message (for vector search)
            user_id: User identifier
            agent_type: Agent type (e.g., "chat", "orchestrator", "widget_executor")
            project_id: Optional project ID (project = conversation per design constraint)
            conversation_id: Optional conversation ID (same as project_id per design)
            **kwargs: Additional strategy-specific parameters
            
        Returns:
            Dictionary containing:
            - user_info: User info and crystals (formatted string or dict)
            - vector_results: List of relevant content from vector search
            - a2a_notes: List of agent-to-agent notes
            - project_data: Project-specific data (fingerprint, cognitive field, widgets, artifacts)
            - metadata: Metadata about what was retrieved
        """
        pass


class DefaultRetrievalStrategy(RetrievalStrategy):
    """
    Default retrieval strategy for backward compatibility.
    
    Provides full context retrieval (same as current enrich_context behavior).
    Used as fallback for unknown agent types.
    """
    
    async def retrieve_context(
        self,
        query: str,
        user_id: str,
        agent_type: str,
        project_id: Optional[str] = None,
        conversation_id: Optional[str] = None,
        **kwargs
    ) -> Dict[str, Any]:
        """
        Default strategy: Full context retrieval.
        
        Retrieves:
        - User info and crystals
        - Vector search results (all content types)
        - A2A notes
        - Project data (if project_id provided)
        """
        from app.agents.shared.context_enrichment_service import context_enrichment_service
        
        # Use existing enrich_context for backward compatibility
        enrichment_result = await context_enrichment_service.enrich_context(
            user_id=user_id,
            user_message=query,
            use_vector_search=True,
            vector_search_limit=kwargs.get("vector_search_limit", 5),
            vector_search_threshold=kwargs.get("vector_search_threshold", 0.35),
            content_types=kwargs.get("content_types"),
            include_user_info=True,
            project_id=project_id,
            conversation_id=conversation_id,
            include_widgets=kwargs.get("include_widgets", False),
            include_artifacts=kwargs.get("include_artifacts", False),
            include_cognitive_field=kwargs.get("include_cognitive_field", False),
            include_a2a_notes=True,
            a2a_notes_limit=kwargs.get("a2a_notes_limit", 5)
        )
        
        # Transform to strategy return format
        return {
            "user_info": enrichment_result.get("user_info_formatted", ""),
            "vector_results": enrichment_result.get("vector_search_results", []),
            "a2a_notes": enrichment_result.get("a2a_notes", []),
            "project_data": {
                "fingerprint": enrichment_result.get("assignment_fingerprint"),
                "cognitive_field": enrichment_result.get("project_cognitive_field"),
                "widgets": enrichment_result.get("existing_widgets", []),
                "artifacts": enrichment_result.get("existing_artifacts", []),
            },
            "metadata": enrichment_result.get("enrichment_metadata", {}),
        }


# Import agent-specific strategies
from app.agents.shared.retrieval_strategies.chat_strategy import ChatRetrievalStrategy
from app.agents.shared.retrieval_strategies.orchestrator_strategy import OrchestratorRetrievalStrategy
from app.agents.shared.retrieval_strategies.widget_executor_strategy import WidgetArtifactExecutorRetrievalStrategy
from app.agents.shared.retrieval_strategies.tool_executor_strategy import ToolExecutorRetrievalStrategy
from app.agents.shared.retrieval_strategies.ambient_insights_strategy import AmbientInsightsRetrievalStrategy

# Strategy registry (maps agent_type to strategy class)
_STRATEGY_REGISTRY: Dict[str, type[RetrievalStrategy]] = {
    # Default strategy (fallback)
    "default": DefaultRetrievalStrategy,
    # Agent-specific strategies
    "chat": ChatRetrievalStrategy,
    "orchestrator": OrchestratorRetrievalStrategy,
    "widget_artifact_executor": WidgetArtifactExecutorRetrievalStrategy,
    "tool_artifact_executor": ToolExecutorRetrievalStrategy,  # Maps to tool_executor strategy (A2A notes only)
    "ambient_insights": AmbientInsightsRetrievalStrategy,
}

# Singleton instances (reuse strategy instances)
_strategy_instances: Dict[str, RetrievalStrategy] = {}


def register_strategy(agent_type: str, strategy_class: type[RetrievalStrategy]) -> None:
    """
    Register a retrieval strategy for an agent type.
    
    Args:
        agent_type: Agent type identifier (e.g., "chat", "orchestrator")
        strategy_class: Strategy class (must inherit from RetrievalStrategy)
    """
    if not issubclass(strategy_class, RetrievalStrategy):
        raise ValueError(f"Strategy class must inherit from RetrievalStrategy: {strategy_class}")
    
    _STRATEGY_REGISTRY[agent_type] = strategy_class
    logger.debug(f"[RetrievalStrategy] Registered strategy for agent_type: {agent_type}")


def get_retrieval_strategy(agent_type: str) -> RetrievalStrategy:
    """
    Get retrieval strategy for an agent type.
    
    Uses singleton pattern to reuse strategy instances.
    Falls back to default strategy if agent_type not found.
    
    Args:
        agent_type: Agent type identifier
        
    Returns:
        RetrievalStrategy instance (singleton)
    """
    # Check if we have a registered strategy
    strategy_class = _STRATEGY_REGISTRY.get(agent_type)
    
    # Fallback to default if not found
    if strategy_class is None:
        logger.debug(f"[RetrievalStrategy] No strategy found for agent_type: {agent_type}, using default")
        strategy_class = _STRATEGY_REGISTRY["default"]
    
    # Get or create singleton instance
    if agent_type not in _strategy_instances:
        _strategy_instances[agent_type] = strategy_class()
        logger.debug(f"[RetrievalStrategy] Created singleton instance for agent_type: {agent_type}")
    
    return _strategy_instances[agent_type]

