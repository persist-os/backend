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
from app.services.context_cache_service import context_cache_service
from app.agents.shared.context_formatter import context_formatter
from app.agents.shared_services import record_cognitive_field_episode
from app.rate_limiter.redis_client import get_redis_client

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
        project_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Enrich conversation context with user information and relevant content.
        
        Uses vector search for all content types (crystals, notes, conversations, shards, stardust)
        with semantic similarity matching.
        
        Args:
            user_id: The user's ID
            user_message: The user's current message
            use_vector_search: Whether to perform vector search
            vector_search_limit: Number of vector search results to fetch
            vector_search_threshold: Minimum similarity score (0-1) for vector search
            content_types: Vector search content types (e.g. ["crystal", "note", "conversation", "shard", "stardust"])
            include_user_info: Whether to include user info and crystals
            project_id: Optional project ID to fetch attached items for
            
        Returns:
            Dictionary containing:
            - user_info_formatted: Formatted user info + crystals (empty string if not available)
            - vector_search_results: List of relevant content items (empty list if not used)
            - project_items: List of project items (empty list if not used)
            - project_fingerprint: Full project fingerprint dict (None if not available)
            - user_data_raw: Raw user data for custom formatting
            - enrichment_metadata: Metadata about what was fetched (includes strategy params)
        """
        result = {
            "user_info_formatted": "",
            "vector_search_results": [],
            "shard_results": [],
            "cognitive_field_results": [],
            "project_items": [],
            "project_fingerprint": None,
            "user_data_raw": None,
            "enrichment_metadata": {
                "user_info_fetched": False,
                "vector_search_performed": False,
                "shard_search_performed": False,
                "project_items_fetched": False,
                "project_fingerprint_fetched": False,
                "crystal_count": 0,
                "shard_count": 0,
                "relevant_content_count": 0,
                "project_items_count": 0,
                # MAB strategy params (populated if MAB selection used)
                "strategy_params": {
                    "threshold": vector_search_threshold,
                    "limit": vector_search_limit,
                    "content_types": content_types or ["note", "cognitive_field", "conversation", "shard", "stardust"],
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
                logger.debug(f"[ContextEnrichment] Fetching user info - user: {user_id}")
                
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
                logger.debug(f"[ContextEnrichment] Fetching vector search - user: {user_id}")
                
                # Use provided content types or default to all searchable types including shards and stardust
                search_content_types = content_types or ["note", "cognitive_field", "conversation", "shard", "stardust"]
                
                # Define fetch function for cache
                async def do_vector_search():
                    return await search_similar_content(
                        user_id=user_id,
                        query=user_message,
                        content_types=search_content_types,
                        limit=vector_search_limit,
                        threshold=vector_search_threshold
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
        
        # Launch all fetches in parallel
        logger.debug(f"[ContextEnrichment] Starting parallel fetches - user: {user_id}")
        user_data, vector_response = await asyncio.gather(
            fetch_user_info(),
            fetch_vector_search(),
            return_exceptions=True
        )
        logger.debug(f"[ContextEnrichment] Parallel fetches complete - user: {user_id}")
        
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
            
            logger.debug(f"[ContextEnrichment] User info processed - user: {user_id}")
        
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
        
        # === PROJECT DATA FETCH (fingerprint + items) ===
        if project_id:
            # Fetch fingerprint and items in parallel
            async def fetch_fingerprint():
                """Fetch project fingerprint"""
                try:
                    logger.debug(f"[ContextEnrichment] Fetching project fingerprint - project: {project_id}")
                    from app.convex_toolkit.api.project_fingerprint import get_fingerprint_by_project
                    return await get_fingerprint_by_project(project_id)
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
            
            # Fetch in parallel for speed
            logger.debug(f"[ContextEnrichment] Starting parallel project data fetch - project: {project_id}")
            fingerprint, project_items = await asyncio.gather(
                fetch_fingerprint(),
                fetch_items(),
                return_exceptions=True
            )
            
            # Process fingerprint
            if isinstance(fingerprint, Exception):
                logger.error(f"[ContextEnrichment] Fingerprint task failed: {str(fingerprint)}", exc_info=fingerprint)
                fingerprint = None
            
            if fingerprint:
                result["project_fingerprint"] = fingerprint
                result["enrichment_metadata"]["project_fingerprint_fetched"] = True
                logger.debug(f"[ContextEnrichment] Project fingerprint fetched - project: {project_id}")
            
            # Process project items
            if isinstance(project_items, Exception):
                logger.error(f"[ContextEnrichment] Project items task failed: {str(project_items)}", exc_info=project_items)
                project_items = None
            
                if project_items:
                    result["project_items"] = project_items
                    result["enrichment_metadata"]["project_items_fetched"] = True
                    result["enrichment_metadata"]["project_items_count"] = len(project_items)
                    logger.debug(f"[ContextEnrichment] Project items processed - Found {len(project_items)} items")
        
        # Add chaos injection to enriched context
        try:
            from app.agents.chaos_engine.chaos_engine_service import chaos_engine_service
            chaos_insight = await chaos_engine_service.get_chaos_for_agent(user_id)
            if chaos_insight:
                result["chaos_insight"] = chaos_insight
                result["enrichment_metadata"]["chaos_injected"] = True
                logger.debug(f"[ContextEnrichment] Injected chaos insight for user {user_id}")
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
                redis_client = await get_redis_client()
                if redis_client:
                    await redis_client.sadd("cognitive_field:merge:candidates", user_id)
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
            
            # Extract item IDs from project
            note_ids = project.get('noteIds', [])[:50]  # Limit to 50 most recent
            conversation_ids = project.get('conversationIds', [])[:50]
            crystal_ids = project.get('crystalIds', [])[:50]
            shard_ids = project.get('shardIds', [])[:50]
            
            logger.debug(
                f"[_fetch_project_items] Project {project_id} has "
                f"{len(note_ids)} notes, {len(conversation_ids)} conversations, "
                f"{len(crystal_ids)} crystals, {len(shard_ids)} shards"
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
            
            # Fetch conversations using toolkit function
            if conversation_ids:
                try:
                    from app.convex_toolkit.api.chat_convex import get_multiple_conversations
                    conversations_result = await get_multiple_conversations(conversation_ids, user_id)
                    
                    # Ensure conversations_result is a dict
                    if isinstance(conversations_result, dict) and conversations_result.get("success"):
                        for conv in conversations_result.get("conversations", []):
                            # Get last 3 messages for context
                            messages = conv.get("messages", [])
                            recent_messages = messages[-3:] if len(messages) > 3 else messages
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
                    else:
                        logger.warning(f"[_fetch_project_items] Conversations result is not a dict or failed: {type(conversations_result)}")
                except Exception as e:
                    logger.warning(f"[_fetch_project_items] Failed to fetch conversations: {str(e)}")
            
            # Fetch crystals using toolkit function
            if crystal_ids:
                try:
                    from app.convex_toolkit.api.crystal_convex import get_batch_crystal_data
                    crystals_result = await get_batch_crystal_data(
                        user_id=user_id,
                        crystal_ids=crystal_ids,
                        include_shards=False,
                        include_related=False
                    )
                    
                    if crystals_result.success and crystals_result.data:
                        crystal_data = crystals_result.data.get("crystals", {})
                        for crystal_id, crystal in crystal_data.items():
                            if crystal:
                                items.append({
                                    "type": "crystal",
                                    "id": crystal.get("_id"),
                                    "title": crystal.get("name", "Unnamed Crystal"),
                                    "content": f"Type: {crystal.get('crystal_type', 'unknown')}\nDimension: {crystal.get('dimension', 'unknown')}\nDescription: {crystal.get('description', 'No description')}",
                                    "createdAt": crystal.get("_creationTime", 0),
                                    "updatedAt": crystal.get("updatedAt", 0)
                                })
                except Exception as e:
                    logger.warning(f"[_fetch_project_items] Failed to fetch crystals: {str(e)}")
            
            # Fetch shards individually (no batch endpoint available yet)
            if shard_ids:
                try:
                    from app.convex_toolkit.convex_response_handler import unwrap_convex_response
                    
                    # Use getCrystalData with filters for shards
                    raw_shards_result = await call_convex_api(
                        path="api/crystal/query",
                        method="POST",
                        args={
                            "userId": user_id,
                            "table": "crystal_shards",
                            "limit": len(shard_ids)
                        }
                    )
                    
                    # Use response handler to unwrap the response
                    wrapped_shards = unwrap_convex_response(raw_shards_result, context="fetch_project_shards")
                    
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
        
        if not conversation_result.get("success"):
            logger.warning(f"[EngagementScore] Failed to get conversation: {conversation_result.get('error')}")
            return 0.5  # Neutral if we can't determine
        
        conversation = conversation_result.get("conversation", {})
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
