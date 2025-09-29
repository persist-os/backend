"""
Crystal Evolution Tracking System

Provides code-based, deterministic evolution tracking instead of AI-interpreted evolution.
This ensures evolution history is programmatically accurate and auditable.
"""

import logging
import time
import uuid
from typing import List, Dict, Any, Optional, Tuple
from dataclasses import dataclass
from enum import Enum

from app.models.crystal_models import Crystal, CrystalShard

logger = logging.getLogger(__name__)


class EvolutionTriggerType(str, Enum):
    """Types of triggers that can cause crystal evolution."""
    HIGH_SIMILARITY = "high_similarity"           # New crystal very similar to existing (>0.80)
    DIMENSION_OVERLAP = "dimension_overlap"       # Same dimension, complementary insights
    EVIDENCE_ACCUMULATION = "evidence_accumulation"  # Multiple new supporting shards
    CONTRADICTION_RESOLUTION = "contradiction_resolution"  # New evidence resolves contradiction
    STRENGTH_UPDATE = "strength_update"           # Evidence strength increase
    CONFIDENCE_BOOST = "confidence_boost"         # Confidence level increase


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


class CrystalEvolutionRecord:
    """Programmatic evolution record with complete audit trail."""
    
    def __init__(
        self,
        trigger_type: EvolutionTriggerType,
        source_crystal_id: str,
        target_crystal_id: str,
        evidence_shards: List[str]
    ):
        self.evolution_id = str(uuid.uuid4())
        self.timestamp = time.time()
        self.trigger_type = trigger_type
        self.source_crystal_id = source_crystal_id
        self.target_crystal_id = target_crystal_id
        self.evidence_shards = evidence_shards
        self.confidence_change = 0.0
        self.strength_change = 0.0
        self.insight_additions = []
        self.metrics = {}
    
    def add_confidence_change(self, old_confidence: str, new_confidence: str):
        """Record confidence level change."""
        confidence_map = {"developing": 1, "moderate": 2, "high": 3, "very_high": 4}
        old_score = confidence_map.get(old_confidence, 1)
        new_score = confidence_map.get(new_confidence, 1)
        self.confidence_change = new_score - old_score
    
    def add_strength_change(self, old_strength: str, new_strength: str):
        """Record evidence strength change."""
        strength_map = {"weak": 1, "moderate": 2, "strong": 3, "overwhelming": 4}
        old_score = strength_map.get(old_strength, 1)
        new_score = strength_map.get(new_strength, 1)
        self.strength_change = new_score - old_score
    
    def add_insight_addition(self, insight: str):
        """Record new insight added during evolution."""
        self.insight_additions.append(insight)
    
    def add_metric(self, key: str, value: Any):
        """Add custom metric for this evolution."""
        self.metrics[key] = value
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for storage."""
        return {
            "evolution_id": self.evolution_id,
            "timestamp": self.timestamp,
            "change_type": self.trigger_type.value,
            "description": f"Evolution triggered by {self.trigger_type.value}",
            "triggering_shard_id": self.evidence_shards[0] if self.evidence_shards else "",
            "source_crystal_id": self.source_crystal_id,
            "target_crystal_id": self.target_crystal_id,
            "evidence_shards": self.evidence_shards,
            "confidence_change": self.confidence_change,
            "strength_change": self.strength_change,
            "insight_additions": self.insight_additions,
            "metrics": self.metrics
        }


class CrystalEvolutionTracker:
    """Manages crystal evolution with programmatic decision-making."""
    
    def __init__(self):
        # Evolution thresholds - LOWERED to prevent duplicate crystal creation
        self.similarity_threshold = 0.50  # Was 0.80 - too high, causing duplicates
        self.dimension_overlap_threshold = 0.60  # Was 0.70 - more lenient matching
        self.evidence_accumulation_threshold = 3  # Was 5 - trigger updates sooner
        self.confidence_boost_threshold = 1  # 1 level increase
        self.strength_boost_threshold = 1    # 1 level increase
    
    def evaluate_evolution_triggers(
        self,
        new_crystal: Crystal,
        existing_crystal: Crystal,
        supporting_evidence: List[CrystalShard],
        similarity_score: float = 0.0
    ) -> List[EvolutionTrigger]:
        """
        Evaluate all possible evolution triggers between crystals.
        
        Returns:
            List of triggered evolution conditions
        """
        triggers = []
        
        # 1. High Similarity Trigger
        if similarity_score >= self.similarity_threshold:
            triggers.append(EvolutionTrigger(
                trigger_type=EvolutionTriggerType.HIGH_SIMILARITY,
                threshold_value=self.similarity_threshold,
                actual_value=similarity_score,
                description=f"High semantic similarity ({similarity_score:.3f}) suggests evolution"
            ))
        
        # 2. Dimension Overlap Trigger
        dimension_overlap = self._calculate_dimension_overlap(new_crystal, existing_crystal)
        if dimension_overlap >= self.dimension_overlap_threshold:
            triggers.append(EvolutionTrigger(
                trigger_type=EvolutionTriggerType.DIMENSION_OVERLAP,
                threshold_value=self.dimension_overlap_threshold,
                actual_value=dimension_overlap,
                description=f"Dimension overlap ({dimension_overlap:.3f}) suggests complementary insights"
            ))
        
        # 3. Evidence Accumulation Trigger
        evidence_count = len(supporting_evidence)
        if evidence_count >= self.evidence_accumulation_threshold:
            triggers.append(EvolutionTrigger(
                trigger_type=EvolutionTriggerType.EVIDENCE_ACCUMULATION,
                threshold_value=self.evidence_accumulation_threshold,
                actual_value=evidence_count,
                description=f"Accumulated {evidence_count} supporting shards"
            ))
        
        # 4. Confidence Boost Trigger
        confidence_improvement = self._calculate_confidence_improvement(new_crystal, existing_crystal)
        if confidence_improvement >= self.confidence_boost_threshold:
            triggers.append(EvolutionTrigger(
                trigger_type=EvolutionTriggerType.CONFIDENCE_BOOST,
                threshold_value=self.confidence_boost_threshold,
                actual_value=confidence_improvement,
                description=f"Confidence improvement of {confidence_improvement} levels"
            ))
        
        # 5. Strength Update Trigger
        strength_improvement = self._calculate_strength_improvement(new_crystal, existing_crystal)
        if strength_improvement >= self.strength_boost_threshold:
            triggers.append(EvolutionTrigger(
                trigger_type=EvolutionTriggerType.STRENGTH_UPDATE,
                threshold_value=self.strength_boost_threshold,
                actual_value=strength_improvement,
                description=f"Evidence strength improvement of {strength_improvement} levels"
            ))
        
        return triggers
    
    async def evolve_crystal_with_evidence(
        self,
        existing_crystal: Crystal,
        new_crystal: Crystal,
        supporting_evidence: List[CrystalShard],
        evolution_triggers: List[EvolutionTrigger],
        user_id: str
    ) -> Tuple[Crystal, CrystalEvolutionRecord]:
        """
        Evolve crystal with new evidence using programmatic logic.
        
        Args:
            existing_crystal: Crystal to be evolved
            new_crystal: New crystal with additional insights
            supporting_evidence: New shards that support evolution
            evolution_triggers: List of triggered evolution conditions
            user_id: User identifier
            
        Returns:
            Tuple of (evolved_crystal, evolution_record)
        """
        try:
            logger.info(f"🔄 [EVOLUTION TRACKER] Evolving crystal '{existing_crystal.name}' with {len(evolution_triggers)} triggers")
            
            # Create evolution record
            primary_trigger = evolution_triggers[0] if evolution_triggers else None
            trigger_type = primary_trigger.trigger_type if primary_trigger else EvolutionTriggerType.EVIDENCE_ACCUMULATION
            
            evolution_record = CrystalEvolutionRecord(
                trigger_type=trigger_type,
                source_crystal_id=new_crystal.crystal_id or "",
                target_crystal_id=existing_crystal.crystal_id,
                evidence_shards=[s.convex_id for s in supporting_evidence if s.convex_id]
            )
            
            # Start with existing crystal
            evolved_crystal = existing_crystal.model_copy(deep=True)
            
            # Programmatic updates based on triggers
            for trigger in evolution_triggers:
                if trigger.trigger_type == EvolutionTriggerType.HIGH_SIMILARITY:
                    # Merge core insights
                    evolved_crystal.core_insight = self._merge_insights(
                        existing_crystal.core_insight, new_crystal.core_insight
                    )
                    
                elif trigger.trigger_type == EvolutionTriggerType.EVIDENCE_ACCUMULATION:
                    # Update observation count
                    evolved_crystal.observation_count = (existing_crystal.observation_count or 0) + len(supporting_evidence)
                    
                elif trigger.trigger_type == EvolutionTriggerType.CONFIDENCE_BOOST:
                    # Update confidence score
                    old_confidence = existing_crystal.confidence_score or "moderate"
                    new_confidence = new_crystal.confidence_score or "moderate"
                    evolved_crystal.confidence_score = self._select_higher_confidence(old_confidence, new_confidence)
                    evolution_record.add_confidence_change(old_confidence, evolved_crystal.confidence_score)
                    
                elif trigger.trigger_type == EvolutionTriggerType.STRENGTH_UPDATE:
                    # Update evidence strength
                    old_strength = existing_crystal.evidence_strength or "moderate"
                    new_strength = new_crystal.evidence_strength or "moderate"
                    evolved_crystal.evidence_strength = self._select_higher_strength(old_strength, new_strength)
                    evolution_record.add_strength_change(old_strength, evolved_crystal.evidence_strength)
            
            # Update programmatic fields
            current_time = time.time()
            evolved_crystal.last_evolution = current_time
            evolved_crystal.updated_at = current_time
            
            # Merge supporting quotes
            existing_quotes = set(existing_crystal.supporting_quotes or [])
            new_quotes = set(new_crystal.supporting_quotes or [])
            evolved_crystal.supporting_quotes = list(existing_quotes.union(new_quotes))
            
            # Update evolution history
            if not evolved_crystal.evolution_history:
                evolved_crystal.evolution_history = []
            evolved_crystal.evolution_history.append(evolution_record.to_dict())
            
            # Add metrics to evolution record
            evolution_record.add_metric("triggers_count", len(evolution_triggers))
            evolution_record.add_metric("evidence_count", len(supporting_evidence))
            evolution_record.add_metric("total_observations", evolved_crystal.observation_count)
            
            logger.info(f"✅ [EVOLUTION TRACKER] Successfully evolved crystal with {len(evolution_triggers)} triggers")
            return evolved_crystal, evolution_record
            
        except Exception as e:
            logger.error(f"❌ [EVOLUTION TRACKER] Error evolving crystal: {str(e)}")
            raise
    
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
    
    def _merge_insights(self, insight1: str, insight2: str) -> str:
        """Merge two core insights intelligently."""
        if not insight1:
            return insight2 or ""
        if not insight2:
            return insight1
        
        # Simple merge strategy - can be enhanced
        if len(insight2) > len(insight1):
            return insight2
        return insight1
    
    def _select_higher_confidence(self, conf1: str, conf2: str) -> str:
        """Select the higher confidence level."""
        confidence_map = {"developing": 1, "moderate": 2, "high": 3, "very_high": 4}
        score1 = confidence_map.get(conf1, 2)
        score2 = confidence_map.get(conf2, 2)
        
        for conf, score in confidence_map.items():
            if score == max(score1, score2):
                return conf
        return "moderate"
    
    def _select_higher_strength(self, strength1: str, strength2: str) -> str:
        """Select the higher evidence strength."""
        strength_map = {"weak": 1, "moderate": 2, "strong": 3, "overwhelming": 4}
        score1 = strength_map.get(strength1, 2)
        score2 = strength_map.get(strength2, 2)
        
        for strength, score in strength_map.items():
            if score == max(score1, score2):
                return strength
        return "moderate"


# Global instance
crystal_evolution_tracker = CrystalEvolutionTracker()

# Convenience functions
def evaluate_evolution_triggers(
    new_crystal: Crystal,
    existing_crystal: Crystal,
    supporting_evidence: List[CrystalShard],
    similarity_score: float = 0.0
) -> List[EvolutionTrigger]:
    """Evaluate evolution triggers between crystals."""
    return crystal_evolution_tracker.evaluate_evolution_triggers(
        new_crystal, existing_crystal, supporting_evidence, similarity_score
    )

async def evolve_crystal_programmatically(
    existing_crystal: Crystal,
    new_crystal: Crystal,
    supporting_evidence: List[CrystalShard],
    evolution_triggers: List[EvolutionTrigger],
    user_id: str
) -> Tuple[Crystal, CrystalEvolutionRecord]:
    """Evolve crystal using programmatic logic."""
    return await crystal_evolution_tracker.evolve_crystal_with_evidence(
        existing_crystal, new_crystal, supporting_evidence, evolution_triggers, user_id
    )
