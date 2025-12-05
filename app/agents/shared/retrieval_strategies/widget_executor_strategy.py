"""
Widget Artifact Executor Retrieval Strategy

Provides project-scoped context for widget artifact executor agent.
Retrieves: project items, A2A notes, existing artifacts, project messages.
Excludes: user info, shards, global notes.
"""

from typing import Dict, Any, Optional
from app.agents.shared.retrieval_strategy import RetrievalStrategy
from app.agents.shared.context_enrichment_service import context_enrichment_service


class WidgetArtifactExecutorRetrievalStrategy(RetrievalStrategy):
    """
    Widget artifact executor retrieval strategy: Project-scoped + A2A notes.
    
    Widget executor generates artifacts for a project, so it needs:
    - Project items (notes, messages) - scoped to project_id
    - A2A notes (agent coordination, tool results)
    - Existing artifacts (to avoid duplicates, build on existing)
    - Project cognitive field (project-specific insights)
    
    Excludes:
    - User info (not needed for artifact generation)
    - Shards (global, not project-specific)
    - Global notes (not project-scoped)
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
        Retrieve project-scoped context for widget artifact executor agent.
        
        Uses project_id for scoping (project = conversation per design constraint).
        """
        # Use project_id or conversation_id (project = conversation)
        effective_project_id = project_id or conversation_id
        effective_conversation_id = conversation_id or project_id
        
        if not effective_project_id:
            # No project_id - return minimal context (A2A notes only)
            enrichment_result = await context_enrichment_service.enrich_context(
                user_id=user_id,
                user_message="",  # No vector search needed
                use_vector_search=False,
                include_user_info=False,  # Exclude user info
                project_id=None,
                conversation_id=effective_conversation_id,
                include_widgets=False,
                include_artifacts=False,
                include_cognitive_field=False,
                include_a2a_notes=True,  # A2A notes only (tool results)
                a2a_notes_limit=kwargs.get("a2a_notes_limit", 10)  # More A2A notes for tool results
            )
        else:
            # Project-scoped retrieval
            enrichment_result = await context_enrichment_service.enrich_context(
                user_id=user_id,
                user_message=query if query else "",  # Use query for project-scoped search
                use_vector_search=bool(query),  # Enable hybrid search if query provided
                vector_search_limit=kwargs.get("vector_search_limit", 5),
                vector_search_threshold=kwargs.get("vector_search_threshold", 0.35),
                content_types=kwargs.get("content_types", ["message", "note"]),  # Project-scoped content types
                include_user_info=False,  # Exclude user info
                project_id=effective_project_id,
                conversation_id=effective_conversation_id,
                include_widgets=False,  # Don't need widgets
                include_artifacts=True,  # Existing artifacts (to avoid duplicates)
                include_cognitive_field=True,  # Project cognitive field
                include_a2a_notes=True,  # Agent coordination, tool results
                a2a_notes_limit=kwargs.get("a2a_notes_limit", 10)  # More A2A notes for tool results
            )
        
        return {
            "user_info": "",  # Empty (excluded)
            "vector_results": enrichment_result.get("vector_search_results", []),
            "a2a_notes": enrichment_result.get("a2a_notes", []),
            "project_data": {
                "fingerprint": enrichment_result.get("assignment_fingerprint"),
                "cognitive_field": enrichment_result.get("project_cognitive_field"),
                "widgets": [],  # Empty (not needed)
                "artifacts": enrichment_result.get("existing_artifacts", []),
            },
            "metadata": enrichment_result.get("enrichment_metadata", {}),
        }


