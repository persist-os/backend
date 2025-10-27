"""
This service provides dynamic shards and crystals for a user to replace traditional persona data.
Fetches the most recent user insights and patterns as structured context.
"""

import logging
from typing import Optional, Dict, Any
from app.convex_toolkit.api.shard_convex import get_shards
from app.convex_toolkit.api.crystal_convex import get_crystals
from app.agents.persona_crystallization.crystal_intelligence import observe_crystals
from app.convex_toolkit.convex_response_handler import unwrap_convex_list

logger = logging.getLogger(__name__)

class CrystalService:
    """Service for fetching and formatting user shards and crystals."""
    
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
        uid = CrystalService._ensure_user_id(user_id)
        # Limit and ordering policy are internal; callers supply only userId
        return await get_shards(uid, limit=10)

    @staticmethod
    async def fetch_crystals_for_user(user_id: str) -> Dict[str, Any]:
        """Parallel-safe wrapper requiring only userId; routes to Convex query."""
        uid = CrystalService._ensure_user_id(user_id)
        return await get_crystals(uid, limit=5)

    @staticmethod
    @observe_crystals(context="api")
    async def get_user_crystals_and_shards(
        user_id: str, 
        shard_limit: int = 10, 
        crystal_limit: int = 5
    ) -> Optional[Dict[str, Any]]:
        """
        Fetch the most recent shards and crystals for a user.
        
        Args:
            user_id: The ID of the user to fetch data for
            shard_limit: Number of recent shards to fetch (default: 10)
            crystal_limit: Number of recent crystals to fetch (default: 5)
            
        Returns:
            Dictionary containing shards, crystals, and user_id, or None if fetching fails
            Format: {"user_id": str, "shards": [...], "crystals": [...]}
        """
        logger.info(f"Fetching crystals and shards for user_id: {user_id}")
        
        shards_data = None
        crystals_data = None
        
        # Fetch shards with consistent logging via wrapper
        try:
            logger.info(f"[CRYSTAL SERVICE] Fetching shards for user {user_id}")
            # Use wrapper that enforces userId-only contract
            shards_response = await CrystalService.fetch_shards_for_user(user_id)
            
            # Use response handler to properly unwrap the response
            unwrapped_shards = unwrap_convex_list(shards_response, context="shards")
            if unwrapped_shards:
                shards_data = unwrapped_shards
                logger.info(f"[CRYSTAL SERVICE] Successfully fetched {len(shards_data)} shards")
            else:
                logger.warning(f"[CRYSTAL SERVICE] Failed to fetch shards or no shards found")
                shards_data = []
                
        except Exception as e:
            logger.error(f"[CRYSTAL SERVICE] Exception during shard retrieval: {str(e)}", exc_info=True)
            shards_data = []
        
        # Fetch crystals via wrapper
        try:
            crystals_response = await CrystalService.fetch_crystals_for_user(user_id)
            
            # Use response handler to properly unwrap the response
            unwrapped_crystals = unwrap_convex_list(crystals_response, context="crystals")
            if unwrapped_crystals:
                crystals_data = unwrapped_crystals
                logger.info(f"[CRYSTAL SERVICE] Successfully fetched {len(crystals_data)} crystals")
            else:
                logger.warning(f"[CRYSTAL SERVICE] Failed to fetch crystals or no crystals found")
                crystals_data = []
                
        except Exception as e:
            logger.error(f"[CRYSTAL SERVICE] Error fetching crystals: {e}", exc_info=True)
            crystals_data = []
        # Return combined data if we have at least something
        if shards_data or crystals_data:
            result = {
                "user_id": user_id,
                "shards": shards_data or [],
                "crystals": crystals_data or []
            }
            logger.info(f"Successfully assembled crystal context with {len(shards_data or [])} shards and {len(crystals_data or [])} crystals")
            return result
        
        logger.warning(f"No shards or crystals found for user_id: {user_id}")
        return None

    @staticmethod
    def format_crystal_context(
        input_text: str, 
        crystal_data: Optional[Dict[str, Any]] = None,
        max_length: int = 250000
    ) -> str:
        """
        Format crystal and shard data into structured context for AI agents.
        Uses the enhanced rich metadata formatting from ContextEnrichmentService.
        
        Args:
            input_text: The original user message
            crystal_data: Dictionary containing shards and crystals data
            max_length: Maximum total character length for the formatted context
            
        Returns:
            Formatted text with crystal context and the original message, truncated if necessary
        """
        if not crystal_data:
            return input_text
        
        try:
            user_id = crystal_data.get("user_id", "Unknown")
            shards = crystal_data.get("shards", [])
            crystals = crystal_data.get("crystals", [])
            
            # Build context sections with summary
            context_parts = [f"[Crystal Context for User: {user_id}]"]
            
            # Add summary of available data
            summary_parts = []
            if crystals:
                summary_parts.append(f"{len(crystals)} established patterns")
            if shards:
                summary_parts.append(f"{len(shards)} recent insights")
            if summary_parts:
                context_parts.append(f"\n📋 Available: {' | '.join(summary_parts)}")
            context_parts.append("\n")
            
            # Use enhanced formatting from ContextEnrichmentService for rich metadata
            # Import here to avoid circular import
            from app.agents.shared.context_formatter import context_formatter
            
            # Add crystals section (higher priority - established behavioral patterns)
            if crystals:
                crystal_formatted = context_formatter.format_crystals_for_context(crystals)
                if crystal_formatted:
                    context_parts.append("\n" + crystal_formatted)
            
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
                logger.warning(f"Crystal context too long ({len(final_text)} chars), truncating to {max_length}")
                # Try to preserve the user message by truncating context first
                available_for_context = max_length - len(f"\n\n=== USER MESSAGE ===\n{input_text}") - 50  # buffer
                
                if available_for_context > 0:
                    truncated_context = full_context[:available_for_context] + "...\n\n[Crystal context truncated due to extreme length - please contact support if you see this]"
                    final_text = f"{truncated_context}\n\n=== USER MESSAGE ===\n{input_text}"
                else:
                    # If even that's too long, just truncate everything
                    final_text = final_text[:max_length-20] + "...\n[Truncated]"
            
            return final_text
            
        except Exception as e:
            logger.error(f"Error formatting crystal context: {str(e)}")
            return f"[Crystal Context: Error processing crystal data]\n\n{input_text}"

