"""
Tool Executor Retrieval Strategy

Provides minimal context for tool executor agent.
Retrieves: A2A notes only (no search, just fetch latest).
Excludes: Everything except A2A notes.
"""

from typing import Dict, Any, Optional
from app.agents.shared.retrieval_strategy import RetrievalStrategy
from app.agents.shared.context_enrichment_service import context_enrichment_service


class ToolExecutorRetrievalStrategy(RetrievalStrategy):
    """
    Tool executor retrieval strategy: A2A notes only.
    
    Tool executor executes tools and doesn't need context search.
    It only needs:
    - A2A notes (to read previous tool results, coordinate with other agents)
    
    Excludes:
    - User info (not needed for tool execution)
    - Vector search (no search needed)
    - Project items (not needed for tool execution)
    - Widgets/artifacts (not needed for tool execution)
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
        Retrieve minimal context for tool executor agent (A2A notes only).
        
        No hybrid search, no user info, just A2A notes.
        """
        # Use project_id or conversation_id for A2A notes filtering
        effective_project_id = project_id or conversation_id
        effective_conversation_id = conversation_id or project_id
        
        enrichment_result = await context_enrichment_service.enrich_context(
            user_id=user_id,
            user_message="",  # No query needed
            use_vector_search=False,  # No hybrid search
            include_user_info=False,  # Exclude user info
            project_id=effective_project_id,
            conversation_id=effective_conversation_id,
            include_widgets=False,  # Exclude widgets
            include_artifacts=False,  # Exclude artifacts
            include_cognitive_field=False,  # Exclude cognitive field
            include_a2a_notes=True,  # A2A notes only
            a2a_notes_limit=kwargs.get("a2a_notes_limit", 10)  # More A2A notes for tool coordination
        )
        
        return {
            "user_info": "",  # Empty (excluded)
            "vector_results": [],  # Empty (no search)
            "a2a_notes": enrichment_result.get("a2a_notes", []),
            "project_data": {
                "fingerprint": None,  # Empty (excluded)
                "cognitive_field": None,  # Empty (excluded)
                "widgets": [],  # Empty (excluded)
                "artifacts": [],  # Empty (excluded)
            },
            "metadata": enrichment_result.get("enrichment_metadata", {}),
        }


