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

from app.models.crystal_models import Crystal
from app.models.shard_models import CrystalShard
from app.convex_toolkit.api.formation_convex import mutate_formation_data
from app.agents.persona_crystallization.entities.lifecycle import LifecycleManager
from app.agents.persona_crystallization.entities.consolidation import consolidation_engine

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
    
    def __init__(self, user_id: str):
        self.user_id = user_id
        self.lifecycle_manager = LifecycleManager()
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
        """Intelligent decision-making for crystal evolution using LifecycleManager."""
        try:
            # Use LifecycleManager to determine if crystal should evolve
            new_stage = await self.lifecycle_manager.determine_stage(
                entity=existing_crystal,
                user_id=user_id,
                additional_context={
                    "new_evidence_count": len(source_shards),
                    "similarity_score": similarity_score,
                    "new_crystal_confidence": new_crystal.confidence
                }
            )
            
            # Determine if evolution should occur
            should_evolve = new_stage != existing_crystal.lifecycle_stage
            
            # Create evolution triggers based on the decision
            triggers = []
            if should_evolve:
                # Create a trigger based on the stage change
                trigger = EvolutionTrigger(
                    trigger_type=EvolutionTriggerType.CONFIDENCE_BOOST,
                    threshold_value=0.5,  # Default threshold
                    actual_value=similarity_score,
                    description=f"Lifecycle stage evolution: {existing_crystal.lifecycle_stage} → {new_stage}"
                )
                triggers.append(trigger)
            
            # Calculate confidence score based on similarity and evidence
            confidence_score = min(1.0, similarity_score + (len(source_shards) * 0.1))
            
            # Generate reason for the decision
            if should_evolve:
                reason = f"LifecycleManager recommends evolution from {existing_crystal.lifecycle_stage} to {new_stage} based on {len(source_shards)} new evidence pieces"
            else:
                reason = f"LifecycleManager recommends staying at {existing_crystal.lifecycle_stage} - insufficient evidence for evolution"
            
            return EvolutionDecision(
                should_evolve=should_evolve,
                triggers=triggers,
                confidence_score=confidence_score,
                reason=reason,
                mab_decision_id=None  # MAB integration handled separately
            )
            
        except Exception as e:
            logger.error(f"Error in should_evolve_crystal: {str(e)}", exc_info=True)
            # Fallback: return decision to not evolve
            return EvolutionDecision(
                should_evolve=False,
                triggers=[],
                confidence_score=0.0,
                reason=f"Error determining evolution: {str(e)}",
                mab_decision_id=None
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
            # Step 1: Intelligent evolution decision (unless forced)
            mab_decision_id = None
            if not force_evolution:
                decision = await self.should_evolve_crystal(
                    existing_crystal, new_crystal, source_shards, similarity_score, user_id
                )
                mab_decision_id = decision.mab_decision_id
                logger.info(f"🧠 [EVOLUTION DECISION] {decision.reason} (confidence: {decision.confidence_score:.3f})")
                
                if not decision.should_evolve:
                    return existing_crystal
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
    
    async def _merge_crystal_content(self, existing: Crystal, new: Crystal) -> Crystal:
        """Intelligently merge crystal content using Crystal.absorb() method."""
        try:
            # Use Crystal's built-in absorb method for intelligent merging
            # The absorb method handles LLM guidance and evidence merging internally
            return existing.absorb(new)
            
        except Exception as e:
            logger.error(f"Error merging crystal content: {str(e)}")
            return existing
    
    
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
        from app.agents.persona_crystallization.crystal_intelligence.crystal_helpers import calculate_evidence_strength
        return calculate_evidence_strength(observation_count)
    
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
    
    
    def _calculate_confidence_improvement(self, new_crystal: Crystal, existing_crystal: Crystal) -> float:
        """Calculate confidence level improvement."""
        from app.agents.persona_crystallization.crystal_intelligence.crystal_helpers import calculate_confidence_improvement
        return calculate_confidence_improvement(new_crystal, existing_crystal)
    
    def _calculate_strength_improvement(self, new_crystal: Crystal, existing_crystal: Crystal) -> float:
        """Calculate evidence strength improvement."""
        from app.agents.persona_crystallization.crystal_intelligence.crystal_helpers import calculate_strength_improvement
        return calculate_strength_improvement(new_crystal, existing_crystal)
    
    def _text_similarity(self, text1: str, text2: str) -> float:
        """Calculate text similarity using word overlap."""
        from app.agents.persona_crystallization.crystal_intelligence.crystal_helpers import text_similarity
        return text_similarity(text1, text2)
    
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

# Global instance - will be initialized per user when needed
crystal_evolution_tracker = None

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
    # Create tracker instance for this user
    tracker = CrystalEvolutionTracker(user_id)
    return await tracker.evolve_crystal(
        user_id, existing_crystal, new_crystal, source_shards, formation_run_id, 
        evolution_type, similarity_score, force_evolution
    )
