"""
Chat Retrieval Strategy

Provides FULL context for chat agent (main interaction point).
Retrieves: user info, shards, stardust, project items, A2A notes, messages, widgets, artifacts, cognitive fields.
"""

from typing import Dict, Any, Optional
from app.agents.shared.retrieval_strategy import RetrievalStrategy
from app.agents.shared.context_enrichment_service import context_enrichment_service


class ChatRetrievalStrategy(RetrievalStrategy):
    """
    Chat agent retrieval strategy: FULL context.
    
    Chat is the main interaction point, so it needs everything:
    - User info and crystals
    - Shards and stardust (global user insights)
    - Project items (notes, messages)
    - A2A notes (agent coordination)
    - Widgets and artifacts (project deliverables)
    - Cognitive fields (project-specific insights)
    - Hybrid search (BM25 + embeddings) on all content types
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
        Retrieve full context for chat agent.
        
        Uses existing enrich_context with all features enabled.
        """
        # Use project_id or conversation_id (project = conversation per design constraint)
        effective_project_id = project_id or conversation_id
        effective_conversation_id = conversation_id or project_id
        
        enrichment_result = await context_enrichment_service.enrich_context(
            user_id=user_id,
            user_message=query,
            use_vector_search=True,  # Enable hybrid search (BM25 + embeddings)
            vector_search_limit=kwargs.get("vector_search_limit", 5),
            vector_search_threshold=kwargs.get("vector_search_threshold", 0.35),
            content_types=kwargs.get("content_types", ["message", "note", "shard", "stardust", "cognitive_field"]),
            include_user_info=True,  # User info and crystals
            project_id=effective_project_id,
            conversation_id=effective_conversation_id,
            include_widgets=True,  # Existing widgets
            include_artifacts=True,  # Existing artifacts
            include_cognitive_field=True,  # Project cognitive field
            include_a2a_notes=True,  # Agent coordination
            a2a_notes_limit=kwargs.get("a2a_notes_limit", 5)
        )
        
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


