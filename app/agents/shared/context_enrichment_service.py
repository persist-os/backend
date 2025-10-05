"""
Shared Context Enrichment Service

Provides user context enrichment for any agent type by fetching:
- User info and crystal data
- Relevant content via vector search (optional)
- Formatted context for agent consumption

This service is used by both chat and project discovery agents to ensure
consistent context quality across all conversation types.
"""

from typing import Dict, Any, Optional, List
import logging
from app.user_persona_toolkit.user_info_fetcher import get_user_info_and_crystals, format_user_info
from app.convex_toolkit.api.vector_search_convex import search_similar_content
from app.convex_toolkit.api.crystal_convex import search_shards_for_inline_writing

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
        shard_params: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Enrich conversation context with user information and relevant content.
        
        Uses two separate search strategies:
        1. Vector search for crystals, notes, conversations (semantic similarity)
        2. Convex search for shards (keyword/dimension/tag matching)
        
        Args:
            user_id: The user's ID
            user_message: The user's current message
            use_vector_search: Whether to perform vector search
            vector_search_limit: Number of vector search results to fetch
            vector_search_threshold: Minimum similarity score (0-1) for vector search
            content_types: Vector search content types (e.g. ["crystal", "note", "conversation"])
            include_user_info: Whether to include user info and crystals
            shard_params: Shard search parameters dict with keys:
                - limit: int (number of shards to fetch)
                - dimensions: List[str] or None (dimension filters)
                - tags: List[str] or None (tag filters)
                - keywords: List[str] or None (keyword filters)
                - min_confidence: str or None ("low", "medium", "high")
            
        Returns:
            Dictionary containing:
            - user_info_formatted: Formatted user info + crystals (empty string if not available)
            - vector_search_results: List of relevant content items (empty list if not used)
            - shard_results: List of shards from Convex search (empty list if not used)
            - user_data_raw: Raw user data for custom formatting
            - enrichment_metadata: Metadata about what was fetched (includes strategy params)
        """
        result = {
            "user_info_formatted": "",
            "vector_search_results": [],
            "shard_results": [],
            "user_data_raw": None,
            "enrichment_metadata": {
                "user_info_fetched": False,
                "vector_search_performed": False,
                "shard_search_performed": False,
                "crystal_count": 0,
                "shard_count": 0,
                "relevant_content_count": 0,
                "relevant_shard_count": 0,
                # MAB strategy params (populated if MAB selection used)
                "strategy_params": {
                    "threshold": vector_search_threshold,
                    "limit": vector_search_limit,
                    "content_types": content_types or ["note", "crystal", "conversation"],
                    "shard_params": shard_params
                }
            }
        }
        
        # === USER INFO FETCH (isolated - failure won't affect other searches) ===
        if include_user_info:
            try:
                logger.info(f"[ContextEnrichment] USER INFO START - user: {user_id}")
                user_data = await get_user_info_and_crystals(user_id)
                if user_data:
                    result["user_data_raw"] = user_data
                    result["user_info_formatted"] = format_user_info("", user_data)
                    result["enrichment_metadata"]["user_info_fetched"] = True
                    
                    # Track crystal data metrics
                    if user_data.get("crystals"):
                        crystals = user_data["crystals"]
                        result["enrichment_metadata"]["crystal_count"] = len(crystals.get("crystals", []))
                        result["enrichment_metadata"]["shard_count"] = len(crystals.get("shards", []))
                    
                    logger.info(f"[ContextEnrichment] USER INFO SUCCESS - user: {user_id}")
                else:
                    logger.warning(f"[ContextEnrichment] USER INFO EMPTY - user: {user_id} | No user data found")
            except Exception as e:
                logger.error(
                    f"[ContextEnrichment] USER INFO FAILED - user: {user_id} | "
                    f"Error: {str(e)}", 
                    exc_info=True
                )
                # Continue to other searches even if user info fails
        
        # === VECTOR SEARCH (isolated - failure won't affect shard search) ===
        if use_vector_search and user_message and vector_search_limit > 0:
            try:
                logger.info(
                    f"[ContextEnrichment] VECTOR SEARCH START - user: {user_id} | "
                    f"query_length: {len(user_message)} chars, limit: {vector_search_limit}"
                )
                
                # Use MAB-provided params or defaults (no shards in content_types!)
                # CRITICAL: Filter out "shard" - it's not a valid vector search type
                raw_content_types = content_types or ["note", "crystal", "conversation"]
                search_content_types = [ct for ct in raw_content_types if ct != "shard"]
                
                # If all types were filtered out, use defaults
                if not search_content_types:
                    search_content_types = ["note", "crystal", "conversation"]
                    logger.warning(
                        f"[ContextEnrichment] All content types filtered out (contained only 'shard'), "
                        f"using defaults: {search_content_types}"
                    )
                
                search_response = await search_similar_content(
                    user_id=user_id,
                    query=user_message,
                    content_types=search_content_types,
                    limit=vector_search_limit,
                    threshold=vector_search_threshold,
                    include_metadata=True
                )
                
                # DEBUG: Log the complete response structure
                logger.info(
                    f"[ContextEnrichment] VECTOR SEARCH RAW RESPONSE - user: {user_id} | "
                    f"Type: {type(search_response).__name__} | "
                    f"Success: {getattr(search_response, 'success', 'NO_ATTR')} | "
                    f"Data type: {type(getattr(search_response, 'data', None)).__name__} | "
                    f"Data content: {str(getattr(search_response, 'data', None))[:200]} | "
                    f"Error: {getattr(search_response, 'error', 'NO_ERROR')}"
                )
                
                # Check if vector search succeeded
                if hasattr(search_response, 'success') and search_response.success and hasattr(search_response, 'data') and search_response.data:
                    # Ensure data is a list before processing
                    if isinstance(search_response.data, list):
                        result["vector_search_results"] = search_response.data
                        result["enrichment_metadata"]["vector_search_performed"] = True
                        result["enrichment_metadata"]["relevant_content_count"] = len(search_response.data)
                        
                        # Log types of content found
                        content_types_found = {}
                        for item in search_response.data:
                            if isinstance(item, dict):
                                ctype = item.get("content_type", "unknown")
                                content_types_found[ctype] = content_types_found.get(ctype, 0) + 1
                        
                        logger.info(
                            f"[ContextEnrichment] VECTOR SEARCH SUCCESS - user: {user_id} | "
                            f"Found {len(search_response.data)} items | Types: {dict(content_types_found)}"
                        )
                    else:
                        logger.warning(
                            f"[ContextEnrichment] VECTOR SEARCH DATA TYPE ERROR - user: {user_id} | "
                            f"Expected list, got {type(search_response.data).__name__}: {str(search_response.data)[:100]}"
                        )
                else:
                    # Either failed, or no data returned
                    error_msg = getattr(search_response, 'error', 'No relevant content found')
                    logger.info(
                        f"[ContextEnrichment] VECTOR SEARCH EMPTY/FAILED - user: {user_id} | "
                        f"Reason: {error_msg}"
                    )
                        
            except Exception as e:
                logger.error(
                    f"[ContextEnrichment] VECTOR SEARCH FAILED - user: {user_id} | "
                    f"Error: {str(e)}",
                    exc_info=True
                )
                # Continue to shard search even if vector search fails
        elif not use_vector_search:
            logger.info(f"[ContextEnrichment] VECTOR SEARCH DISABLED - user: {user_id}")
        
        # === SHARD SEARCH (isolated - independent of vector search) ===
        if shard_params and shard_params.get("limit", 0) > 0:
            try:
                logger.info(
                    f"[ContextEnrichment] SHARD SEARCH START - user: {user_id} | "
                    f"limit: {shard_params.get('limit')} | "
                    f"min_confidence: {shard_params.get('min_confidence', 'any')}"
                )
                
                shard_results = await search_shards_for_inline_writing(
                        user_id=user_id,
                        dimensions=shard_params.get("dimensions"),
                        tags=shard_params.get("tags"),
                        keywords=shard_params.get("keywords"),
                        min_confidence=shard_params.get("min_confidence"),
                    limit=shard_params.get("limit", 10)
                )
                
                if shard_results:
                    result["shard_results"] = shard_results
                    result["enrichment_metadata"]["shard_search_performed"] = True
                    result["enrichment_metadata"]["relevant_shard_count"] = len(shard_results)
                    
                    logger.info(
                        f"[ContextEnrichment] SHARD SEARCH SUCCESS - user: {user_id} | "
                        f"Found {len(shard_results)} shards"
                    )
                else:
                    logger.info(f"[ContextEnrichment] SHARD SEARCH EMPTY - user: {user_id}")
                        
            except Exception as e:
                logger.error(
                    f"[ContextEnrichment] SHARD SEARCH FAILED - user: {user_id} | "
                    f"Error: {str(e)}",
                    exc_info=True
                )
                # Return partial results even if shard search fails
        elif not shard_params or shard_params.get("limit", 0) == 0:
            logger.info(f"[ContextEnrichment] SHARD SEARCH DISABLED - user: {user_id}")
        
        # === RETURN RESULTS (whatever succeeded) ===
        logger.info(
            f"[ContextEnrichment] COMPLETE - user: {user_id} | "
            f"user_info: {result['enrichment_metadata']['user_info_fetched']}, "
            f"vector: {result['enrichment_metadata']['vector_search_performed']}, "
            f"shards: {result['enrichment_metadata']['shard_search_performed']}"
        )
        return result
    
    @staticmethod
    def format_vector_search_context(
        vector_results: List[Dict[str, Any]], 
        max_items: int = 5,
        max_length_per_item: int = 300
    ) -> str:
        """
        Format vector search results into readable context for agents.
        
        Args:
            vector_results: List of vector search result items
            max_items: Maximum number of items to include
            max_length_per_item: Max characters per item content
            
        Returns:
            Formatted string with relevant content context
        """
        if not vector_results:
            return ""
        
        context_parts = ["=== RELEVANT CONTEXT FROM YOUR HISTORY ===\n"]
        
        for idx, item in enumerate(vector_results[:max_items], 1):
            content_type = item.get("content_type", "unknown")
            title = item.get("title", "Untitled")
            content = item.get("content", "")
            
            # Truncate long content
            if len(content) > max_length_per_item:
                content = content[:max_length_per_item] + "..."
            
            context_parts.append(f"{idx}. [{content_type.upper()}] {title}")
            context_parts.append(f"   {content}\n")
        
        return "\n".join(context_parts)
    
    @staticmethod
    def build_enriched_agent_input(
        user_message: str,
        enrichment_result: Dict[str, Any],
        conversation_history: Optional[str] = None,
        additional_context: Optional[str] = None,
        include_vector_context: bool = True
    ) -> str:
        """
        Build a complete agent input with all enriched context.
        
        Args:
            user_message: The user's message
            enrichment_result: Result from enrich_context()
            conversation_history: Optional conversation history
            additional_context: Any additional context specific to the agent
            include_vector_context: Whether to include vector search results
            
        Returns:
            Formatted input string with all context for the agent
        """
        context_parts = []
        
        # Add user info and crystals
        if enrichment_result.get("user_info_formatted"):
            context_parts.append(enrichment_result["user_info_formatted"])
        
        # Add vector search context
        if include_vector_context and enrichment_result.get("vector_search_results"):
            vector_context = ContextEnrichmentService.format_vector_search_context(
                enrichment_result["vector_search_results"]
            )
            if vector_context:
                context_parts.append(vector_context)
        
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
    - User sent followup message? (base engagement)
    - Followup was detailed (>50 chars)? (deeper engagement)
    - Response was quick (<30s)? (momentum/relevance)
    - No followup within 5min? (conversation ended)
    - Conversation continued (multiple followups)? (sustained engagement)
    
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
        
        # No followup = low engagement
        if not next_user_msg:
            logger.info(f"[EngagementScore] No followup message after assistant message {assistant_message_index}")
            return 0.2
        
        # Start with base score for any followup
        score = 0.4
        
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
        
        logger.info(
            f"[EngagementScore] conversation: {conversation_id} | "
            f"message: {assistant_message_index} | "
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

