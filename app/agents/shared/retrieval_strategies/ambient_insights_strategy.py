"""
Ambient Insights Retrieval Strategy

Provides global context for ambient insights agent.
Retrieves: shards, stardust, cognitive fields (global user insights).
Excludes: project items, conversation history, messages.
"""

from typing import Dict, Any, Optional
from app.agents.shared.retrieval_strategy import RetrievalStrategy
from app.agents.shared.context_enrichment_service import context_enrichment_service


class AmbientInsightsRetrievalStrategy(RetrievalStrategy):
    """
    Ambient insights retrieval strategy: Global (shards, stardust, cognitive fields).
    
    Ambient insights provides background insights, so it needs:
    - Shards (global user insights)
    - Stardust (global user insights)
    - Cognitive fields (global user insights)
    - User info (for user context)
    
    Excludes:
    - Project items (not global)
    - Conversation history (not global)
    - Messages (not global)
    - Widgets/artifacts (project-specific)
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
        Retrieve global context for ambient insights agent.
        
        Uses global content types (shards, stardust, cognitive_field).
        No project scoping.
        """
        enrichment_result = await context_enrichment_service.enrich_context(
            user_id=user_id,
            user_message=query if query else "",  # Use query for global search
            use_vector_search=bool(query),  # Enable hybrid search if query provided
            vector_search_limit=kwargs.get("vector_search_limit", 5),
            vector_search_threshold=kwargs.get("vector_search_threshold", 0.35),
            content_types=kwargs.get("content_types", ["shard", "stardust", "cognitive_field"]),  # Global content types
            include_user_info=True,  # User info for context
            project_id=None,  # No project scoping (global)
            conversation_id=None,  # No conversation scoping (global)
            include_widgets=False,  # Exclude widgets (project-specific)
            include_artifacts=False,  # Exclude artifacts (project-specific)
            include_cognitive_field=False,  # Exclude project cognitive field (use global cognitive fields from vector search)
            include_a2a_notes=False,  # Exclude A2A notes (not needed for background insights)
            a2a_notes_limit=0
        )
        
        return {
            "user_info": enrichment_result.get("user_info_formatted", ""),
            "vector_results": enrichment_result.get("vector_search_results", []),
            "a2a_notes": [],  # Empty (excluded)
            "project_data": {
                "fingerprint": None,  # Empty (excluded)
                "cognitive_field": None,  # Empty (excluded)
                "widgets": [],  # Empty (excluded)
                "artifacts": [],  # Empty (excluded)
            },
            "metadata": enrichment_result.get("enrichment_metadata", {}),
        }


