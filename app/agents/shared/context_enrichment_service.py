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
from app.convex_toolkit.api.projects import get_project_by_id
from app.convex_toolkit.api.base import call_convex_api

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
        shard_params: Optional[Dict[str, Any]] = None,
        project_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Enrich conversation context with user information and relevant content.
        
        Uses three separate search strategies:
        1. Vector search for crystals, notes, conversations (semantic similarity)
        2. Convex search for shards (keyword/dimension/tag matching)
        3. Project items fetch (if project_id provided)
        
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
            project_id: Optional project ID to fetch attached items for
            
        Returns:
            Dictionary containing:
            - user_info_formatted: Formatted user info + crystals (empty string if not available)
            - vector_search_results: List of relevant content items (empty list if not used)
            - shard_results: List of shards from Convex search (empty list if not used)
            - project_items: List of project items (empty list if not used)
            - user_data_raw: Raw user data for custom formatting
            - enrichment_metadata: Metadata about what was fetched (includes strategy params)
        """
        result = {
            "user_info_formatted": "",
            "vector_search_results": [],
            "shard_results": [],
            "project_items": [],
            "user_data_raw": None,
            "enrichment_metadata": {
                "user_info_fetched": False,
                "vector_search_performed": False,
                "shard_search_performed": False,
                "project_items_fetched": False,
                "crystal_count": 0,
                "shard_count": 0,
                "relevant_content_count": 0,
                "relevant_shard_count": 0,
                "project_items_count": 0,
                # MAB strategy params (populated if MAB selection used)
                "strategy_params": {
                    "threshold": vector_search_threshold,
                    "limit": vector_search_limit,
                    "content_types": content_types or ["note", "crystal", "conversation"],
                    "shard_params": shard_params,
                    "project_id": project_id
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
                # Check if all filter params are None - if so, use fallback to get recent shards
                dimensions = shard_params.get("dimensions")
                tags = shard_params.get("tags")
                keywords = shard_params.get("keywords")
                min_confidence = shard_params.get("min_confidence")
                limit = shard_params.get("limit", 10)
                
                has_filters = bool(dimensions or tags or keywords or min_confidence)
                
                logger.info(
                    f"[ContextEnrichment] SHARD SEARCH START - user: {user_id} | "
                    f"limit: {limit} | "
                    f"dimensions: {dimensions} | "
                    f"tags: {tags} | "
                    f"keywords: {keywords} | "
                    f"min_confidence: {min_confidence or 'any'} | "
                    f"has_filters: {has_filters}"
                )
                
                # If no filters specified, get recent shards directly from user crystal data
                # This is more reliable than searching with all-None params
                if not has_filters:
                    logger.info(
                        f"[ContextEnrichment] No shard filters specified, fetching recent shards from user data"
                    )
                    # Shards are already in user_data_raw from the user info fetch
                    user_data = result.get("user_data_raw")
                    if user_data and user_data.get("crystals"):
                        recent_shards = user_data["crystals"].get("shards", [])[:limit]
                        if recent_shards:
                            result["shard_results"] = recent_shards
                            result["enrichment_metadata"]["shard_search_performed"] = True
                            result["enrichment_metadata"]["relevant_shard_count"] = len(recent_shards)
                            logger.info(
                                f"[ContextEnrichment] SHARD SEARCH SUCCESS (recent) - user: {user_id} | "
                                f"Found {len(recent_shards)} recent shards"
                            )
                        else:
                            logger.info(f"[ContextEnrichment] No recent shards available - user: {user_id}")
                    else:
                        logger.warning(f"[ContextEnrichment] No crystal data available for recent shards - user: {user_id}")
                else:
                    # Use filtered search when specific criteria provided
                    shard_results = await search_shards_for_inline_writing(
                        user_id=user_id,
                        dimensions=dimensions,
                        tags=tags,
                        keywords=keywords,
                        min_confidence=min_confidence,
                        limit=limit
                    )
                    
                    if shard_results:
                        result["shard_results"] = shard_results
                        result["enrichment_metadata"]["shard_search_performed"] = True
                        result["enrichment_metadata"]["relevant_shard_count"] = len(shard_results)
                        
                        logger.info(
                            f"[ContextEnrichment] SHARD SEARCH SUCCESS (filtered) - user: {user_id} | "
                            f"Found {len(shard_results)} shards"
                        )
                    else:
                        logger.info(
                            f"[ContextEnrichment] SHARD SEARCH EMPTY (filtered) - user: {user_id} | "
                            f"No shards matched filters"
                        )
                        
            except Exception as e:
                logger.error(
                    f"[ContextEnrichment] SHARD SEARCH FAILED - user: {user_id} | "
                    f"Error: {str(e)}",
                    exc_info=True
                )
                # Return partial results even if shard search fails
        elif not shard_params or shard_params.get("limit", 0) == 0:
            logger.info(f"[ContextEnrichment] SHARD SEARCH DISABLED - user: {user_id}")
        
        # === PROJECT ITEMS FETCH (isolated - failure won't affect other searches) ===
        if project_id:
            try:
                logger.info(f"[ContextEnrichment] PROJECT ITEMS START - user: {user_id} | project: {project_id}")
                
                project_items = await ContextEnrichmentService._fetch_project_items(user_id, project_id)
                if project_items:
                    result["project_items"] = project_items
                    result["enrichment_metadata"]["project_items_fetched"] = True
                    result["enrichment_metadata"]["project_items_count"] = len(project_items)
                    
                    logger.info(
                        f"[ContextEnrichment] PROJECT ITEMS SUCCESS - user: {user_id} | "
                        f"Found {len(project_items)} items"
                    )
                else:
                    logger.info(f"[ContextEnrichment] PROJECT ITEMS EMPTY - user: {user_id} | No items found")
                    
            except Exception as e:
                logger.error(
                    f"[ContextEnrichment] PROJECT ITEMS FAILED - user: {user_id} | "
                    f"Error: {str(e)}",
                    exc_info=True
                )
                # Continue without project items rather than failing the whole enrichment
        else:
            logger.info(f"[ContextEnrichment] PROJECT ITEMS DISABLED - user: {user_id} | No project_id provided")
        
        # === RETURN RESULTS (whatever succeeded) ===
        logger.info(
            f"[ContextEnrichment] COMPLETE - user: {user_id} | "
            f"user_info: {result['enrichment_metadata']['user_info_fetched']}, "
            f"vector: {result['enrichment_metadata']['vector_search_performed']}, "
            f"shards: {result['enrichment_metadata']['shard_search_performed']}, "
            f"project_items: {result['enrichment_metadata']['project_items_fetched']}"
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
            
            logger.info(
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
            
            logger.info(f"[_fetch_project_items] Successfully fetched {len(items)} project items")
            return items
            
        except Exception as e:
            logger.error(f"[_fetch_project_items] Error fetching project items: {str(e)}", exc_info=True)
            return []
    
    @staticmethod
    def format_crystals_for_context(crystals: List[Dict[str, Any]], max_items: Optional[int] = None) -> str:
        """
        Format crystal data with FULL rich metadata for agent context.
        
        Includes: type, confidence, evidence strength, observations, timeline, evolution,
        behavioral implications, interaction guidance, relationships, and usage patterns.
        
        Args:
            crystals: List of crystal objects with full metadata
            max_items: Maximum number of crystals to format (None = all)
            
        Returns:
            Beautifully formatted string with complete crystal metadata
        """
        if not crystals:
            return ""
        
        effective_max = max_items if max_items is not None else len(crystals)
        context_parts = ["=== 💎 BEHAVIORAL CRYSTALS (Established Patterns) ==="]
        context_parts.append("These are well-established behavioral patterns with strong evidence:\n")
        
        for idx, crystal in enumerate(crystals[:effective_max], 1):
            # Header with name and type
            name = crystal.get("name", "Unnamed Pattern")
            crystal_type = crystal.get("crystal_type", "pattern")
            context_parts.append(f"{idx}. {name} ({crystal_type})")
            
            # Confidence & Evidence Metrics
            confidence = crystal.get("confidence_score", "unknown")
            evidence = crystal.get("evidence_strength", "unknown")
            consistency = crystal.get("consistency_rating", "unknown")
            obs_count = crystal.get("observation_count", 0)
            time_span = crystal.get("time_span_days", 0)
            
            context_parts.append(
                f"   📊 Confidence: {confidence} | Evidence: {evidence} | Consistency: {consistency} | "
                f"Observations: {obs_count} | Span: {time_span} days"
            )
            
            # Usage & Activity Metrics
            usage_count = crystal.get("usage_count", 0)
            usage_freq = crystal.get("usage_frequency", 0)
            last_used_ts = crystal.get("last_used")
            if last_used_ts:
                from datetime import datetime
                last_used_str = datetime.fromtimestamp(last_used_ts / 1000).strftime("%Y-%m-%d")
                context_parts.append(f"   🔄 Used: {usage_count} times | Frequency: {usage_freq:.2f} | Last: {last_used_str}")
            
            # Stability & Evolution
            stability = crystal.get("stability_trend", "unknown")
            last_evolution_ts = crystal.get("last_evolution")
            evolution_history = crystal.get("evolution_history", [])
            if last_evolution_ts:
                from datetime import datetime
                last_evo_str = datetime.fromtimestamp(last_evolution_ts / 1000).strftime("%Y-%m-%d")
                context_parts.append(
                    f"   📈 Stability: {stability} | Last Evolution: {last_evo_str} | "
                    f"Evolution Events: {len(evolution_history)}"
                )
            
            # Dimensions
            primary_dim = crystal.get("dimension", "unknown")
            secondary_dims = crystal.get("secondary_dimensions", [])
            if secondary_dims:
                context_parts.append(f"   🎯 Dimensions: {primary_dim} + [{', '.join(secondary_dims)}]")
            else:
                context_parts.append(f"   🎯 Dimension: {primary_dim}")
            
            # Core Insight
            core_insight = crystal.get("core_insight", "")
            if core_insight:
                context_parts.append(f"   💡 Core Insight: {core_insight}")
            
            # Supporting Quotes (3 max for brevity)
            quotes = crystal.get("supporting_quotes", [])
            if quotes:
                context_parts.append("   💬 Key Quotes:")
                for quote in quotes[:3]:
                    context_parts.append(f"      • \"{quote}\"")
                if len(quotes) > 3:
                    context_parts.append(f"      ... and {len(quotes) - 3} more quotes")
            
            # Behavioral Implications
            implications = crystal.get("behavioral_implications", [])
            if implications:
                context_parts.append("   🎯 Behavioral Implications:")
                for impl in implications:
                    context_parts.append(f"      • {impl}")
            
            # Interaction Guidance
            guidance = crystal.get("interaction_guidance", [])
            if guidance:
                context_parts.append("   🤝 Interaction Guidance:")
                for guide in guidance:
                    context_parts.append(f"      • {guide}")
            
            # Relationships
            related = crystal.get("related_crystals", [])
            conflicting = crystal.get("conflicting_crystals", [])
            if related or conflicting:
                context_parts.append("   🔗 Relationships:")
                if related:
                    context_parts.append(f"      ↔ Related to {len(related)} other patterns")
                if conflicting:
                    context_parts.append(f"      ⚠ Conflicts with {len(conflicting)} patterns")
            
            # Detailed Analysis (if available)
            detailed = crystal.get("detailed_analysis", "")
            if detailed:
                # Truncate if very long
                if len(detailed) > 500:
                    detailed = detailed[:500] + "..."
                context_parts.append(f"   📝 Analysis: {detailed}")
            
            context_parts.append("")  # Spacing between crystals
        
        return "\n".join(context_parts)
    
    @staticmethod
    def format_vector_search_context(
        vector_results: List[Dict[str, Any]], 
        max_items: Optional[int] = None,
        max_length_per_item: Optional[int] = None
    ) -> str:
        """
        Format vector search results into readable context for agents.
        
        Uses intelligent, generous truncation that preserves almost all data.
        Only truncates individual items if they're unreasonably long (>10k chars).
        Overall budget management happens in format_enriched_context().
        
        Args:
            vector_results: List of vector search result items
            max_items: Maximum number of items (None = all items, recommended)
            max_length_per_item: Max chars per item (None = 10k default, very generous)
            
        Returns:
            Formatted string with relevant content context
        """
        if not vector_results:
            return ""
        
        # Use generous defaults - only truncate extreme cases
        effective_max_items = max_items if max_items is not None else len(vector_results)
        effective_max_length = max_length_per_item if max_length_per_item is not None else 10000
        
        context_parts = ["=== RELEVANT CONTEXT FROM YOUR HISTORY ===\n"]
        
        for idx, item in enumerate(vector_results[:effective_max_items], 1):
            # Handle both camelCase (from Convex) and snake_case (legacy) field names
            content_type = item.get("contentType") or item.get("content_type", "unknown")
            title = item.get("title", "Untitled")
            content = item.get("content", "")
            
            # Only truncate if content is unreasonably long (>10k chars)
            if len(content) > effective_max_length:
                content = content[:effective_max_length] + "... [truncated]"
            
            context_parts.append(f"{idx}. [{content_type.upper()}] {title}")
            context_parts.append(f"   {content}\n")
        
        return "\n".join(context_parts)
    
    @staticmethod
    def format_shard_context(
        shard_results: List[Dict[str, Any]], 
        max_items: Optional[int] = None,
        max_length_per_item: Optional[int] = None
    ) -> str:
        """
        Format shard search results with FULL rich metadata for agent context.
        
        Includes: confidence, extraction method, source type, emotional/linguistic weights,
        specificity, context, significance, relationships, and usage patterns.
        
        Args:
            shard_results: List of shard search result items
            max_items: Maximum number of items (None = all items, recommended)
            max_length_per_item: Max chars per shard quote (None = 8k default)
            
        Returns:
            Beautifully formatted string with complete shard metadata
        """
        if not shard_results:
            return ""
        
        # Use generous defaults - preserve full quotes
        effective_max_items = max_items if max_items is not None else len(shard_results)
        effective_max_length = max_length_per_item if max_length_per_item is not None else 8000
        
        context_parts = ["=== ✨ RECENT SHARDS (Fresh Insights) ==="]
        context_parts.append("These are recent observations with raw user quotes and rich context:\n")
        
        for idx, shard in enumerate(shard_results[:effective_max_items], 1):
            # Header with dimension
            dimension = shard.get("dimension", "unknown")
            context_parts.append(f"{idx}. [{dimension.upper()}]")
            
            # Quality & Metadata Indicators
            confidence = shard.get("confidence_level", "unknown")
            emotional_weight = shard.get("emotional_weight", "neutral")
            linguistic_intensity = shard.get("linguistic_intensity", "moderate")
            specificity = shard.get("specificity", "specific")
            
            # Create compact quality indicator line with emojis
            quality_indicators = []
            quality_indicators.append(f"📊 {confidence} confidence")
            if emotional_weight != "neutral":
                quality_indicators.append(f"💭 {emotional_weight} emotion")
            if linguistic_intensity != "weak":
                quality_indicators.append(f"🗣️ {linguistic_intensity} intensity")
            quality_indicators.append(f"🎯 {specificity}")
            
            context_parts.append(f"   {' | '.join(quality_indicators)}")
            
            # Extract quote (with truncation if needed)
            quote = shard.get("exact_quote", "")
            if len(quote) > effective_max_length:
                quote = quote[:effective_max_length] + "... [truncated]"
            context_parts.append(f"   💬 Quote: \"{quote}\"")
            
            # Context (situation + temporal)
            situation_context = shard.get("situation_context", "")
            temporal_context = shard.get("temporal_context", "")
            if situation_context or temporal_context:
                context_parts.append("   🔍 Context:")
                if situation_context:
                    context_parts.append(f"      Situation: {situation_context}")
                if temporal_context:
                    context_parts.append(f"      When: {temporal_context}")
            
            # What it reveals (insight)
            reveals = shard.get("what_it_reveals", "")
            if reveals:
                context_parts.append(f"   🔎 Reveals: {reveals}")
            
            # Why it's significant
            significance = shard.get("why_significant", "")
            if significance:
                context_parts.append(f"   ⭐ Significance: {significance}")
            
            # Source & Extraction Metadata
            source_type = shard.get("source_type", "unknown")
            extraction_method = shard.get("extraction_method", "unknown")
            recency_weight = shard.get("recency_weight", "unknown")
            
            source_parts = []
            if source_type != "unknown":
                source_parts.append(f"from {source_type}")
            if extraction_method != "unknown":
                source_parts.append(f"via {extraction_method}")
            if recency_weight != "unknown":
                source_parts.append(f"({recency_weight})")
            
            if source_parts:
                context_parts.append(f"   📋 Source: {' '.join(source_parts)}")
            
            # Relationships & Connections
            connects_to = shard.get("connects_to", [])
            contradicts = shard.get("contradicts", [])
            reinforces = shard.get("reinforces", [])
            
            if connects_to or contradicts or reinforces:
                context_parts.append("   🔗 Relationships:")
                if connects_to:
                    context_parts.append(f"      ↔ Connects to {len(connects_to)} other shards")
                if reinforces:
                    context_parts.append(f"      ✓ Reinforces {len(reinforces)} shards")
                if contradicts:
                    context_parts.append(f"      ⚠ Contradicts {len(contradicts)} shards")
            
            # Usage & Activity
            ref_count = shard.get("reference_count", 0)
            last_ref_ts = shard.get("last_referenced")
            shard_status = shard.get("shard_status", "unknown")
            used_in_crystal = shard.get("used_in_crystal_id")
            
            usage_parts = []
            if ref_count > 0:
                usage_parts.append(f"Referenced {ref_count} times")
            if last_ref_ts:
                from datetime import datetime
                last_ref_str = datetime.fromtimestamp(last_ref_ts / 1000).strftime("%Y-%m-%d")
                usage_parts.append(f"Last: {last_ref_str}")
            if shard_status != "unknown":
                usage_parts.append(f"Status: {shard_status}")
            if used_in_crystal:
                usage_parts.append("✨ Crystallized")
            
            if usage_parts:
                context_parts.append(f"   🔄 Usage: {' | '.join(usage_parts)}")
            
            context_parts.append("")  # Spacing between shards
        
        return "\n".join(context_parts)
    
    @staticmethod
    def format_project_items_context(
        project_items: List[Dict[str, Any]], 
        max_items: Optional[int] = None,
        max_length_per_item: Optional[int] = None
    ) -> str:
        """
        Format project items into readable context for agents.
        
        Args:
            project_items: List of project items with type, title, content, etc.
            max_items: Maximum number of items (None = all items)
            max_length_per_item: Max chars per item (None = 2000 default)
            
        Returns:
            Formatted string with project items context
        """
        if not project_items:
            return ""
        
        # Use generous defaults - preserve most content
        effective_max_items = max_items if max_items is not None else len(project_items)
        effective_max_length = max_length_per_item if max_length_per_item is not None else 2000
        
        context_parts = ["=== 📁 PROJECT ITEMS (Attached Content) ==="]
        context_parts.append("These are items attached to this project:\n")
        
        for idx, item in enumerate(project_items[:effective_max_items], 1):
            item_type = item.get("type", "unknown")
            title = item.get("title", "Untitled")
            content = item.get("content", "")
            
            # Truncate content if needed
            if len(content) > effective_max_length:
                content = content[:effective_max_length] + "... [truncated]"
            
            # Format based on type
            if item_type == "note":
                context_parts.append(f"{idx}. 📝 [NOTE] {title}")
            elif item_type == "conversation":
                context_parts.append(f"{idx}. 💬 [CONVERSATION] {title}")
            elif item_type == "crystal":
                context_parts.append(f"{idx}. 💎 [CRYSTAL] {title}")
            elif item_type == "shard":
                context_parts.append(f"{idx}. ✨ [SHARD] {title}")
            else:
                context_parts.append(f"{idx}. 📄 [{item_type.upper()}] {title}")
            
            if content:
                context_parts.append(f"   {content}")
            
            context_parts.append("")  # Spacing between items
        
        return "\n".join(context_parts)
    
    @staticmethod
    def format_enriched_context(
        enrichment_result: Dict[str, Any],
        include_vector_context: bool = True,
        include_shard_context: bool = True,
        include_project_items: bool = True,
        max_total_chars: Optional[int] = None
    ) -> str:
        """
        Format all enriched context with PRIORITY-BASED intelligent budget management.
        
        PRIORITY ORDER (high to low):
        1. User info + Crystals (established behavioral patterns) - ALWAYS INCLUDED
        2. Project Items (attached content) - HIGH PRIORITY
        3. Shards (fresh insights with raw quotes) - HIGH PRIORITY
        4. Vector search: Crystals from search - MEDIUM PRIORITY
        5. Vector search: Notes - LOW PRIORITY (truncated if needed)
        6. Vector search: Conversations - LOW PRIORITY (truncated if needed)
        
        Gemini 2.0 Flash has 1M token context (~4M chars). This method ensures
        project items, shards and crystals are never cut off by deprioritizing notes/conversations.
        
        Args:
            enrichment_result: Result from enrich_context()
            include_vector_context: Whether to include vector search results
            include_shard_context: Whether to include shard search results
            include_project_items: Whether to include project items
            max_total_chars: Maximum total characters (None = 500k, very generous)
            
        Returns:
            Formatted context string with prioritized enriched data
        """
        # Default to 500k chars (~125k tokens) - leaves plenty of room for everything else
        effective_max_chars = max_total_chars if max_total_chars is not None else 500000
        
        # PRIORITY 1: User info and crystals (ALWAYS included, typically ~10-50k chars)
        priority_1_parts = []
        if enrichment_result.get("user_info_formatted"):
            priority_1_parts.append(enrichment_result["user_info_formatted"])
        
        priority_1_text = "\n\n".join(priority_1_parts)
        priority_1_size = len(priority_1_text)
        
        # PRIORITY 2: Project items (HIGH PRIORITY - attached content)
        priority_2_parts = []
        if include_project_items and enrichment_result.get("project_items"):
            project_items_context = ContextEnrichmentService.format_project_items_context(
                enrichment_result["project_items"]
            )
            if project_items_context:
                priority_2_parts.append(project_items_context)
        
        priority_2_text = "\n\n".join(priority_2_parts)
        priority_2_size = len(priority_2_text)
        
        # PRIORITY 3: Shard search results (HIGH PRIORITY - preserve full shard details)
        priority_3_parts = []
        if include_shard_context and enrichment_result.get("shard_results"):
            shard_context = ContextEnrichmentService.format_shard_context(
                enrichment_result["shard_results"]
            )
            if shard_context:
                priority_3_parts.append(shard_context)
        
        priority_3_text = "\n\n".join(priority_3_parts)
        priority_3_size = len(priority_3_text)
        
        # Calculate remaining budget for vector search results
        used_budget = priority_1_size + priority_2_size + priority_3_size
        remaining_budget = max(0, effective_max_chars - used_budget)
        
        # PRIORITY 3-5: Vector search results (notes, conversations, crystals)
        # Apply intelligent truncation if budget is tight
        vector_context = ""
        if include_vector_context and enrichment_result.get("vector_search_results"):
            vector_results = enrichment_result["vector_search_results"]
            
            # Separate by content type for prioritization
            crystals_from_search = [r for r in vector_results if r.get("contentType") == "crystal"]
            notes_from_search = [r for r in vector_results if r.get("contentType") == "note"]
            convos_from_search = [r for r in vector_results if r.get("contentType") == "conversation"]
            
            # Format each category
            formatted_parts = []
            
            # Priority 3: Crystals from vector search (medium priority)
            if crystals_from_search:
                crystal_context = ContextEnrichmentService.format_vector_search_context(crystals_from_search)
                formatted_parts.append(("crystal", crystal_context))
            
            # Priority 4-5: Notes and conversations (low priority - may truncate)
            if notes_from_search:
                note_context = ContextEnrichmentService.format_vector_search_context(notes_from_search)
                formatted_parts.append(("note", note_context))
            
            if convos_from_search:
                convo_context = ContextEnrichmentService.format_vector_search_context(convos_from_search)
                formatted_parts.append(("conversation", convo_context))
            
            # Assemble vector context with budget awareness
            vector_parts = []
            current_vector_size = 0
            
            for content_type, formatted_text in formatted_parts:
                text_size = len(formatted_text)
                
                # Check if adding this would exceed budget
                if current_vector_size + text_size <= remaining_budget:
                    # Fits completely
                    vector_parts.append(formatted_text)
                    current_vector_size += text_size
                elif content_type == "crystal":
                    # Crystals are medium priority - include even if partial
                    available = remaining_budget - current_vector_size
                    if available > 1000:  # At least 1k chars
                        truncated = formatted_text[:available] + "\n\n... [Crystal results truncated to preserve shard data]"
                        vector_parts.append(truncated)
                        current_vector_size += len(truncated)
                else:
                    # Notes/conversations are low priority - truncate aggressively or skip
                    available = remaining_budget - current_vector_size
                    if available > 2000:  # Need at least 2k chars to be useful
                        truncated = formatted_text[:available] + f"\n\n... [{content_type.title()} results truncated to preserve shard and crystal data]"
                        vector_parts.append(truncated)
                        current_vector_size += len(truncated)
                    else:
                        # Skip entirely if budget is too tight
                        logger.info(
                            f"[ContextEnrichment] Skipping {content_type} results ({text_size} chars) to preserve shard data. "
                            f"Available budget: {available} chars"
                        )
            
            vector_context = "\n\n".join(vector_parts)
        
        # Assemble final context in priority order
        final_parts = []
        if priority_1_text:
            final_parts.append(priority_1_text)
        if priority_2_text:
            final_parts.append(priority_2_text)
        if priority_3_text:
            final_parts.append(priority_3_text)
        if vector_context:
            final_parts.append(vector_context)
        
        full_context = "\n\n".join(final_parts)
        
        # Log context breakdown
        logger.info(
            f"[ContextEnrichment] Context assembly complete | "
            f"Total: {len(full_context)} chars | "
            f"User+Crystals: {priority_1_size} chars | "
            f"Project Items: {priority_2_size} chars | "
            f"Shards: {priority_3_size} chars | "
            f"Vector: {len(vector_context)} chars | "
            f"Budget: {effective_max_chars} chars"
        )
        
        # Final safety check (should rarely trigger with priority system)
        if len(full_context) > effective_max_chars:
            logger.warning(
                f"[ContextEnrichment] Context STILL exceeds budget after prioritization: "
                f"{len(full_context)} > {effective_max_chars} chars. Applying hard truncation."
            )
            full_context = full_context[:effective_max_chars] + "\n\n... [Context truncated due to extreme size]"
        
        return full_context
    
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
        enriched_context = ContextEnrichmentService.format_enriched_context(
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
            logger.info(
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
        
        logger.info(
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

