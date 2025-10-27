"""
Context Usage Tracking Service

Tracks which context items (crystals, shards, notes, conversations) were used
for which outputs (chat responses, widget outputs, etc.) to enable:
- Debugging: "Why did AI say X?" → trace to specific context items
- Analytics: "Which crystals are most useful?"
- Optimization: "Are we fetching items we don't use?"

CRITICAL: Only tracks dynamically fetched items (vector search + shards).
Does NOT track crystals from user_info to avoid flooding logs.
"""

import logging
from typing import List, Dict, Any, Optional
from app.convex_toolkit.api.base import call_convex_api
from app.convex_toolkit.convex_response_handler import unwrap_convex_response

logger = logging.getLogger(__name__)


class ContextUsageTracker:
    """Tracks context usage across all agent types."""
    
    @staticmethod
    async def track_context_usage(
        user_id: str,
        output_type: str,  # "chat", "widget", etc.
        output_id: str,    # conversation_id, widget_output_id, etc.
        enrichment_result: Dict[str, Any],
        engagement_score: Optional[float] = None
    ) -> bool:
        """
        Track which context items were used for a given output.
        
        ONLY TRACKS DYNAMICALLY FETCHED ITEMS:
        - Vector search results (notes, crystals, conversations, shards, stardust)
        - Shard results (from shard search)
        - Project items (explicitly fetched)
        
        DOES NOT TRACK:
        - Crystals from user_info (not dynamically fetched, would flood logs)
        
        Args:
            user_id: User ID
            output_type: Type of output (chat, widget, etc.)
            output_id: ID of the output (conversation_id, etc.)
            enrichment_result: Result from context_enrichment_service.enrich_context()
            engagement_score: Optional engagement score for MAB learning
            
        Returns:
            bool: True if tracking succeeded, False otherwise
        """
        try:
            # Extract context items with metadata
            context_items = []
            
            # Vector search results (notes, crystals, conversations)
            # NOTE: Vector search returns 'contentId' not '_id'
            for item in enrichment_result.get("vector_search_results", []):
                content_id = item.get("contentId") or item.get("_id", "unknown")
                context_item = {
                    "type": item.get("contentType", "unknown"),
                    "id": content_id,
                    "source": "vector_search",
                    "wasGraded": bool(item.get("relevance_score"))
                }
                # Only include optional fields if they have values (Convex v.optional requires undefined, not null)
                if item.get("relevance_score") is not None:
                    context_item["relevanceScore"] = item.get("relevance_score")
                if item.get("relevance_reason"):
                    context_item["relevanceReason"] = item.get("relevance_reason")
                context_items.append(context_item)
            
            # Shard results (from shard search)
            # NOTE: Shards may come from vector search (contentId) or direct queries (_id)
            for shard in enrichment_result.get("shard_results", []):
                shard_id = shard.get("contentId") or shard.get("_id", "unknown")
                context_item = {
                    "type": "shard",
                    "id": shard_id,
                    "source": "shard_search",
                    "wasGraded": bool(shard.get("relevance_score"))
                }
                if shard.get("relevance_score") is not None:
                    context_item["relevanceScore"] = shard.get("relevance_score")
                if shard.get("relevance_reason"):
                    context_item["relevanceReason"] = shard.get("relevance_reason")
                context_items.append(context_item)
            
            # Project items (explicitly fetched for project context)
            for item in enrichment_result.get("project_items", []):
                context_items.append({
                    "type": item.get("type", "unknown"),
                    "id": item.get("id", "unknown"),
                    "source": "project_items",
                    "wasGraded": False
                })  # No optional fields for project items
            
            # If no context items were used, don't save empty log
            if not context_items:
                logger.debug(f"[ContextUsageTracker] No context items to track - user: {user_id}")
                return True
            
            # Extract enrichment metadata
            metadata = enrichment_result.get("enrichment_metadata", {})
            strategy_params = metadata.get("strategy_params", {})
            
            enrichment_metadata = {
                "threshold": strategy_params.get("threshold", 0.35),
                "limit": strategy_params.get("limit", 5),
                "contentTypes": strategy_params.get("content_types", []),
                "totalItemsFetched": len(context_items),
                "relevantItemsUsed": len([i for i in context_items if (i.get("relevanceScore") or 0) >= 0.6])
            }
            # Only include strategy if it exists (optional field)
            if metadata.get("arm_id"):
                enrichment_metadata["strategy"] = metadata.get("arm_id")
            
            # Save to Convex
            payload = {
                "userId": user_id,
                "outputType": output_type,
                "outputId": output_id,
                "contextItemsUsed": context_items,
                "enrichmentMetadata": enrichment_metadata
            }
            # Only include engagementScore if it exists (optional field)
            if engagement_score is not None:
                payload["engagementScore"] = engagement_score
            
            result = await call_convex_api(
                path="api/context/track_usage",
                method="POST",
                args=payload
            )
            
            response = unwrap_convex_response(result, context="context_usage_tracking")
            
            if response.success:
                logger.info(
                    f"[ContextUsageTracker] ✅ Tracked {len(context_items)} items | "
                    f"{output_type}:{output_id} | user: {user_id}"
                )
                return True
            else:
                logger.warning(f"[ContextUsageTracker] ❌ Tracking failed: {response.error}")
                return False
                
        except Exception as e:
            logger.error(f"[ContextUsageTracker] Error tracking context usage: {str(e)}", exc_info=True)
            return False
    
    @staticmethod
    async def update_engagement_score(
        log_id: str,
        engagement_score: float
    ) -> bool:
        """
        Update engagement score for a context usage log after it's computed.
        
        Used by MAB learning to correlate context with engagement.
        
        Args:
            log_id: Convex ID of the context usage log
            engagement_score: Engagement score (0-1)
            
        Returns:
            bool: True if update succeeded, False otherwise
        """
        try:
            result = await call_convex_api(
                path="api/context/update_engagement",
                method="POST",
                args={
                    "logId": log_id,
                    "engagementScore": engagement_score
                }
            )
            
            response = unwrap_convex_response(result, context="context_usage_engagement_update")
            
            if response.success:
                logger.debug(f"[ContextUsageTracker] Updated engagement score: {engagement_score:.2f} | log: {log_id}")
                return True
            else:
                logger.warning(f"[ContextUsageTracker] Engagement update failed: {response.error}")
                return False
                
        except Exception as e:
            logger.error(f"[ContextUsageTracker] Error updating engagement score: {str(e)}", exc_info=True)
            return False


# Singleton instance
context_usage_tracker = ContextUsageTracker()

