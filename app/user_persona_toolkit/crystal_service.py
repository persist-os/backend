"""
This service provides dynamic shards and crystals for a user to replace traditional persona data.
Fetches the most recent user insights and patterns as structured context.
"""

import logging
from typing import Optional, Dict, Any, List, Tuple
from app.convex_toolkit.api.crystal_shards_convex import get_shards
from app.convex_toolkit.api.crystal_convex import get_crystals
from app.models.crystal_models import CrystalShard, Crystal
from app.agents.persona_crystallization.crystal_intelligence import observe_crystals
from app.convex_toolkit.convex_response_handler import unwrap_convex_response, unwrap_convex_list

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
            logger.info(f"📡 [CRYSTAL SERVICE] Fetching shards for user {user_id}")
            # Use wrapper that enforces userId-only contract
            shards_response = await CrystalService.fetch_shards_for_user(user_id)
            
            # Use response handler to properly unwrap the response
            unwrapped_shards = unwrap_convex_list(shards_response, context="shards")
            if unwrapped_shards:
                shards_data = unwrapped_shards
                logger.info(f"📊 [CRYSTAL SERVICE] Successfully fetched {len(shards_data)} shards")
            else:
                logger.warning(f"❌ [CRYSTAL SERVICE] Failed to fetch shards or no shards found")
                shards_data = []
                
        except Exception as e:
            logger.error(f"❌ [CRYSTAL SERVICE] Exception during shard retrieval: {str(e)}")
            import traceback
            logger.error(f"❌ [CRYSTAL SERVICE] Full traceback: {traceback.format_exc()}")
            shards_data = []
        
        # Fetch crystals via wrapper
        try:
            crystals_response = await CrystalService.fetch_crystals_for_user(user_id)
            
            # Use response handler to properly unwrap the response
            unwrapped_crystals = unwrap_convex_list(crystals_response, context="crystals")
            if unwrapped_crystals:
                crystals_data = unwrapped_crystals
                logger.info(f"Successfully fetched {len(crystals_data)} crystals")
            else:
                logger.warning(f"Failed to fetch crystals or no crystals found")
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
            from app.agents.shared.context_enrichment_service import ContextEnrichmentService
            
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
            # Add crystals section (higher priority - established behavioral patterns)
            if crystals:
                crystal_formatted = ContextEnrichmentService.format_crystals_for_context(crystals)
                if crystal_formatted:
                    context_parts.append("\n" + crystal_formatted)
            
            # Add shards section (recent raw insights with full metadata)
            if shards:
                shard_formatted = ContextEnrichmentService.format_shard_context(shards)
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
    
    @staticmethod
    def _format_single_crystal(crystal: Dict[str, Any], index: int) -> str:
        """
        DEPRECATED: Use ContextEnrichmentService.format_crystals_for_context() instead.
        Format a single crystal for display with comprehensive metadata.
        """
        try:
            name = crystal.get("name", f"Crystal {index}")
            crystal_type = crystal.get("crystal_type", "pattern")
            confidence = crystal.get("confidence_score", "medium")
            evidence_strength = crystal.get("evidence_strength", "unknown")
            observation_count = crystal.get("observation_count", 0)
            time_span_days = crystal.get("time_span_days", 0)
            
            # Header with key metadata
            parts = [f"\n{index}. {name} ({crystal_type})"]
            parts.append(f"\n   📊 Confidence: {confidence} | Evidence: {evidence_strength} | Observations: {observation_count}")
            if time_span_days > 0:
                time_span_readable = f"{time_span_days} days" if time_span_days < 365 else f"{time_span_days//365} years"
                parts.append(f" | Span: {time_span_readable}")
            
            # Core insight (prioritized)
            core_insight = crystal.get("core_insight", "")
            description = crystal.get("description", "")
            if core_insight:
                parts.append(f"\n   💡 Core Insight: {core_insight}")
            elif description:
                desc_short = description[:250] + "..." if len(description) > 250 else description
                parts.append(f"\n   📝 Description: {desc_short}")
            
            # Supporting quotes (raw user language - very valuable!)
            supporting_quotes = crystal.get("supporting_quotes", [])
            if supporting_quotes:
                parts.append(f"\n   💬 Key Quotes:")
                for quote in supporting_quotes[:3]:  # Limit to top 3 quotes
                    quote_short = quote[:150] + "..." if len(quote) > 150 else quote
                    parts.append(f"\n      • \"{quote_short}\"")
            
            # Behavioral implications (actionable insights)
            behavioral_implications = crystal.get("behavioral_implications", [])
            if behavioral_implications:
                parts.append(f"\n   🎯 Behavioral Implications:")
                for implication in behavioral_implications[:2]:  # Top 2 implications
                    parts.append(f"\n      • {implication}")
            
            # Interaction guidance (how to work with this person)
            interaction_guidance = crystal.get("interaction_guidance", [])
            if interaction_guidance:
                parts.append(f"\n   🤝 Interaction Guidance:")
                for guidance in interaction_guidance[:2]:  # Top 2 guidance points
                    parts.append(f"\n      • {guidance}")
            
            return "".join(parts)
            
        except Exception as e:
            logger.error(f"Error formatting crystal {index}: {e}")
            return f"\n{index}. [Crystal formatting error]"
    
    @staticmethod  
    def _format_single_shard(shard: Dict[str, Any], index: int) -> str:
        """
        DEPRECATED: Use ContextEnrichmentService.format_shard_context() instead.
        Format a single shard for display with comprehensive metadata.
        """
        try:
            exact_quote = shard.get("exact_quote", "")
            what_it_reveals = shard.get("what_it_reveals", "")
            why_significant = shard.get("why_significant", "")
            confidence = shard.get("confidence_level", "medium")
            dimension = shard.get("dimension", "general")
            emotional_weight = shard.get("emotional_weight", "neutral")
            linguistic_intensity = shard.get("linguistic_intensity", "moderate")
            specificity = shard.get("specificity", "general")
            situation_context = shard.get("situation_context", "")
            temporal_context = shard.get("temporal_context", "")
            source_type = shard.get("source_type", "unknown")
            extraction_method = shard.get("extraction_method", "unknown")
            
            # Header with key metadata
            parts = [f"\n{index}. [{dimension}] 📊 {confidence} confidence"]
            
            # Add emotional and linguistic indicators
            if emotional_weight != "neutral":
                parts.append(f" | 💭 {emotional_weight} emotion")
            if linguistic_intensity != "moderate":
                parts.append(f" | 🗣️ {linguistic_intensity} intensity")
            if specificity != "general":
                parts.append(f" | 🎯 {specificity}")
            
            # Raw quote (most important - user's actual words)
            # NO TRUNCATION - preserve full quote (up to 8k chars - extremely generous)
            if exact_quote:
                quote_display = exact_quote[:8000] + "... [quote truncated]" if len(exact_quote) > 8000 else exact_quote
                parts.append(f"\n   💬 Quote: \"{quote_display}\"")
            
            # Context information (when/where this applies)
            # NO TRUNCATION - preserve full context
            context_parts = []
            if situation_context:
                # Allow up to 5k chars for situation
                context_display = situation_context[:5000] + "..." if len(situation_context) > 5000 else situation_context
                context_parts.append(f"Situation: {context_display}")
            if temporal_context:
                context_parts.append(f"When: {temporal_context}")
            if context_parts:
                parts.append(f"\n   🔍 Context: {' | '.join(context_parts)}")
            
            # What this reveals about the user
            # NO TRUNCATION - preserve full analysis (up to 5k chars)
            if what_it_reveals:
                reveal_display = what_it_reveals[:5000] + "..." if len(what_it_reveals) > 5000 else what_it_reveals
                parts.append(f"\n   🔎 Reveals: {reveal_display}")
            
            # Why this is significant (often more actionable than what_it_reveals)
            # NO TRUNCATION - preserve full significance (up to 5k chars)
            if why_significant:
                sig_display = why_significant[:5000] + "..." if len(why_significant) > 5000 else why_significant
                parts.append(f"\n   ⭐ Significance: {sig_display}")
            
            # Source metadata (how this was captured)
            if source_type != "unknown" or extraction_method != "unknown":
                source_info = []
                if source_type != "unknown":
                    source_info.append(f"from {source_type}")
                if extraction_method != "unknown":
                    source_info.append(f"via {extraction_method}")
                if source_info:
                    parts.append(f"\n   📋 Source: {' '.join(source_info)}")
            
            return "".join(parts)
            
        except Exception as e:
            logger.error(f"Error formatting shard {index}: {e}")
            return f"\n{index}. [Shard formatting error]"

