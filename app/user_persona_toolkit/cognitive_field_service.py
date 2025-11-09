"""
Cognitive Field Service - Dynamic Cognitive State Containers

This service provides dynamic cognitive fields for a user to replace traditional persona data.
Fetches the most recent user insights and patterns as structured cognitive state containers.
"""

import logging
from typing import Optional, Dict, Any
from app.convex_toolkit.api.shard_convex import get_shards
from app.convex_toolkit.api.cognitive_convex import get_all_cognitive_fields
from app.convex_toolkit.convex_response_handler import unwrap_convex_list

logger = logging.getLogger(__name__)

class CognitiveFieldService:
    """Service for fetching and formatting user shards and cognitive fields."""
    
    # ---- Minimal Convex wrappers (userId only) ----
    @staticmethod
    def _ensure_user_id(user_id: Any) -> str:
        """Validate user_id shape strictly to avoid accidental dict payloads."""
        if isinstance(user_id, dict):
            raise ValueError("user_id must be a string, not a dict. Pass only the userId string.")
        if not isinstance(user_id, str) or not user_id.strip():
            raise ValueError("user_id must be a non-empty string.")
        return user_id

    @staticmethod
    async def fetch_shards_for_user(user_id: str) -> Dict[str, Any]:
        """Parallel-safe wrapper requiring only userId; routes to Convex query."""
        uid = CognitiveFieldService._ensure_user_id(user_id)
        # Limit and ordering policy are internal; callers supply only userId
        return await get_shards(uid, limit=10)

    @staticmethod
    async def fetch_cognitive_fields_for_user(user_id: str) -> Dict[str, Any]:
        """Parallel-safe wrapper requiring only userId; routes to Convex query."""
        uid = CognitiveFieldService._ensure_user_id(user_id)
        return await get_all_cognitive_fields(uid, limit=5)

    @staticmethod
    async def get_user_cognitive_fields_and_shards(
        user_id: str, 
        shard_limit: int = 10, 
        field_limit: int = 5
    ) -> Optional[Dict[str, Any]]:
        """
        Fetch the most recent shards and cognitive fields for a user.
        
        Args:
            user_id: The ID of the user to fetch data for
            shard_limit: Number of recent shards to fetch (default: 10)
            field_limit: Number of recent cognitive fields to fetch (default: 5)
            
        Returns:
            Dictionary containing shards, cognitive_fields, and user_id, or None if fetching fails
            Format: {"user_id": str, "shards": [...], "cognitive_fields": [...]}
        """
        logger.info(f"Fetching cognitive fields and shards for user_id: {user_id}")
        
        shards_data = None
        fields_data = None
        
        # Fetch shards with consistent logging via wrapper
        try:
            logger.info(f"[COGNITIVE_FIELD_SERVICE] Fetching shards for user {user_id}")
            # Use wrapper that enforces userId-only contract
            shards_response = await CognitiveFieldService.fetch_shards_for_user(user_id)
            
            # Use response handler to properly unwrap the response
            unwrapped_shards = unwrap_convex_list(shards_response, context="shards")
            if unwrapped_shards:
                shards_data = unwrapped_shards
                logger.info(f"[COGNITIVE_FIELD_SERVICE] Successfully fetched {len(shards_data)} shards")
            else:
                logger.warning(f"[COGNITIVE_FIELD_SERVICE] Failed to fetch shards or no shards found")
                shards_data = []
                
        except Exception as e:
            logger.error(f"[COGNITIVE_FIELD_SERVICE] Exception during shard retrieval: {str(e)}", exc_info=True)
            shards_data = []
        
        # Fetch cognitive fields via wrapper
        try:
            fields_response = await CognitiveFieldService.fetch_cognitive_fields_for_user(user_id)
            
            # Use response handler to properly unwrap the response
            unwrapped_fields = unwrap_convex_list(fields_response, context="cognitive_fields")
            if unwrapped_fields:
                fields_data = unwrapped_fields
                logger.info(f"[COGNITIVE_FIELD_SERVICE] Successfully fetched {len(fields_data)} cognitive fields")
            else:
                logger.warning(f"[COGNITIVE_FIELD_SERVICE] Failed to fetch cognitive fields or no fields found")
                fields_data = []
                
        except Exception as e:
            logger.error(f"[COGNITIVE_FIELD_SERVICE] Error fetching cognitive fields: {e}", exc_info=True)
            fields_data = []
        # Return combined data if we have at least something
        if shards_data or fields_data:
            result = {
                "user_id": user_id,
                "shards": shards_data or [],
                "cognitive_fields": fields_data or []
            }
            logger.info(f"Successfully assembled cognitive field context with {len(shards_data or [])} shards and {len(fields_data or [])} cognitive fields")
            return result
        
        logger.warning(f"No shards or cognitive fields found for user_id: {user_id}")
        return None

    @staticmethod
    def format_cognitive_field_context(
        input_text: str, 
        field_data: Optional[Dict[str, Any]] = None,
        max_length: int = 250000
    ) -> str:
        """
        Format cognitive field and shard data into structured context for AI agents.
        Uses the enhanced rich metadata formatting from ContextEnrichmentService.
        
        Args:
            input_text: The original user message
            field_data: Dictionary containing shards and cognitive fields data
            max_length: Maximum total character length for the formatted context
            
        Returns:
            Formatted text with cognitive field context and the original message, truncated if necessary
        """
        if not field_data:
            return input_text
        
        try:
            user_id = field_data.get("user_id", "Unknown")
            shards = field_data.get("shards", [])
            cognitive_fields = field_data.get("cognitive_fields", [])
            
            # Build context sections with summary
            context_parts = [f"[Cognitive Field Context for User: {user_id}]"]
            
            # Add summary of available data
            summary_parts = []
            if cognitive_fields:
                summary_parts.append(f"{len(cognitive_fields)} cognitive states")
            if shards:
                summary_parts.append(f"{len(shards)} recent insights")
            if summary_parts:
                context_parts.append(f"\n📋 Available: {' | '.join(summary_parts)}")
            context_parts.append("\n")
            
            # Use enhanced formatting from ContextEnrichmentService for rich metadata
            # Import here to avoid circular import
            from app.agents.shared.context_formatter import context_formatter
            
            # Add cognitive fields section (higher priority - established cognitive states)
            if cognitive_fields:
                field_formatted = context_formatter.format_cognitive_fields_for_context(cognitive_fields)
                if field_formatted:
                    context_parts.append("\n" + field_formatted)
            
            # Add shards section (recent raw insights with full metadata)
            if shards:
                shard_formatted = context_formatter.format_shard_context(shards)
                if shard_formatted:
                    context_parts.append("\n" + shard_formatted)
            
            # Combine all context
            full_context = "".join(context_parts)
            
            # Add original message
            final_text = f"{full_context}\n\n=== USER MESSAGE ===\n{input_text}"
            
            # Only truncate if truly extreme (>max_length)
            # Default max_length is now 250k (very generous, aligned with context enrichment service)
            if len(final_text) > max_length:
                logger.warning(f"Cognitive field context too long ({len(final_text)} chars), truncating to {max_length}")
                # Try to preserve the user message by truncating context first
                available_for_context = max_length - len(f"\n\n=== USER MESSAGE ===\n{input_text}") - 50  # buffer
                
                if available_for_context > 0:
                    truncated_context = full_context[:available_for_context] + "...\n\n[Cognitive field context truncated due to extreme length - please contact support if you see this]"
                    final_text = f"{truncated_context}\n\n=== USER MESSAGE ===\n{input_text}"
                else:
                    # If even that's too long, just truncate everything
                    final_text = final_text[:max_length-20] + "...\n[Truncated]"
            
            return final_text
            
        except Exception as e:
            logger.error(f"Error formatting cognitive field context: {str(e)}")
            return f"[Cognitive Field Context: Error processing cognitive field data]\n\n{input_text}"

    @staticmethod
    async def ingest_feedback_to_field(
        user_id: str,
        conversation_id: Optional[str],
        feedback_signals: Dict[str, Any]
    ) -> bool:
        """
        Ingest feedback signals into cognitive field userPreferences layer.
        
        Extracts user preferences from feedback signals and updates cognitive field.
        Non-blocking - updates happen asynchronously.
        
        Args:
            user_id: User ID
            conversation_id: Optional conversation ID to identify cognitive field
            feedback_signals: Feedback signals dict with sentiment, implicit_reward, learning_signals
        
        Returns:
            True if update successful, False otherwise
        """
        try:
            from app.convex_toolkit.api.cognitive_convex import (
                get_cognitive_field_by_conversation,
                update_cognitive_field_layer
            )
            
            # Get cognitive field for this conversation
            if not conversation_id:
                logger.debug("[CognitiveField] No conversation_id provided, skipping feedback ingestion")
                return False
            
            field_response = await get_cognitive_field_by_conversation(conversation_id, user_id)
            if not field_response.success or not field_response.data:
                logger.debug(f"[CognitiveField] No cognitive field found for conversation {conversation_id}")
                return False
            
            # Extract preferences from feedback signals
            sentiment = feedback_signals.get("sentiment", "neutral")
            implicit_reward = feedback_signals.get("implicit_reward", 0.5)
            learning_signals = feedback_signals.get("learning_signals", {})
            
            # Build user preferences update
            # Get existing preferences or create new
            existing_field = field_response.data
            existing_preferences = existing_field.get("userPreferences") or {}
            
            # Extract preferences from learning signals
            new_preferences = {}
            
            # Preference: Detail level (from user_input_length)
            if learning_signals.get("user_input_length", 0) > 100:
                new_preferences["prefers_detailed_input"] = True
            elif learning_signals.get("user_input_length", 0) < 50:
                new_preferences["prefers_concise_input"] = True
            
            # Preference: Explicit feedback (from has_explicit_rating)
            if learning_signals.get("has_explicit_rating"):
                new_preferences["provides_explicit_feedback"] = True
            
            # Preference: Quality threshold (from implicit_reward)
            if implicit_reward > 0.7:
                new_preferences["high_quality_threshold"] = True
            elif implicit_reward < 0.3:
                new_preferences["low_quality_threshold"] = True
            
            # Merge with existing preferences
            updated_preferences = {**existing_preferences, **new_preferences}
            
            # Update layer 5 (userPreferences)
            update_response = await update_cognitive_field_layer(
                conversation_id=conversation_id,
                user_id=user_id,
                layer_number=5,  # userPreferences layer
                layer_data=updated_preferences
            )
            
            if update_response.success:
                logger.info(
                    f"[CognitiveField] ✅ Updated userPreferences from feedback - "
                    f"conversation={conversation_id}, sentiment={sentiment}"
                )
                return True
            else:
                logger.warning(
                    f"[CognitiveField] ⚠️ Failed to update userPreferences - "
                    f"conversation={conversation_id}, error={update_response.error}"
                )
                return False
                
        except Exception as e:
            logger.error(
                f"[CognitiveField] Error ingesting feedback to field - "
                f"conversation={conversation_id}: {e}",
                exc_info=True
            )
            return False

