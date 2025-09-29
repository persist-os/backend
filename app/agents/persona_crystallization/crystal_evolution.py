"""
Crystal Evolution System

Handles crystal evolution tracking, merging, and lifecycle management.
This module ensures proper evolution history and intelligent content merging.
"""

import logging
from typing import List, Dict, Optional, Any
from datetime import datetime, timedelta

from app.models.crystal_models import Crystal, CrystalShard
from app.convex_toolkit.api.formation_convex import mutate_formation_data

logger = logging.getLogger(__name__)

class CrystalEvolutionTracker:
    """Handles crystal evolution tracking and intelligent merging."""
    
    def __init__(self):
        self.evolution_types = {
            "created": "Initial crystal formation",
            "strengthened": "Reinforced with additional evidence",
            "refined": "Core insight refined or clarified", 
            "expanded": "Analysis expanded with new dimensions",
            "contradicted": "Contradictory evidence found",
            "merged": "Merged with another crystal",
            "archived": "Archived due to low relevance"
        }
    
    async def evolve_crystal(
        self,
        user_id: str,
        existing_crystal: Crystal,
        new_crystal: Crystal,
        source_shards: List[CrystalShard],
        formation_run_id: str,
        evolution_type: str = "strengthened"
    ) -> Crystal:
        """
        Evolve an existing crystal with new information.
        
        Args:
            user_id: User ID
            existing_crystal: The crystal to evolve
            new_crystal: New crystal with updates
            source_shards: Shards that triggered this evolution
            formation_run_id: Current formation run ID for tracking
            evolution_type: Type of evolution (strengthened, refined, etc.)
        """
        try:
            logger.info(f"🔄 [CRYSTAL EVOLUTION] Evolving crystal '{existing_crystal.name}' ({evolution_type})")
            
            # Create evolution history entry
            evolution_entry = self._create_evolution_entry(
                evolution_type, source_shards, new_crystal, formation_run_id
            )
            
            # Intelligently merge content
            evolved_crystal = self._merge_crystal_content(existing_crystal, new_crystal)
            
            # Update programmatic fields (only add evolution entry if it was created successfully)
            self._update_programmatic_fields(evolved_crystal, source_shards, evolution_entry)
            
            # Track evolution in formation system (only if evolution entry was created)
            if evolution_entry:
                await self._track_evolution_in_formation(
                    user_id, formation_run_id, existing_crystal.crystal_id, evolution_entry
                )
            
            logger.info(f"✅ [CRYSTAL EVOLUTION] Successfully evolved crystal '{evolved_crystal.name}'")
            return evolved_crystal
            
        except Exception as e:
            logger.error(f"❌ [CRYSTAL EVOLUTION] Error evolving crystal: {str(e)}")
            raise
    
    def _create_evolution_entry(
        self,
        evolution_type: str,
        source_shards: List[CrystalShard],
        new_crystal: Crystal,
        formation_run_id: str
    ) -> Dict[str, Any]:
        """Create evolution history entry matching the EvolutionHistory model schema."""
        # Get the first available shard ID as the triggering shard
        triggering_shard_id = next((s.convex_id for s in source_shards if s.convex_id), None)
        
        # If no shard ID available, use a placeholder that indicates the issue
        if not triggering_shard_id:
            logger.warning(f"No triggering shard ID available for evolution entry - using placeholder")
            triggering_shard_id = f"missing_shard_id_{formation_run_id}"
        
        # Create description with additional context
        base_description = self.evolution_types.get(evolution_type, "Crystal updated")
        detailed_description = f"{base_description} from {len(source_shards)} shards (formation: {formation_run_id})"
        
        return {
            "timestamp": int(datetime.now().timestamp() * 1000),
            "change_type": evolution_type,  # Must be one of: strengthened, weakened, refined, contradicted
            "description": detailed_description,
            "triggering_shard_id": triggering_shard_id  # Required field - single shard ID
        }
    
    def _merge_crystal_content(self, existing: Crystal, new: Crystal) -> Crystal:
        """Intelligently merge crystal content."""
        try:
            # Start with existing crystal as base, but exclude archival fields
            # Evolution means the crystal is active and relevant, so it should never be archived
            existing_dict = existing.__dict__.copy()
            existing_dict.pop('archived', None)
            existing_dict.pop('archived_at', None)
            evolved = Crystal(**existing_dict)
            
            # Merge core insight (most critical)
            evolved.core_insight = self._merge_core_insights(existing.core_insight, new.core_insight)
            
            # Merge detailed analysis
            evolved.detailed_analysis = self._merge_detailed_analysis(
                existing.detailed_analysis, new.detailed_analysis
            )
            
            # Merge supporting quotes
            evolved.supporting_quotes = self._merge_supporting_quotes(
                existing.supporting_quotes, new.supporting_quotes
            )
            
            # Update dimensions if new ones are more comprehensive
            if new.secondary_dimensions and len(new.secondary_dimensions) > len(existing.secondary_dimensions or []):
                evolved.secondary_dimensions = list(set((existing.secondary_dimensions or []) + new.secondary_dimensions))
            
            # Update contradiction analysis if new one is provided
            if new.contradiction_analysis:
                evolved.contradiction_analysis = new.contradiction_analysis
            
            # Update confidence if new one is higher
            confidence_levels = {"developing": 1, "moderate": 2, "high": 3, "very_high": 4}
            existing_level = confidence_levels.get(existing.confidence_score, 1)
            new_level = confidence_levels.get(new.confidence_score, 1)
            
            if new_level > existing_level:
                evolved.confidence_score = new.confidence_score
            
            return evolved
            
        except Exception as e:
            logger.error(f"Error merging crystal content: {str(e)}")
            return existing
    
    def _merge_core_insights(self, existing: str, new: str) -> str:
        """Intelligently merge core insights."""
        if not existing:
            return new or ""
        if not new:
            return existing
        
        # If new insight is significantly longer and different, it might be an evolution
        if len(new) > len(existing) * 1.5 and self._text_similarity(existing, new) < 0.8:
            return f"{new} (evolved from: {existing[:100]}...)"
        
        # If they're similar, keep the longer/more detailed one
        if len(new) > len(existing):
            return new
        else:
            return existing
    
    def _merge_detailed_analysis(self, existing: str, new: str) -> str:
        """Merge detailed analysis sections."""
        if not existing:
            return new or ""
        if not new:
            return existing
        
        # Add new analysis as an evolution section
        timestamp = datetime.now().strftime("%Y-%m-%d")
        return f"{existing}\n\n--- Evolution Update ({timestamp}) ---\n{new}"
    
    def _merge_supporting_quotes(self, existing: List[str], new: List[str]) -> List[str]:
        """Merge supporting quotes, removing duplicates."""
        if not existing:
            return new or []
        if not new:
            return existing
        
        # Combine and deduplicate
        combined = list(set(existing + new))
        
        # Limit to reasonable number
        return combined[:20]  # Keep top 20 quotes
    
    def _update_programmatic_fields(
        self,
        crystal: Crystal,
        source_shards: List[CrystalShard],
        evolution_entry: Optional[Dict[str, Any]]
    ):
        """Update programmatic fields after evolution."""
        now = int(datetime.now().timestamp() * 1000)
        
        # Evolution tracking - only add entry if it was created successfully
        if evolution_entry:
            crystal.evolution_history = (crystal.evolution_history or []) + [evolution_entry]
        crystal.last_evolution = now
        
        # Shard linkage (CRITICAL)
        existing_shard_ids = set(crystal.shardIds or [])
        new_shard_ids = {s.convex_id for s in source_shards if s.convex_id}
        crystal.shardIds = list(existing_shard_ids.union(new_shard_ids))
        
        # Usage and observation tracking
        crystal.observation_count = (crystal.observation_count or 0) + len(source_shards)
        crystal.usage_count = (crystal.usage_count or 0) + 1
        crystal.last_used = now
        
        # Evidence strength
        crystal.evidence_strength = self._calculate_evidence_strength(crystal.observation_count)
        
        # Time span
        crystal.time_span_days = self._calculate_time_span(crystal, source_shards)
        
        # Timestamps
        crystal.updatedAt = now
        crystal.next_review_due = int((datetime.now() + timedelta(days=30)).timestamp() * 1000)
    
    def _calculate_evidence_strength(self, observation_count: int) -> str:
        """Calculate evidence strength based on observation count."""
        if observation_count >= 20:
            return "overwhelming"
        elif observation_count >= 10:
            return "strong"
        elif observation_count >= 5:
            return "moderate"
        else:
            return "weak"
    
    def _calculate_time_span(self, crystal: Crystal, new_shards: List[CrystalShard]) -> int:
        """Calculate time span covered by crystal evidence."""
        try:
            timestamps = []
            
            # Add existing creation time
            if crystal.createdAt:
                timestamps.append(crystal.createdAt)
            
            # Add new shard timestamps
            for shard in new_shards:
                if hasattr(shard, 'createdAt') and shard.createdAt:
                    timestamps.append(shard.createdAt)
                elif hasattr(shard, 'extraction_timestamp') and shard.extraction_timestamp:
                    timestamps.append(shard.extraction_timestamp)
            
            if len(timestamps) < 2:
                return crystal.time_span_days or 1
            
            min_time = min(timestamps)
            max_time = max(timestamps)
            
            # Convert to days
            return max(1, int((max_time - min_time) / (1000 * 60 * 60 * 24)))
            
        except Exception as e:
            logger.error(f"Error calculating time span: {str(e)}")
            return crystal.time_span_days or 1
    
    def _detect_dimension_changes(self, new_crystal: Crystal) -> Dict[str, Any]:
        """Detect changes in crystal dimensions."""
        return {
            "primary_dimension": new_crystal.dimension,
            "secondary_dimensions": new_crystal.secondary_dimensions or [],
            "dimension_count": 1 + len(new_crystal.secondary_dimensions or [])
        }
    
    def _text_similarity(self, text1: str, text2: str) -> float:
        """Calculate text similarity using word overlap."""
        if not text1 or not text2:
            return 0.0
            
        words1 = set(text1.lower().split())
        words2 = set(text2.lower().split())
        
        if not words1 or not words2:
            return 0.0
            
        intersection = words1.intersection(words2)
        union = words1.union(words2)
        
        return len(intersection) / len(union) if union else 0.0
    
    async def _track_evolution_in_formation(
        self,
        user_id: str,
        formation_run_id: str,
        crystal_id: str,
        evolution_entry: Dict[str, Any]
    ):
        """Track crystal evolution in the formation system."""
        try:
            # Use the same pattern as crystal_formation_tracker for successful API calls
            # Map evolution tracking to valid formation fields only
            allowed_fields = {
                "clusters_formed", "completed_at", "crystals_created", "crystals_failed", 
                "duration_ms", "error_message", "formation_version", "input_shard_count", 
                "started_at", "status", "trigger_type", "userId",
                # Additional tracking fields now supported by schema
                "crystal_count", "crystals_updated", "crystals_merged", "crystals_archived",
                "evolution_events", "vector_matches_found", "agent_recommendations_used"
            }
            
            # Build formation data with only allowed fields
            formation_data = {
                "formation_version": "v2.0",
                "userId": user_id,
                "evolution_events": 1,  # Increment evolution events counter
                "timestamp": evolution_entry["timestamp"]  # Will be filtered out if not allowed
            }
            
            # Map evolution type to crystals_updated counter
            change_type = evolution_entry.get("change_type", "strengthened")
            if change_type in ["strengthened", "refined", "updated"]:
                formation_data["crystals_updated"] = 1
            
            # Filter to only include allowed fields
            filtered_data = {k: v for k, v in formation_data.items() if k in allowed_fields}
            
            logger.debug(f"Tracking evolution event for crystal {crystal_id}: {change_type}")
            await mutate_formation_data(
                operation="track_event",
                user_id=user_id,
                runId=formation_run_id,
                data=filtered_data
            )
            
        except Exception as e:
            logger.warning(f"Failed to track evolution in formation system: {str(e)}")
            # Don't fail the whole operation if tracking fails

# Global instance
crystal_evolution_tracker = CrystalEvolutionTracker()

# Convenience functions
async def evolve_existing_crystal(
    user_id: str,
    existing_crystal: Crystal,
    new_crystal: Crystal,
    source_shards: List[CrystalShard],
    formation_run_id: str,
    evolution_type: str = "strengthened"
) -> Crystal:
    """Evolve an existing crystal with new information."""
    return await crystal_evolution_tracker.evolve_crystal(
        user_id, existing_crystal, new_crystal, source_shards, formation_run_id, evolution_type
    )
