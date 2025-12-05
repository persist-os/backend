"""
Shared Context Enrichment Service

Provides user context enrichment for any agent type by fetching:
- User info and crystal data
- Relevant content via vector search (optional)
- Formatted context for agent consumption

This service is used by both chat and project discovery agents to ensure
consistent context quality across all conversation types.
"""

import asyncio
from typing import Dict, Any, Optional, List
import logging
from app.user_persona_toolkit.cognitive_field_service import CognitiveFieldService
from app.convex_toolkit.api.vector_search_convex import search_similar_content
from app.convex_toolkit.api.projects import get_project_by_id
from app.convex_toolkit.api.base import call_convex_api
from app.convex_toolkit.api.a2a_notes_convex import get_latest_a2a_notes
from app.services.context_cache_service import context_cache_service
from app.agents.shared.context_formatter import context_formatter
from app.agents.shared_services import record_cognitive_field_episode
from app.rate_limiter.redis_client import get_redis_client
from app.utility.log_sanitizer import sanitize_user_id_for_log

logger = logging.getLogger(__name__)


class ContextEnrichmentService:
    """
    Service for enriching agent context with user information and relevant content.
    
    Provides consistent context enrichment across different agent types (chat, discovery, etc.)
    by fetching user info, crystals, and optionally performing vector search.
    """
    
    @staticmethod
    async def enrich_context(
        user_id: str,
        user_message: str,
        use_vector_search: bool = True,
        vector_search_limit: int = 5,
        vector_search_threshold: float = 0.35,
        content_types: Optional[List[str]] = None,
        include_user_info: bool = True,
        project_id: Optional[str] = None,
        conversation_id: Optional[str] = None,
        include_widgets: bool = False,
        include_artifacts: bool = False,
        include_cognitive_field: bool = False,
        include_a2a_notes: bool = True,
        a2a_notes_limit: int = 5,
        agent_type: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Enrich conversation context with user information and relevant content.
        
        Uses vector search for all content types (notes, conversations, shards, stardust, messages)
        with semantic similarity matching.
        
        Args:
            user_id: The user's ID
            user_message: The user's current message
            use_vector_search: Whether to perform vector search
            vector_search_limit: Number of vector search results to fetch
            vector_search_threshold: Minimum similarity score (0-1) for vector search
            content_types: Vector search content types (e.g. ["note", "message", "shard", "stardust"])
            include_user_info: Whether to include user info and crystals
            project_id: Optional project ID to fetch attached items for
            conversation_id: Optional conversation ID for semantic message search (auto-adds "message" to content_types)
            include_widgets: Whether to fetch existing widgets for project (requires project_id)
            include_artifacts: Whether to fetch existing artifacts for project (requires project_id)
            include_cognitive_field: Whether to fetch cognitive field for project (requires project_id)
            include_a2a_notes: Whether to fetch agent-to-agent notes (enabled by default)
            a2a_notes_limit: Maximum number of A2A notes to fetch (default: 5)
            
        Returns:
            Dictionary containing:
            - user_info_formatted: Formatted user info + crystals (empty string if not available)
            - vector_search_results: List of relevant content items including messages (empty list if not used)
            - a2a_notes: List of agent-to-agent communication notes (empty list if not requested)
            - project_items: List of project items (empty list if not used)
            - assignment_fingerprint: Full assignment fingerprint dict (None if not available)
            - project_cognitive_field: Project-specific cognitive field (None if not requested)
            - existing_widgets: List of widget families (empty list if not requested)
            - existing_artifacts: List of artifacts (empty list if not requested)
            - user_data_raw: Raw user data for custom formatting
            - enrichment_metadata: Metadata about what was fetched (includes strategy params)
            - agent_type: Optional agent type for strategy-based retrieval (if provided, uses strategy system)
        """
        # If agent_type provided, use strategy-based retrieval system
        if agent_type:
            from app.agents.shared.retrieval_strategy import get_retrieval_strategy
            
            strategy = get_retrieval_strategy(agent_type)
            strategy_result = await strategy.retrieve_context(
                query=user_message,
                user_id=user_id,
                agent_type=agent_type,
                project_id=project_id,
                conversation_id=conversation_id,
                vector_search_limit=vector_search_limit,
                vector_search_threshold=vector_search_threshold,
                content_types=content_types,
                include_widgets=include_widgets,
                include_artifacts=include_artifacts,
                include_cognitive_field=include_cognitive_field,
                a2a_notes_limit=a2a_notes_limit
            )
            
            # Transform strategy result to old format (backward compatibility)
            return {
                "user_info_formatted": strategy_result.get("user_info", ""),
                "vector_search_results": strategy_result.get("vector_results", []),
                "a2a_notes": strategy_result.get("a2a_notes", []),
                "shard_results": [],  # Extracted from user_info if needed
                "cognitive_field_results": [],  # Extracted from user_info if needed
                "project_items": [],  # Not in strategy result format
                "assignment_fingerprint": strategy_result.get("project_data", {}).get("fingerprint"),
                "project_cognitive_field": strategy_result.get("project_data", {}).get("cognitive_field"),
                "existing_widgets": strategy_result.get("project_data", {}).get("widgets", []),
                "existing_artifacts": strategy_result.get("project_data", {}).get("artifacts", []),
                "user_data_raw": None,  # Not in strategy result format
                "enrichment_metadata": strategy_result.get("metadata", {}),
            }
        
        # Fallback to old monolithic logic (backward compatibility)
        result = {
            "user_info_formatted": "",
            "vector_search_results": [],
            "a2a_notes": [],
            "shard_results": [],
            "cognitive_field_results": [],
            "project_items": [],
            "assignment_fingerprint": None,
            "project_cognitive_field": None,
            "existing_widgets": [],
            "existing_artifacts": [],
            "user_data_raw": None,
            "enrichment_metadata": {
                "user_info_fetched": False,
                "vector_search_performed": False,
                "a2a_notes_fetched": False,
                "shard_search_performed": False,
                "project_items_fetched": False,
                "assignment_fingerprint_fetched": False,
                "project_cognitive_field_fetched": False,
                "widgets_fetched": False,
                "artifacts_fetched": False,
                "crystal_count": 0,
                "shard_count": 0,
                "relevant_content_count": 0,
                "a2a_notes_count": 0,
                "project_items_count": 0,
                "widget_count": 0,
                "artifact_count": 0,
                # MAB strategy params (populated if MAB selection used)
                "strategy_params": {
                    "threshold": vector_search_threshold,
                    "limit": vector_search_limit,
                    "content_types": content_types or ["message", "note", "shard", "stardust"],
                    "project_id": project_id
                }
            }
        }
        
        # ⚡ OPTIMIZATION: Launch all fetches in parallel for 50% faster enrichment
        # Instead of sequential: user_info (100-200ms) → vector (150-300ms)
        # We do parallel: max(100-200ms, 150-300ms) = 150-300ms total!
        
        async def fetch_user_info():
            """Fetch user info and crystals (with Redis caching)"""
            if not include_user_info:
                return None
            try:
                logger.debug(f"[ContextEnrichment] Fetching user info - user: {sanitize_user_id_for_log(user_id)}")
                
                # Define fetch function for cache
                async def do_user_info_fetch(cached_user_id):
                    # Fetch user info directly from Convex API (not ConvexToolkit wrapper)
                    from app.convex_toolkit.api.users import get_user_by_id
                    from app.convex_toolkit.convex_response_handler import unwrap_convex_response
                    
                    # Use direct API call to get raw ConvexResponse
                    user_response = await get_user_by_id(cached_user_id)
                    cognitive_field_data = await CognitiveFieldService.get_user_cognitive_fields_and_shards(cached_user_id)
                    
                    # Unwrap the ConvexResponse to get the actual data
                    unwrapped_response = unwrap_convex_response(user_response, context="get_user_by_id")
                    user_info = unwrapped_response.data if unwrapped_response.success else None
                    
                    return {
                        "user": user_info,
                        "cognitive_fields": cognitive_field_data
                    }
                
                # Use cache service
                return await context_cache_service.get_user_info_cached(
                    user_id=user_id,
                    fetch_func=do_user_info_fetch
                )
            except Exception as e:
                logger.error(f"[ContextEnrichment] User info fetch failed: {str(e)}", exc_info=True)
                return None
        
        async def fetch_vector_search():
            """Fetch vector search results (with Redis caching)"""
            if not (use_vector_search and user_message and vector_search_limit > 0):
                return None
            try:
                logger.debug(f"[ContextEnrichment] Fetching vector search - user: {sanitize_user_id_for_log(user_id)}")
                
                # Use provided content types or default to CEO vision compliant types (no "conversation", no "cognitive_field" by default)
                search_content_types = content_types or ["message", "note", "shard", "stardust"]
                
                # Add "message" to content types if conversation_id provided (for semantic message search)
                if conversation_id and "message" not in search_content_types:
                    search_content_types.append("message")
                    logger.debug(f"[ContextEnrichment] Added 'message' to search types for conversation {conversation_id}")
                
                # Build filters for message search
                filters = None
                if conversation_id and "message" in search_content_types:
                    filters = {"conversationId": conversation_id}
                
                # Define fetch function for cache
                async def do_vector_search():
                    return await search_similar_content(
                        user_id=user_id,
                        query=user_message,
                        content_types=search_content_types,
                        limit=vector_search_limit,
                        threshold=vector_search_threshold,
                        filters=filters
                    )
                
                # Use cache service
                return await context_cache_service.get_vector_search_cached(
                    user_id=user_id,
                    query=user_message,
                    limit=vector_search_limit,
                    threshold=vector_search_threshold,
                    content_types=search_content_types,
                    fetch_func=do_vector_search
                )
            except Exception as e:
                logger.error(f"[ContextEnrichment] Vector search failed: {str(e)}", exc_info=True)
                return None
        
        async def fetch_a2a_notes():
            """Fetch agent-to-agent notes for context"""
            if not include_a2a_notes:
                return None
            try:
                logger.debug(f"[ContextEnrichment] Fetching A2A notes - user: {sanitize_user_id_for_log(user_id)}")
                
                # Fetch latest A2A notes filtered by conversation and/or project
                return await get_latest_a2a_notes(
                    conversation_id=conversation_id,
                    project_id=project_id,
                    limit=a2a_notes_limit
                )
            except Exception as e:
                logger.error(f"[ContextEnrichment] A2A notes fetch failed: {str(e)}", exc_info=True)
                return None
        
        # Launch all fetches in parallel
        logger.debug(f"[ContextEnrichment] Starting parallel fetches - user: {sanitize_user_id_for_log(user_id)}")
        user_data, vector_response, a2a_notes_response = await asyncio.gather(
            fetch_user_info(),
            fetch_vector_search(),
            fetch_a2a_notes(),
            return_exceptions=True
        )
        logger.debug(f"[ContextEnrichment] Parallel fetches complete - user: {sanitize_user_id_for_log(user_id)}")
        
        # Process user info results
        if isinstance(user_data, Exception):
            logger.error(f"[ContextEnrichment] User info task failed: {str(user_data)}", exc_info=user_data)
            user_data = None
        
        if user_data:
            result["user_data_raw"] = user_data
            result["user_info_formatted"] = ContextEnrichmentService._format_user_info_direct(user_data)
            result["enrichment_metadata"]["user_info_fetched"] = True
            
            if user_data.get("crystals"):
                crystals = user_data["crystals"]
                result["enrichment_metadata"]["crystal_count"] = len(crystals.get("crystals", []))
                shard_count = len(crystals.get("shards", []))
                result["enrichment_metadata"]["shard_count"] = shard_count
                result["enrichment_metadata"]["shard_search_performed"] = shard_count > 0
            
            # Extract shards from cognitive field data for context formatter
            if user_data.get("cognitive_fields") and user_data["cognitive_fields"].get("shards"):
                result["shard_results"] = user_data["cognitive_fields"]["shards"]
                logger.debug(f"[ContextEnrichment] Extracted {len(result['shard_results'])} shards for context formatter")
            
            if user_data.get("cognitive_fields") and user_data["cognitive_fields"].get("fields"):
                active_fields = [
                    field for field in user_data["cognitive_fields"]["fields"]
                    if not field.get("archived")
                ]
                result["cognitive_field_results"] = active_fields
                result["enrichment_metadata"]["cognitive_field_count"] = len(active_fields)
            
            logger.debug(f"[ContextEnrichment] User info processed - user: {sanitize_user_id_for_log(user_id)}")
        
        # Process vector search results
        if isinstance(vector_response, Exception):
            logger.error(f"[ContextEnrichment] Vector search task failed: {str(vector_response)}", exc_info=vector_response)
            vector_response = None
        
        if vector_response and hasattr(vector_response, 'success') and vector_response.success:
            if hasattr(vector_response, 'data') and isinstance(vector_response.data, list):
                result["vector_search_results"] = vector_response.data
                result["enrichment_metadata"]["vector_search_performed"] = True
                result["enrichment_metadata"]["relevant_content_count"] = len(vector_response.data)
                
                logger.debug(
                    f"[ContextEnrichment] Vector search processed - user: {user_id} | "
                    f"Found {len(vector_response.data)} items"
                )
        elif vector_response and hasattr(vector_response, 'success') and not vector_response.success:
            # Vector search failed but returned a proper error response
            logger.warning(
                f"[ContextEnrichment] Vector search failed gracefully - user: {user_id} | "
                f"Error: {getattr(vector_response, 'error', 'Unknown error')}"
            )
            # Continue with empty results - don't fail the entire enrichment
        
        # Process A2A notes results
        if isinstance(a2a_notes_response, Exception):
            logger.error(f"[ContextEnrichment] A2A notes task failed: {str(a2a_notes_response)}", exc_info=a2a_notes_response)
            a2a_notes_response = None
        
        if a2a_notes_response and hasattr(a2a_notes_response, 'success') and a2a_notes_response.success:
            if hasattr(a2a_notes_response, 'data') and isinstance(a2a_notes_response.data, list):
                result["a2a_notes"] = a2a_notes_response.data
                result["enrichment_metadata"]["a2a_notes_fetched"] = True
                result["enrichment_metadata"]["a2a_notes_count"] = len(a2a_notes_response.data)
                
                logger.debug(
                    f"[ContextEnrichment] A2A notes processed - user: {user_id} | "
                    f"Found {len(a2a_notes_response.data)} notes"
                )
        elif a2a_notes_response and hasattr(a2a_notes_response, 'success') and not a2a_notes_response.success:
            # A2A notes fetch failed but returned a proper error response
            logger.warning(
                f"[ContextEnrichment] A2A notes fetch failed gracefully - user: {user_id} | "
                f"Error: {getattr(a2a_notes_response, 'error', 'Unknown error')}"
            )
            # Continue with empty results - don't fail the entire enrichment
        
        # === PROJECT DATA FETCH (fingerprint + items + widgets + artifacts + cognitive field) ===
        if project_id:
            # Fetch all project data in parallel for speed
            async def fetch_fingerprint():
                """Fetch assignment fingerprint"""
                try:
                    logger.debug(f"[ContextEnrichment] Fetching assignment fingerprint - project: {project_id}")
                    from app.convex_toolkit.api.assignment_fingerprint import get_assignment_fingerprint
                    return await get_assignment_fingerprint(project_id, user_id)
                except Exception as e:
                    logger.error(f"[ContextEnrichment] Fingerprint fetch failed: {str(e)}", exc_info=True)
                    return None
            
            async def fetch_items():
                """Fetch project items"""
                try:
                    logger.debug(f"[ContextEnrichment] Fetching project items - project: {project_id}")
                    return await ContextEnrichmentService._fetch_project_items(user_id, project_id)
                except Exception as e:
                    logger.error(f"[ContextEnrichment] Project items fetch failed: {str(e)}", exc_info=True)
                    return None
            
            async def fetch_widgets():
                """Fetch project widgets"""
                if not include_widgets:
                    return None
                try:
                    logger.debug(f"[ContextEnrichment] Fetching project widgets - project: {project_id}")
                    from app.convex_toolkit.api.project_widgets_convex import get_project_widgets_by_project
                    return await get_project_widgets_by_project(project_id, user_id)
                except Exception as e:
                    logger.error(f"[ContextEnrichment] Widgets fetch failed: {str(e)}", exc_info=True)
                    return None
            
            async def fetch_artifacts():
                """Fetch project artifacts"""
                if not include_artifacts:
                    return None
                try:
                    logger.debug(f"[ContextEnrichment] Fetching project artifacts - project: {project_id}")
                    from app.convex_toolkit.api.widget_artifacts_convex import get_project_artifacts
                    return await get_project_artifacts(project_id, user_id, limit=50)
                except Exception as e:
                    logger.error(f"[ContextEnrichment] Artifacts fetch failed: {str(e)}", exc_info=True)
                    return None
            
            async def fetch_cognitive_field():
                """Fetch project cognitive field"""
                if not include_cognitive_field:
                    return None
                try:
                    logger.debug(f"[ContextEnrichment] Fetching project cognitive field - project: {project_id}")
                    from app.convex_toolkit.api.cognitive_convex import query_cognitive_field
                    return await query_cognitive_field(user_id, filters={"projectId": project_id}, limit=1)
                except Exception as e:
                    logger.error(f"[ContextEnrichment] Cognitive field fetch failed: {str(e)}", exc_info=True)
                    return None
            
            # Fetch all in parallel for speed
            logger.debug(f"[ContextEnrichment] Starting parallel project data fetch - project: {project_id}")
            fetch_results = await asyncio.gather(
                fetch_fingerprint(),
                fetch_items(),
                fetch_widgets(),
                fetch_artifacts(),
                fetch_cognitive_field(),
                return_exceptions=True
            )
            
            fingerprint_response, project_items, widgets_result, artifacts_result, cognitive_field_result = fetch_results
            
            # Process fingerprint - UNWRAP ConvexResponse
            # ✅ CRITICAL: Per CONVEX_SAVE_ABSOLUTE_LAW.md LAW #2.5, we MUST unwrap ConvexResponse
            # before storing in result dict. This matches the pattern used for widgets_result,
            # artifacts_result, and cognitive_field_result in the same function.
            # Pattern: Follows Gold Standard unwrapping pattern from context_enrichment_service.py:424-425
            if isinstance(fingerprint_response, Exception):
                logger.error(f"[ContextEnrichment] Fingerprint task failed: {str(fingerprint_response)}", exc_info=fingerprint_response)
                fingerprint_response = None
            
            if fingerprint_response:
                # ✅ CORRECT - Unwrap ConvexResponse to get actual data
                # Per LAW #2: Use .success, .data attributes (NEVER .get())
                if hasattr(fingerprint_response, 'success') and fingerprint_response.success:
                    fingerprint_data = fingerprint_response.data  # Extract .data attribute
                    if fingerprint_data:
                        result["assignment_fingerprint"] = fingerprint_data  # ✅ Store dict, not ConvexResponse
                        result["enrichment_metadata"]["assignment_fingerprint_fetched"] = True
                        logger.debug(f"[ContextEnrichment] Assignment fingerprint fetched - project: {project_id}")
                elif hasattr(fingerprint_response, 'success') and not fingerprint_response.success:
                    logger.warning(
                        f"[ContextEnrichment] Fingerprint fetch failed gracefully - project: {project_id} | "
                        f"Error: {getattr(fingerprint_response, 'error', 'Unknown error')}"
                    )
            
            # Process project items
            if isinstance(project_items, Exception):
                logger.error(f"[ContextEnrichment] Project items task failed: {str(project_items)}", exc_info=project_items)
                project_items = None
            
            if project_items:
                result["project_items"] = project_items
                result["enrichment_metadata"]["project_items_fetched"] = True
                result["enrichment_metadata"]["project_items_count"] = len(project_items)
                logger.debug(f"[ContextEnrichment] Project items processed - Found {len(project_items)} items")
            
            # Process widgets
            if isinstance(widgets_result, Exception):
                logger.error(f"[ContextEnrichment] Widgets task failed: {str(widgets_result)}", exc_info=widgets_result)
                widgets_result = None
            
            if widgets_result:
                widgets = []
                if hasattr(widgets_result, 'success') and widgets_result.success:
                    # Extract widgets array from response structure
                    data = widgets_result.data or {}
                    if isinstance(data, dict) and "widgets" in data:
                        widgets = data["widgets"]  # Extract widgets array from {layout, widgets} structure
                    elif isinstance(data, list):
                        widgets = data  # Already a list
                elif isinstance(widgets_result, dict) and widgets_result.get("success"):
                    data = widgets_result.get("data", {})
                    if isinstance(data, dict) and "widgets" in data:
                        widgets = data["widgets"]  # Extract widgets array
                    elif isinstance(data, list):
                        widgets = data
                elif isinstance(widgets_result, dict) and "widgets" in widgets_result:
                    # Direct dict with widgets key
                    widgets = widgets_result["widgets"]
                elif isinstance(widgets_result, list):
                    widgets = widgets_result
                
                if widgets:
                    result["existing_widgets"] = widgets
                    result["enrichment_metadata"]["widgets_fetched"] = True
                    result["enrichment_metadata"]["widget_count"] = len(widgets)
                    logger.debug(f"[ContextEnrichment] Widgets processed - Found {len(widgets)} widgets")
            
            # Process artifacts
            if isinstance(artifacts_result, Exception):
                logger.error(f"[ContextEnrichment] Artifacts task failed: {str(artifacts_result)}", exc_info=artifacts_result)
                artifacts_result = None
            
            if artifacts_result:
                artifacts = []
                if hasattr(artifacts_result, 'success') and artifacts_result.success:
                    artifacts = artifacts_result.data or []
                elif isinstance(artifacts_result, dict) and artifacts_result.get("success"):
                    artifacts = artifacts_result.get("data", [])
                elif isinstance(artifacts_result, list):
                    artifacts = artifacts_result
                
                if artifacts:
                    result["existing_artifacts"] = artifacts
                    result["enrichment_metadata"]["artifacts_fetched"] = True
                    result["enrichment_metadata"]["artifact_count"] = len(artifacts)
                    logger.debug(f"[ContextEnrichment] Artifacts processed - Found {len(artifacts)} artifacts")
            
            # Process cognitive field
            if isinstance(cognitive_field_result, Exception):
                logger.error(f"[ContextEnrichment] Cognitive field task failed: {str(cognitive_field_result)}", exc_info=cognitive_field_result)
                cognitive_field_result = None
            
            if cognitive_field_result:
                cognitive_field = None
                if isinstance(cognitive_field_result, dict) and cognitive_field_result.get("success"):
                    cf_data = cognitive_field_result.get("data")
                    if cf_data and isinstance(cf_data, list) and len(cf_data) > 0:
                        cognitive_field = cf_data[0]  # Get first result
                
                if cognitive_field:
                    result["project_cognitive_field"] = cognitive_field
                    result["enrichment_metadata"]["project_cognitive_field_fetched"] = True
                    logger.debug(f"[ContextEnrichment] Project cognitive field fetched - project: {project_id}")
        
        # Add chaos injection to enriched context
        try:
            from app.agents.chaos_engine.chaos_engine_service import chaos_engine_service
            chaos_insight = await chaos_engine_service.get_chaos_for_agent(user_id)
            if chaos_insight:
                result["chaos_insight"] = chaos_insight
                result["enrichment_metadata"]["chaos_injected"] = True
                logger.debug(f"[ContextEnrichment] Injected chaos insight for user {sanitize_user_id_for_log(user_id)}")
            else:
                result["enrichment_metadata"]["chaos_injected"] = False
        except Exception as e:
            logger.debug(f"[ContextEnrichment] Chaos injection failed: {e}")
            result["enrichment_metadata"]["chaos_injected"] = False
        
        # Log summary
        metadata = result['enrichment_metadata']
        logger.debug(
            f"[ContextEnrichment] Complete - user: {user_id} | "
            f"user_info: {metadata['user_info_fetched']}, "
            f"vector: {metadata['vector_search_performed']}, "
            f"a2a_notes: {metadata['a2a_notes_fetched']} ({metadata['a2a_notes_count']}), "
            f"chaos: {metadata.get('chaos_injected', False)}"
        )

        if result["cognitive_field_results"]:
            try:
                await record_cognitive_field_episode(
                    user_id=user_id,
                    source="context_enrichment",
                    cognitive_fields=result["cognitive_field_results"],
                    reward_score=None,
                    metadata=metadata
                )
            except Exception as episode_error:
                logger.debug(
                    "[ContextEnrichment] Cognitive field episode recording skipped: %s",
                    episode_error,
                )
            try:
                from app.rate_limiter.redis_client import execute_with_retry
                redis_client = await get_redis_client()
                if redis_client:
                    await execute_with_retry(
                        lambda client: client.sadd("cognitive_field:merge:candidates", user_id),
                        client=redis_client
                    )
            except Exception as redis_error:
                logger.debug(
                    "[ContextEnrichment] Failed to flag merge candidate: %s",
                    redis_error,
                )
        
        return result
    
    @staticmethod
    async def _fetch_project_items(user_id: str, project_id: str) -> List[Dict[str, Any]]:
        """
        Fetch all items attached to a project with intelligent truncation.
        
        Args:
            user_id: The user's ID
            project_id: The project ID
            
        Returns:
            List of formatted project items with recent items first
        """
        try:
            # Get project data to extract item IDs
            project = await get_project_by_id(project_id, user_id)
            if not project:
                logger.warning(f"[_fetch_project_items] Project not found: {project_id}")
                return []
            
            # Extract item IDs from project (simplified: notes, ONE conversation, shards)
            note_ids = project.get('noteIds', [])[:50]  # Limit to 50 most recent
            conversation_id = project.get('conversationId')  # Single conversation per project
            shard_ids = project.get('shardIds', [])[:50]
            
            logger.debug(
                f"[_fetch_project_items] Project {project_id} has "
                f"{len(note_ids)} notes, conversation: {bool(conversation_id)}, "
                f"{len(shard_ids)} shards"
            )
            
            # Fetch items in parallel
            items = []
            
            # Fetch notes using toolkit function
            if note_ids:
                try:
                    from app.convex_toolkit.api.smart_note_convex import get_multiple_notes
                    notes_result = await get_multiple_notes(note_ids, user_id)
                    
                    # Ensure notes_result is a dict
                    if isinstance(notes_result, dict) and notes_result.get("success"):
                        for note in notes_result.get("notes", []):
                            items.append({
                                "type": "note",
                                "id": note.get("_id"),
                                "title": note.get("title", "Untitled Note"),
                                "content": note.get("content", "")[:500] + "..." if len(note.get("content", "")) > 500 else note.get("content", ""),
                                "createdAt": note.get("_creationTime", 0),
                                "updatedAt": note.get("updatedAt", 0)
                            })
                    else:
                        logger.warning(f"[_fetch_project_items] Notes result is not a dict or failed: {type(notes_result)}")
                except Exception as e:
                    logger.warning(f"[_fetch_project_items] Failed to fetch notes: {str(e)}")
            
            # Fetch single conversation for project
            if conversation_id:
                try:
                    from app.convex_toolkit.api.chat_convex import get_conversation_by_id
                    conversation_result = await get_conversation_by_id(user_id, conversation_id)
                    
                    if conversation_result.success and conversation_result.data:
                        conv = conversation_result.data if isinstance(conversation_result.data, dict) else {}
                        # Get last 5 messages for context
                        messages = conv.get("messages", [])
                        recent_messages = messages[-5:] if len(messages) > 5 else messages
                        messages_preview = "\n".join([
                            f"{msg.get('role', 'unknown')}: {msg.get('content', '')[:200]}"
                            for msg in recent_messages
                        ])
                        
                        items.append({
                            "type": "conversation",
                            "id": conv.get("_id"),
                            "title": conv.get("title", "Untitled Conversation"),
                            "content": messages_preview,
                            "createdAt": conv.get("_creationTime", 0),
                            "updatedAt": conv.get("updatedAt", 0)
                        })
                except Exception as e:
                    logger.warning(f"[_fetch_project_items] Failed to fetch conversation: {str(e)}")
            
            # Fetch shards individually (no batch endpoint available yet)
            if shard_ids:
                try:
                    from app.convex_toolkit.api.shard_convex import query_shard
                    
                    # Query shards for the user, then filter to only the ones we want
                    # Use a reasonable limit to ensure we get all needed shards
                    limit = max(len(shard_ids), 1000)
                    wrapped_shards = await query_shard(
                        user_id=user_id,
                        limit=limit
                    )
                    
                    if wrapped_shards.success and wrapped_shards.data:
                        # Filter to only the shards we want
                        all_shards = wrapped_shards.data if isinstance(wrapped_shards.data, list) else []
                        wanted_shards = [s for s in all_shards if s.get("_id") in shard_ids]
                        
                        for shard in wanted_shards:
                            quote = shard.get("exact_quote", "")[:300] + "..." if len(shard.get("exact_quote", "")) > 300 else shard.get("exact_quote", "")
                            reveals = shard.get("what_it_reveals", "")[:200] + "..." if len(shard.get("what_it_reveals", "")) > 200 else shard.get("what_it_reveals", "")
                            
                            items.append({
                                "type": "shard",
                                "id": shard.get("_id"),
                                "title": f"Shard - {shard.get('dimension', 'Unknown Dimension')}",
                                "content": f"Quote: {quote}\nReveals: {reveals}",
                                "createdAt": shard.get("_creationTime", 0),
                                "updatedAt": shard.get("updatedAt", 0)
                            })
                except Exception as e:
                    logger.warning(f"[_fetch_project_items] Failed to fetch shards: {str(e)}")
            
            # Fetch files attached to project
            try:
                from app.convex_toolkit.api.file_convex import get_project_files
                files_result = await get_project_files(project_id, user_id)
                
                if files_result.success and files_result.data:
                    files = files_result.data if isinstance(files_result.data, list) else []
                    for file in files:
                        items.append({
                            "type": "file",
                            "id": file.get("_id"),
                            "title": file.get("originalFilename", "Untitled File"),
                            "content": f"File: {file.get('originalFilename')} ({file.get('contentType')}, {file.get('fileSize')} bytes) - {file.get('gcsUrl')}",
                            "gcsUrl": file.get("gcsUrl"),  # For backend download
                            "createdAt": file.get("_creationTime", 0),
                            "updatedAt": file.get("updatedAt", 0)
                        })
            except Exception as e:
                logger.warning(f"[_fetch_project_items] Failed to fetch files: {str(e)}")
            
            # Sort by most recent first
            items.sort(key=lambda x: x.get("updatedAt", 0), reverse=True)
            
            logger.debug(f"[_fetch_project_items] Successfully fetched {len(items)} project items")
            return items
            
        except Exception as e:
            logger.error(f"[_fetch_project_items] Error fetching project items: {str(e)}", exc_info=True)
            return []
    
    @staticmethod
    def _format_user_info_direct(user_data: Dict[str, Any]) -> str:
        """
        Format user information and crystal data into a structured text format for the agent context.
        
        Args:
            user_data: User and crystal information dictionary with format {"user": {...}, "crystals": {...}}
            
        Returns:
            Formatted text with user context and crystal data
        """
        if not user_data:
            return ""
        
        try:
            # User section
            user_section = ""
            user = user_data.get("user") if isinstance(user_data, dict) else None
            if user:
                user_section = (
                    f"User Info:\n"
                    f"  Name: {user.get('name', 'N/A')}\n"
                    f"  Email: {user.get('email', 'N/A')}\n"
                    f"  User ID: {user.get('userId', 'N/A')}\n\n"
                )
            else:
                user_section = "User Info: Not provided\n\n"

            # Cognitive field data section - use the enhanced cognitive field formatting
            cognitive_field_data = user_data.get("cognitive_fields") if isinstance(user_data, dict) else None
            if cognitive_field_data:
                # Use the CognitiveFieldService formatter with VERY generous max length (250k chars)
                # Aligned with the new context enrichment truncation system
                # Only truncates if cognitive field data is truly massive (e.g., 50+ fields with long descriptions)
                available_length = 250000 - len(user_section)
                field_formatted = CognitiveFieldService.format_cognitive_field_context("", cognitive_field_data, max_length=available_length)
                # Remove the empty input_text and user message header from cognitive field formatter
                field_formatted = field_formatted.replace("\n\n=== USER MESSAGE ===\n", "")
                return f"{user_section}{field_formatted}"
            else:
                # No cognitive field data available
                return f"{user_section}[No cognitive field data available - user may be new or have limited interaction history]"

        except Exception as e:
            logger.error(f"Error formatting user info: {str(e)}")
            return "[User Info: Error processing user data]"

    @staticmethod
    def build_enriched_agent_input(
        user_message: str,
        enrichment_result: Dict[str, Any],
        conversation_history: Optional[str] = None,
        additional_context: Optional[str] = None,
        include_vector_context: bool = True,
        include_shard_context: bool = True,
        include_project_items: bool = True
    ) -> str:
        """
        Build a complete agent input with all enriched context.
        
        Args:
            user_message: The user's message
            enrichment_result: Result from enrich_context()
            conversation_history: Optional conversation history
            additional_context: Any additional context specific to the agent
            include_vector_context: Whether to include vector search results
            include_shard_context: Whether to include shard search results
            include_project_items: Whether to include project items
            
        Returns:
            Formatted input string with all context for the agent
        """
        context_parts = []
        
        # Add enriched context (user info, vector search, shards, project items)
        enriched_context = context_formatter.format_enriched_context(
            enrichment_result,
            include_vector_context=include_vector_context,
            include_shard_context=include_shard_context,
            include_project_items=include_project_items
        )
        if enriched_context:
            context_parts.append(enriched_context)
        
        # Add conversation history
        if conversation_history:
            context_parts.append(f"=== CONVERSATION HISTORY ===\n{conversation_history}")
        
        # Add additional context
        if additional_context:
            context_parts.append(additional_context)
        
        # Add user message
        context_parts.append(f"=== USER MESSAGE ===\n{user_message}")
        
        return "\n\n".join(context_parts)


async def compute_engagement_score(
    user_id: str,
    conversation_id: str,
    assistant_message_index: int
) -> float:
    """
    Compute engagement score (0-1) based on user behavior AFTER assistant message.
    
    Uses simple pattern matching - NO LLM calls, NO user input required.
    
    Signals:
    - Conversation depth: Messages later in conversation get bonus (0-0.15)
      * Rewards sustained engagement throughout conversation
      * Index 0-1: no bonus, Index 10+: +0.15
    - User sent followup message? (base engagement: 0.4)
    - Followup was detailed (>50 chars)? (deeper engagement: +0.2-0.3)
    - Response was quick (<30s)? (momentum/relevance: +0.2)
    - No followup within 5min? (conversation ended: 0.2 + depth_bonus, max 0.5)
    - Conversation continued (multiple followups)? (sustained engagement: +0.1-0.3)
    
    Args:
        user_id: User ID
        conversation_id: Convex conversation ID
        assistant_message_index: Index of assistant message to evaluate
    
    Returns:
        float: 0-1 score (higher = better engagement)
    """
    from app.convex_toolkit.api.chat_convex import get_conversation_by_id
    
    try:
        # Get conversation from Convex
        conversation_result = await get_conversation_by_id(user_id, conversation_id)
        
        if not conversation_result.success:
            logger.warning(f"[EngagementScore] Failed to get conversation: {conversation_result.error}")
            return 0.5  # Neutral if we can't determine
        
        conversation = conversation_result.data if isinstance(conversation_result.data, dict) else {}
        messages = conversation.get("messages", [])
        
        # Validate index
        if assistant_message_index >= len(messages):
            logger.warning(f"[EngagementScore] Invalid message index {assistant_message_index} >= {len(messages)}")
            return 0.5
        
        assistant_msg = messages[assistant_message_index]
        assistant_timestamp = assistant_msg.get("timestamp", 0)
        
        # Look for next user message
        next_user_msg = None
        followup_count = 0
        
        for i in range(assistant_message_index + 1, len(messages)):
            msg = messages[i]
            if msg.get("role") == "user":
                if next_user_msg is None:
                    next_user_msg = msg
                followup_count += 1
        
        # Calculate conversation depth bonus
        # Messages later in conversation = sustained engagement
        # Scale: 0.0 at index 0-1, up to +0.15 at index 10+
        depth_bonus = min(0.15, assistant_message_index * 0.015)
        
        # No followup = low engagement, but still reward conversation depth
        if not next_user_msg:
            base_score = 0.2 + depth_bonus
            logger.debug(
                f"[EngagementScore] No followup after message {assistant_message_index} | "
                f"depth_bonus: {depth_bonus:.3f} | score: {base_score:.3f}"
            )
            return min(0.5, base_score)  # Cap at 0.5 for no followup
        
        # Start with base score for any followup
        score = 0.4
        
        # Add conversation depth bonus (messages later in conversation are more valuable)
        score += depth_bonus
        
        # Detailed response = deeper engagement (+0.2)
        content_length = len(next_user_msg.get("content", ""))
        if content_length > 50:
            score += 0.2
        elif content_length > 100:
            score += 0.3  # Very detailed
        
        # Quick response = momentum/relevance (+0.2)
        next_timestamp = next_user_msg.get("timestamp", 0)
        time_diff_ms = next_timestamp - assistant_timestamp
        if time_diff_ms > 0 and time_diff_ms < 30000:  # Less than 30 seconds
            score += 0.2
        
        # Longer conversation = sustained engagement (+0.1 per additional followup, max +0.3)
        if followup_count > 1:
            score += min(0.3, (followup_count - 1) * 0.1)
        
        # Clamp to 0-1
        final_score = max(0.0, min(1.0, score))
        
        logger.debug(
            f"[EngagementScore] conversation: {conversation_id} | "
            f"message: {assistant_message_index} | "
            f"depth_bonus: {depth_bonus:.3f} | "
            f"followups: {followup_count} | "
            f"content_length: {content_length} | "
            f"time_diff: {time_diff_ms}ms | "
            f"score: {final_score:.3f}"
        )
        
        return final_score
        
    except Exception as e:
        logger.error(f"[EngagementScore] Error computing score: {str(e)}", exc_info=True)
        return 0.5  # Neutral on error


# Create singleton instance
context_enrichment_service = ContextEnrichmentService()
