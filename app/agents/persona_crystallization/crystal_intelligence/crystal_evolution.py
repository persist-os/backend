"""
Master Crystal Evolution System

Handles intelligent crystal evolution with sophisticated decision-making, content merging, and lifecycle management.
Combines programmatic triggers with AI-driven content crystal_intelligence for optimal crystal evolution.

Key Features:
- Intelligent evolution triggers (similarity, dimension overlap, evidence accumulation)
- Sophisticated content merging with fallback strategies
- Comprehensive error handling with graceful degradation
- Formation system integration with detailed tracking
- Bounded growth management for long-term scalability
"""

import logging
from typing import List, Dict, Optional, Any, Tuple
from datetime import datetime, timedelta
from enum import Enum
from dataclasses import dataclass

from app.models.crystal_models import Crystal, CrystalShard
from app.convex_toolkit.api.formation_convex import mutate_formation_data

logger = logging.getLogger(__name__)


class EvolutionTriggerType(str, Enum):
    """Types of triggers that can cause crystal evolution."""
    HIGH_SIMILARITY = "high_similarity"           # New crystal very similar to existing
    DIMENSION_OVERLAP = "dimension_overlap"       # Same dimension, complementary insights
    EVIDENCE_ACCUMULATION = "evidence_accumulation"  # Multiple new supporting shards
    CONFIDENCE_BOOST = "confidence_boost"         # Confidence level increase
    STRENGTH_UPDATE = "strength_update"           # Evidence strength increase
    FORCED_EVOLUTION = "forced_evolution"         # Manual/system-forced evolution


@dataclass
class EvolutionTrigger:
    """Represents a trigger that caused crystal evolution."""
    trigger_type: EvolutionTriggerType
    threshold_value: float
    actual_value: float
    description: str
    
    def is_triggered(self) -> bool:
        """Check if this trigger condition is met."""
        return self.actual_value >= self.threshold_value


@dataclass
class EvolutionDecision:
    """Result of evolution decision analysis."""
    should_evolve: bool
    triggers: List[EvolutionTrigger]
    confidence_score: float
    reason: str
    mab_decision_id: Optional[str] = None  # NEW - track MAB decision for reward feedback

class CrystalEvolutionTracker:
    """Handles intelligent crystal evolution with sophisticated decision-making and content merging."""
    
    def __init__(self):
        # Evolution type definitions (human-readable descriptions)
        self.evolution_types = {
            "created": "This insight was first discovered",
            "strengthened": "New evidence made this insight stronger",
            "refined": "The core understanding was clarified and improved", 
            "expanded": "Additional perspectives and dimensions were added",
            "contradicted": "New information challenged this insight",
            "merged": "This insight was combined with another related one",
            "archived": "This insight became less relevant over time"
        }
        
        # Evolution decision thresholds (tuned for optimal performance)
        # NOTE: similarity_threshold is now dynamic via MAB (get_evolution_threshold)
        self.dimension_overlap_threshold = 0.65  # Dimension overlap threshold
        self.evidence_accumulation_threshold = 3  # Minimum new shards for evolution
        self.confidence_boost_threshold = 1  # Confidence level improvement
        self.strength_boost_threshold = 1  # Evidence strength improvement
        
        # Content merging limits (prevent unbounded growth)
        self.max_evolution_history_entries = 50
        self.max_detailed_analysis_length = 5000  # characters
        self.max_supporting_quotes = 25
    
    async def should_evolve_crystal(
        self,
        existing_crystal: Crystal,
        new_crystal: Crystal,
        source_shards: List[CrystalShard],
        similarity_score: float = 0.0,
        user_id: Optional[str] = None
    ) -> EvolutionDecision:
        """Intelligent decision-making for crystal evolution."""
        triggers = []
        mab_decision_id = None
        
        try:
            # Get personalized similarity threshold via MAB (if user_id provided)
            if user_id:
                from app.background_jobs.crystal_thresholds_mab import get_evolution_threshold
                similarity_threshold, mab_decision_id = await get_evolution_threshold(user_id)
                logger.info(
                    f"[EVOLUTION_MAB] Selected threshold={similarity_threshold} "
                    f"(decision_id={mab_decision_id})"
                )
            else:
                # Fallback to default if no user_id
                similarity_threshold = 0.55
                logger.warning("[EVOLUTION_MAB] No user_id provided, using default threshold=0.55")
            
            # 1. High Similarity Trigger
            if similarity_score >= similarity_threshold:
                triggers.append(EvolutionTrigger(
                    trigger_type=EvolutionTriggerType.HIGH_SIMILARITY,
                    threshold_value=similarity_threshold,
                    actual_value=similarity_score,
                    description=f"This new insight is very similar to an existing one (similarity: {similarity_score:.1%})"
                ))
            
            # 2. Dimension Overlap Trigger
            dimension_overlap = self._calculate_dimension_overlap(existing_crystal, new_crystal)
            if dimension_overlap >= self.dimension_overlap_threshold:
                triggers.append(EvolutionTrigger(
                    trigger_type=EvolutionTriggerType.DIMENSION_OVERLAP,
                    threshold_value=self.dimension_overlap_threshold,
                    actual_value=dimension_overlap,
                    description=f"These insights share common themes and can be combined (overlap: {dimension_overlap:.1%})"
                ))
            
            # 3. Evidence Accumulation Trigger
            evidence_count = len(source_shards)
            if evidence_count >= self.evidence_accumulation_threshold:
                evidence_word = "pieces of evidence" if evidence_count > 1 else "piece of evidence"
                triggers.append(EvolutionTrigger(
                    trigger_type=EvolutionTriggerType.EVIDENCE_ACCUMULATION,
                    threshold_value=self.evidence_accumulation_threshold,
                    actual_value=evidence_count,
                    description=f"You've shared {evidence_count} {evidence_word} that support this insight"
                ))
            
            # 4. Confidence Boost Trigger
            confidence_improvement = self._calculate_confidence_improvement(new_crystal, existing_crystal)
            if confidence_improvement >= self.confidence_boost_threshold:
                confidence_levels = {1: "slightly", 2: "significantly", 3: "dramatically"}
                improvement_word = confidence_levels.get(int(confidence_improvement), "noticeably")
                triggers.append(EvolutionTrigger(
                    trigger_type=EvolutionTriggerType.CONFIDENCE_BOOST,
                    threshold_value=self.confidence_boost_threshold,
                    actual_value=confidence_improvement,
                    description=f"Your confidence in this insight has {improvement_word} increased"
                ))
            
            # 5. Strength Update Trigger
            strength_improvement = self._calculate_strength_improvement(new_crystal, existing_crystal)
            if strength_improvement >= self.strength_boost_threshold:
                strength_levels = {1: "slightly", 2: "significantly", 3: "dramatically"}
                improvement_word = strength_levels.get(int(strength_improvement), "noticeably")
                triggers.append(EvolutionTrigger(
                    trigger_type=EvolutionTriggerType.STRENGTH_UPDATE,
                    threshold_value=self.strength_boost_threshold,
                    actual_value=strength_improvement,
                    description=f"The evidence supporting this insight has become {improvement_word} stronger"
                ))
            
            # Calculate overall confidence score
            confidence_score = min(1.0, len(triggers) * 0.25 + similarity_score * 0.5)
            
            # Decision logic with human-readable reasons
            should_evolve = len(triggers) > 0
            if should_evolve:
                if len(triggers) == 1:
                    reason = "This insight should be updated because one important condition was met"
                else:
                    reason = f"This insight should be updated because {len(triggers)} important conditions were met"
            else:
                reason = "This insight doesn't need updating right now - no significant changes detected"
            
            return EvolutionDecision(
                should_evolve=should_evolve,
                triggers=triggers,
                confidence_score=confidence_score,
                reason=reason,
                mab_decision_id=mab_decision_id
            )
            
        except Exception as e:
            logger.error(f"Error in evolution decision logic: {str(e)}")
            # Fallback to safe evolution
            return EvolutionDecision(
                should_evolve=True,
                triggers=[EvolutionTrigger(
                    trigger_type=EvolutionTriggerType.FORCED_EVOLUTION,
                    threshold_value=0.0,
                    actual_value=1.0,
                    description="This insight was updated as a safety measure to preserve your information"
                )],
                confidence_score=0.5,
                reason="This insight was updated to ensure your information is safely preserved",
                mab_decision_id=None  # No MAB decision on error
            )
    
    async def evolve_crystal(
        self,
        user_id: str,
        existing_crystal: Crystal,
        new_crystal: Crystal,
        source_shards: List[CrystalShard],
        formation_run_id: str,
        evolution_type: str = "strengthened",
        similarity_score: float = 0.0,
        force_evolution: bool = False
    ) -> Crystal:
        """
        Evolve an existing crystal with intelligent decision-making and sophisticated content merging.
        
        Args:
            user_id: User ID
            existing_crystal: The crystal to evolve
            new_crystal: New crystal with updates
            source_shards: Shards that triggered this evolution
            formation_run_id: Current formation run ID for tracking
            evolution_type: Type of evolution (strengthened, refined, etc.)
            similarity_score: Semantic similarity score between crystals
            force_evolution: Force evolution regardless of triggers
        
        Returns:
            Evolved crystal with enhanced content and tracking
        """
        try:
            logger.info(f"🔄 [CRYSTAL EVOLUTION] Analyzing evolution for crystal '{existing_crystal.name}' ({evolution_type})")
            
            # Step 1: Intelligent evolution decision (unless forced)
            mab_decision_id = None
            if not force_evolution:
                decision = await self.should_evolve_crystal(
                    existing_crystal, new_crystal, source_shards, similarity_score, user_id
                )
                mab_decision_id = decision.mab_decision_id
                logger.info(f"🧠 [EVOLUTION DECISION] {decision.reason} (confidence: {decision.confidence_score:.3f})")
                
                if not decision.should_evolve:
                    logger.info(f"⏭️ [CRYSTAL EVOLUTION] Skipping evolution - no triggers met")
                    return existing_crystal
                
                # Log triggered conditions
                for trigger in decision.triggers:
                    logger.info(f"  ✓ {trigger.description}")
            else:
                logger.info(f"🚀 [CRYSTAL EVOLUTION] Forced evolution - bypassing decision logic")
            
            # Step 2: Create evolution history entry
            evolution_entry = self._create_evolution_entry(
                evolution_type, source_shards, new_crystal, formation_run_id
            )
            
            # Step 3: Intelligently merge content with error handling
            try:
                evolved_crystal = self._merge_crystal_content(existing_crystal, new_crystal)
                logger.info(f"✅ [CONTENT MERGE] Successfully merged crystal content")
            except Exception as merge_error:
                logger.error(f"❌ [CONTENT MERGE] Error merging content: {str(merge_error)}")
                # Fallback: use existing crystal with minimal updates
                evolved_crystal = existing_crystal.model_copy(deep=True)
                evolved_crystal.observation_count = (existing_crystal.observation_count or 0) + len(source_shards)
                logger.warning(f"🔄 [CONTENT MERGE] Using fallback merge strategy")
            
            # Step 4: Update programmatic fields with bounds checking
            self._update_programmatic_fields(evolved_crystal, source_shards, evolution_entry)
            
            # Step 5: Track evolution in formation system (with error handling)
            if evolution_entry:
                try:
                    await self._track_evolution_in_formation(
                        user_id, formation_run_id, existing_crystal.crystal_id, evolution_entry
                    )
                    logger.debug(f"📊 [FORMATION TRACKING] Evolution tracked successfully")
                except Exception as tracking_error:
                    logger.warning(f"⚠️ [FORMATION TRACKING] Failed to track evolution: {str(tracking_error)}")
                    # Don't fail the whole operation if tracking fails
            
            logger.info(f"✅ [CRYSTAL EVOLUTION] Successfully evolved crystal '{evolved_crystal.name}'")
            
            # Schedule reward feedback job (background task) if we have a decision_id
            if mab_decision_id:
                try:
                    from app.background_jobs.redis_job_queue import enqueue_job
                    await enqueue_job(
                        job_type="evolution_mab_reward",
                        user_id=user_id,
                        job_data={
                            "decision_id": mab_decision_id,
                            "crystal_id": evolved_crystal.crystal_id
                        },
                        delay_seconds=300  # 5 minutes delay for intelligence computation
                    )
                    logger.info(
                        f"📅 [EVOLUTION_MAB] Scheduled reward job | "
                        f"decision_id={mab_decision_id} | crystal={evolved_crystal.crystal_id}"
                    )
                except Exception as job_error:
                    logger.warning(f"⚠️ [EVOLUTION_MAB] Failed to schedule reward job: {str(job_error)}")
                    # Don't fail evolution if job scheduling fails
            
            return evolved_crystal
            
        except Exception as e:
            logger.error(f"❌ [CRYSTAL EVOLUTION] Critical error evolving crystal: {str(e)}")
            # Graceful fallback: return existing crystal with minimal updates
            try:
                fallback_crystal = existing_crystal.model_copy(deep=True)
                fallback_crystal.observation_count = (existing_crystal.observation_count or 0) + len(source_shards)
                fallback_crystal.last_used = int(datetime.now().timestamp() * 1000)
                logger.warning(f"🚨 [CRYSTAL EVOLUTION] Returning fallback crystal due to error")
                return fallback_crystal
            except Exception as fallback_error:
                logger.error(f"💥 [CRYSTAL EVOLUTION] Even fallback failed: {str(fallback_error)}")
                # Last resort: return original crystal
                return existing_crystal
    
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
        
        # Create human-readable description with context
        base_description = self.evolution_types.get(evolution_type, "This insight was updated")
        
        # Make the description more conversational and clear
        shard_count = len(source_shards)
        if shard_count == 1:
            source_context = "1 new piece of information"
        elif shard_count <= 3:
            source_context = f"{shard_count} new pieces of information"
        else:
            source_context = f"{shard_count} new pieces of supporting information"
        
        detailed_description = f"{base_description} based on {source_context} you shared."
        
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
        """Merge detailed analysis sections with bounds checking."""
        if not existing:
            return (new or "")[:self.max_detailed_analysis_length]
        if not new:
            return existing[:self.max_detailed_analysis_length]
        
        # Add new analysis as an evolution section
        timestamp = datetime.now().strftime("%Y-%m-%d")
        merged = f"{existing}\n\n--- Evolution Update ({timestamp}) ---\n{new}"
        
        # Enforce maximum length to prevent unbounded growth
        if len(merged) > self.max_detailed_analysis_length:
            # Truncate from the beginning, keeping recent evolution updates
            truncated = merged[-self.max_detailed_analysis_length:]
            # Try to start from a complete section if possible
            section_start = truncated.find("--- Evolution Update")
            if section_start > 0:
                truncated = "...\n\n" + truncated[section_start:]
            logger.debug(f"📝 [DETAILED ANALYSIS] Truncated analysis to {len(truncated)} characters")
            return truncated
        
        return merged
    
    def _merge_supporting_quotes(self, existing: List[str], new: List[str]) -> List[str]:
        """Merge supporting quotes, removing duplicates."""
        if not existing:
            return new or []
        if not new:
            return existing
        
        # Combine and deduplicate
        combined = list(set(existing + new))
        
        # Limit to configurable maximum to prevent unbounded growth
        if len(combined) > self.max_supporting_quotes:
            logger.debug(f"💬 [SUPPORTING QUOTES] Trimmed quotes from {len(combined)} to {self.max_supporting_quotes}")
        
        return combined[:self.max_supporting_quotes]
    
    def _update_programmatic_fields(
        self,
        crystal: Crystal,
        source_shards: List[CrystalShard],
        evolution_entry: Optional[Dict[str, Any]]
    ):
        """Update programmatic fields after evolution."""
        now = int(datetime.now().timestamp() * 1000)
        
        # Evolution tracking with bounds checking - only add entry if it was created successfully
        if evolution_entry:
            current_history = crystal.evolution_history or []
            # Enforce maximum evolution history entries to prevent unbounded growth
            if len(current_history) >= self.max_evolution_history_entries:
                # Keep most recent entries, remove oldest
                trimmed_history = current_history[-(self.max_evolution_history_entries - 1):]
                crystal.evolution_history = trimmed_history + [evolution_entry]
                logger.debug(f"🗂️ [EVOLUTION HISTORY] Trimmed history to {len(crystal.evolution_history)} entries")
            else:
                crystal.evolution_history = current_history + [evolution_entry]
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
    
    def _calculate_dimension_overlap(self, crystal1: Crystal, crystal2: Crystal) -> float:
        """Calculate overlap between crystal dimensions."""
        dims1 = {crystal1.dimension} | set(crystal1.secondary_dimensions or [])
        dims2 = {crystal2.dimension} | set(crystal2.secondary_dimensions or [])
        
        intersection = dims1.intersection(dims2)
        union = dims1.union(dims2)
        
        return len(intersection) / len(union) if union else 0.0
    
    def _calculate_confidence_improvement(self, new_crystal: Crystal, existing_crystal: Crystal) -> float:
        """Calculate confidence level improvement."""
        confidence_map = {"developing": 1, "moderate": 2, "high": 3, "very_high": 4}
        
        existing_score = confidence_map.get(existing_crystal.confidence_score or "moderate", 2)
        new_score = confidence_map.get(new_crystal.confidence_score or "moderate", 2)
        
        return max(0, new_score - existing_score)
    
    def _calculate_strength_improvement(self, new_crystal: Crystal, existing_crystal: Crystal) -> float:
        """Calculate evidence strength improvement."""
        strength_map = {"weak": 1, "moderate": 2, "strong": 3, "overwhelming": 4}
        
        existing_score = strength_map.get(existing_crystal.evidence_strength or "moderate", 2)
        new_score = strength_map.get(new_crystal.evidence_strength or "moderate", 2)
        
        return max(0, new_score - existing_score)
    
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
    evolution_type: str = "strengthened",
    similarity_score: float = 0.0,
    force_evolution: bool = False
) -> Crystal:
    """Evolve an existing crystal with intelligent decision-making and sophisticated content merging."""
    return await crystal_evolution_tracker.evolve_crystal(
        user_id, existing_crystal, new_crystal, source_shards, formation_run_id, 
        evolution_type, similarity_score, force_evolution
    )
