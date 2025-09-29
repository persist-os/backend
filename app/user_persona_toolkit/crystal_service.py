"""
This service provides dynamic shards and crystals for a user to replace traditional persona data.
Fetches the most recent user insights and patterns as structured context.
"""

import logging
from typing import Optional, Dict, Any, List, Tuple
from app.convex_toolkit.api.crystal_convex import get_shards, get_crystals
from app.models.crystal_models import CrystalShard, Crystal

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
            logger.info(f"📡 [CRYSTAL SERVICE] Fetching shards for user {user_id}")
            # Use wrapper that enforces userId-only contract
            shards_response = await CrystalService.fetch_shards_for_user(user_id)
            
            if shards_response and shards_response.get("success"):
                shards_data = shards_response.get("data", [])
                logger.info(f"📊 [CRYSTAL SERVICE] Successfully fetched {len(shards_data)} shards")
            else:
                error_msg = shards_response.get("error", "Unknown error") if shards_response else "No response"
                logger.warning(f"❌ [CRYSTAL SERVICE] Failed to fetch shards: {error_msg}")
                logger.warning(f"❌ [CRYSTAL SERVICE] Full response: {shards_response}")
                shards_data = []
                
        except Exception as e:
            logger.error(f"❌ [CRYSTAL SERVICE] Exception during shard retrieval: {str(e)}")
            import traceback
            logger.error(f"❌ [CRYSTAL SERVICE] Full traceback: {traceback.format_exc()}")
            shards_data = []
        
        # Fetch crystals via wrapper
        try:
            crystals_response = await CrystalService.fetch_crystals_for_user(user_id)
            logger.debug(f"Crystals API response: {crystals_response}")
            
            if crystals_response and crystals_response.get("success"):
                crystals_data = crystals_response.get("data", [])
                logger.info(f"Successfully fetched {len(crystals_data)} crystals")
            else:
                logger.warning(f"Failed to fetch crystals: {crystals_response}")
                crystals_data = []
                
        except Exception as e:
            logger.error(f"Error fetching crystals: {e}")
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
        max_length: int = 4000
    ) -> str:
        """
        Format crystal and shard data into structured context for AI agents.
        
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
            
            # Build context sections
            context_parts = [f"[Crystal Context for User: {user_id}]"]
            
            # Add crystals section (higher priority)
            if crystals:
                context_parts.append("\n=== BEHAVIORAL CRYSTALS (Established Patterns) ===")
                for i, crystal in enumerate(crystals, 1):
                    crystal_text = CrystalService._format_single_crystal(crystal, i)
                    context_parts.append(crystal_text)
            
            # Add shards section
            if shards:
                context_parts.append("\n=== RECENT SHARDS (Fresh Insights) ===")
                for i, shard in enumerate(shards, 1):
                    shard_text = CrystalService._format_single_shard(shard, i)
                    context_parts.append(shard_text)
            
            # Combine all context
            full_context = "".join(context_parts)
            
            # Add original message
            final_text = f"{full_context}\n\n=== USER MESSAGE ===\n{input_text}"
            
            # Truncate if necessary
            if len(final_text) > max_length:
                logger.warning(f"Context too long ({len(final_text)} chars), truncating to {max_length}")
                # Try to preserve the user message by truncating context first
                available_for_context = max_length - len(f"\n\n=== USER MESSAGE ===\n{input_text}") - 50  # buffer
                
                if available_for_context > 0:
                    truncated_context = full_context[:available_for_context] + "...\n[Context truncated for length]"
                    final_text = f"{truncated_context}\n\n=== USER MESSAGE ===\n{input_text}"
                else:
                    # If even that's too long, just truncate everything
                    final_text = final_text[:max_length-20] + "...\n[Truncated]"
            
            return final_text
            
        except Exception as e:
            logger.error(f"Error formatting crystal context: {str(e)}")
            return f"[Crystal Context: Error processing crystal data]\n\n{input_text}"
    
    @staticmethod
    def _format_single_crystal(crystal: Dict[str, Any], index: int) -> str:
        """Format a single crystal for display."""
        try:
            name = crystal.get("name", f"Crystal {index}")
            crystal_type = crystal.get("crystal_type", "pattern")
            description = crystal.get("description", "")
            core_insight = crystal.get("core_insight", "")
            confidence = crystal.get("confidence_score", "medium")
            
            # Keep it concise but informative
            parts = [f"\n{index}. {name} ({crystal_type}, confidence: {confidence})"]
            
            if core_insight:
                parts.append(f"\n   Core Insight: {core_insight}")
            elif description:
                # Use description if core_insight not available, but truncate
                desc_short = description[:200] + "..." if len(description) > 200 else description
                parts.append(f"\n   Description: {desc_short}")
            
            return "".join(parts)
            
        except Exception as e:
            logger.error(f"Error formatting crystal {index}: {e}")
            return f"\n{index}. [Crystal formatting error]"
    
    @staticmethod  
    def _format_single_shard(shard: Dict[str, Any], index: int) -> str:
        """Format a single shard for display."""
        try:
            exact_quote = shard.get("exact_quote", "")
            what_it_reveals = shard.get("what_it_reveals", "")
            confidence = shard.get("confidence_level", "medium")
            dimension = shard.get("dimension", "general")
            
            # Keep it concise but informative
            parts = [f"\n{index}. [{dimension}, confidence: {confidence}]"]
            
            if exact_quote:
                # Truncate long quotes
                quote_short = exact_quote[:150] + "..." if len(exact_quote) > 150 else exact_quote
                parts.append(f"\n   Quote: \"{quote_short}\"")
            
            if what_it_reveals:
                # Truncate long revelations
                reveal_short = what_it_reveals[:200] + "..." if len(what_it_reveals) > 200 else what_it_reveals
                parts.append(f"\n   Reveals: {reveal_short}")
            
            return "".join(parts)
            
        except Exception as e:
            logger.error(f"Error formatting shard {index}: {e}")
            return f"\n{index}. [Shard formatting error]"

