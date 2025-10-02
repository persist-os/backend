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
        include_user_info: bool = True
    ) -> Dict[str, Any]:
        """
        Enrich conversation context with user information and relevant content.
        
        Args:
            user_id: The user's ID
            user_message: The user's current message
            use_vector_search: Whether to search for relevant content
            vector_search_limit: Number of vector search results to fetch
            include_user_info: Whether to include user info and crystals
            
        Returns:
            Dictionary containing:
            - user_info_formatted: Formatted user info + crystals (empty string if not available)
            - vector_search_results: List of relevant content items (empty list if not used)
            - user_data_raw: Raw user data for custom formatting
            - enrichment_metadata: Metadata about what was fetched
        """
        result = {
            "user_info_formatted": "",
            "vector_search_results": [],
            "user_data_raw": None,
            "enrichment_metadata": {
                "user_info_fetched": False,
                "vector_search_performed": False,
                "crystal_count": 0,
                "shard_count": 0,
                "relevant_content_count": 0
            }
        }
        
        try:
            # Fetch user info and crystals
            if include_user_info:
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
                    
                    logger.info(f"[ContextEnrichment] Fetched user info for {user_id}")
                else:
                    logger.warning(f"[ContextEnrichment] No user data found for {user_id}")
            
            # Optionally perform vector search for relevant content
            if use_vector_search and user_message:
                try:
                    logger.info(
                        f"[ContextEnrichment] VECTOR SEARCH START - user: {user_id} | "
                        f"query_length: {len(user_message)} chars, limit: {vector_search_limit}"
                    )
                    
                    search_response = await search_similar_content(
                        user_id=user_id,
                        query=user_message,
                        content_types=["note", "crystal", "conversation"],  # Removed "project" - not supported by Convex validator
                        limit=vector_search_limit,
                        threshold=0.35,  # Lowered from 0.7 - was filtering out all results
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
                    logger.warning(
                        f"[ContextEnrichment] VECTOR SEARCH FAILED - user: {user_id} | "
                        f"Error: {str(e)}"
                    )
                    # Don't fail the whole enrichment if vector search fails
            elif not use_vector_search:
                logger.info(f"[ContextEnrichment] VECTOR SEARCH DISABLED - user: {user_id}")
            
            return result
            
        except Exception as e:
            logger.error(f"[ContextEnrichment] Failed to enrich context: {str(e)}")
            # Return empty result rather than failing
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


# Create singleton instance
context_enrichment_service = ContextEnrichmentService()

