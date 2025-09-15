"""
Contradiction Detection Utility

Provides sophisticated contradiction detection algorithms for the Autonomous Persona 
Crystallization System (APCS). Handles nuanced conflicts, distinguishes between 
evolution vs. contradiction, and supports LLM-based analysis for complex cases.

This module follows established utility patterns from the codebase and integrates
with the existing logging and error handling infrastructure.
"""

import logging
import os
import re
from typing import Dict, List, Any, Optional, Tuple, Union
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum
import asyncio

from app.models.persona_crystallization import CrystallizedInsight, PersonaTrace, EvolutionEvent

logger = logging.getLogger(__name__)


class ContradictionType(str, Enum):
    """Types of contradictions that can be detected"""
    DIRECT_CONTRADICTION = "direct_contradiction"
    TEMPORAL_INCONSISTENCY = "temporal_inconsistency"
    PREFERENCE_CONFLICT = "preference_conflict"
    BEHAVIORAL_MISMATCH = "behavioral_mismatch"
    VALUE_CONTRADICTION = "value_contradiction"
    WORKFLOW_CONFLICT = "workflow_conflict"
    COMMUNICATION_STYLE_MISMATCH = "communication_style_mismatch"


class ContradictionSeverity(str, Enum):
    """Severity levels for contradictions"""
    CRITICAL = "critical"      # 0.8-1.0: Complete opposites
    MAJOR = "major"           # 0.6-0.8: Significant conflict
    MODERATE = "moderate"     # 0.4-0.6: Notable inconsistency
    MINOR = "minor"          # 0.2-0.4: Slight discrepancy
    NEGLIGIBLE = "negligible" # 0.0-0.2: Very minor or false positive


@dataclass
class Contradiction:
    """Represents a detected contradiction between insights"""
    insight1_id: str
    insight2_id: str
    contradiction_type: ContradictionType
    severity: float  # 0.0 to 1.0
    confidence: float  # 0.0 to 1.0
    description: str
    evidence: Dict[str, Any]
    detected_at: float = field(default_factory=lambda: datetime.now().timestamp())
    
    @property
    def severity_level(self) -> ContradictionSeverity:
        """Get severity level from numeric score"""
        if self.severity >= 0.8:
            return ContradictionSeverity.CRITICAL
        elif self.severity >= 0.6:
            return ContradictionSeverity.MAJOR
        elif self.severity >= 0.4:
            return ContradictionSeverity.MODERATE
        elif self.severity >= 0.2:
            return ContradictionSeverity.MINOR
        else:
            return ContradictionSeverity.NEGLIGIBLE
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for serialization"""
        return {
            "insight1_id": self.insight1_id,
            "insight2_id": self.insight2_id,
            "contradiction_type": self.contradiction_type.value,
            "severity": self.severity,
            "severity_level": self.severity_level.value,
            "confidence": self.confidence,
            "description": self.description,
            "evidence": self.evidence,
            "detected_at": self.detected_at
        }


@dataclass
class TemporalContradiction(Contradiction):
    """Contradiction that occurs across time"""
    time_span_days: float = 0.0
    is_evolution: bool = False  # True if this is valid evolution, False if contradiction
    evolution_confidence: float = 0.0  # Confidence that this is evolution vs contradiction
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary with temporal information"""
        base_dict = super().to_dict()
        base_dict.update({
            "time_span_days": self.time_span_days,
            "is_evolution": self.is_evolution,
            "evolution_confidence": self.evolution_confidence,
            "temporal": True
        })
        return base_dict


@dataclass
class ContradictionResolution:
    """Suggested resolution for a contradiction"""
    resolution_type: str  # "merge", "keep_newer", "keep_higher_confidence", "manual_review"
    confidence: float
    explanation: str
    suggested_insight: Optional[str] = None
    requires_human_review: bool = False
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for serialization"""
        return {
            "resolution_type": self.resolution_type,
            "confidence": self.confidence,
            "explanation": self.explanation,
            "suggested_insight": self.suggested_insight,
            "requires_human_review": self.requires_human_review
        }


class ContradictionDetector:
    """
    Sophisticated contradiction detection for persona crystallization system.
    
    Provides multiple detection algorithms with LLM integration for nuanced 
    analysis following established patterns from the codebase.
    """
    
    def __init__(self):
        """Initialize contradiction detector with configuration"""
        self.logger = logging.getLogger(f"{__name__}.ContradictionDetector")
        
        # Configuration from environment
        self.enable_llm_analysis = os.environ.get("PERSONA_ENABLE_LLM_CONTRADICTION", "true").lower() == "true"
        self.temporal_threshold_days = float(os.environ.get("PERSONA_TEMPORAL_THRESHOLD_DAYS", "30"))
        self.min_confidence_for_detection = float(os.environ.get("PERSONA_MIN_CONTRADICTION_CONFIDENCE", "0.6"))
        self.evolution_time_window_days = float(os.environ.get("PERSONA_EVOLUTION_TIME_WINDOW", "7"))
        
        # Load contradiction patterns
        self._load_contradiction_patterns()
        
        self.logger.info(f"ContradictionDetector initialized with LLM={self.enable_llm_analysis}, "
                        f"temporal_threshold={self.temporal_threshold_days}d, "
                        f"min_confidence={self.min_confidence_for_detection}")
    
    async def detect_direct_contradictions(
        self, 
        insights: List[CrystallizedInsight]
    ) -> List[Contradiction]:
        """
        Find explicit contradictions between insights.
        
        Detects contradictions like:
        - "I always do X" vs "I never do X"
        - Conflicting preferences
        - Incompatible behavioral patterns
        """
        contradictions = []
        
        try:
            # Compare all pairs of insights
            for i in range(len(insights)):
                for j in range(i + 1, len(insights)):
                    insight1 = insights[i]
                    insight2 = insights[j]
                    
                    # Skip if insights are too similar (might be duplicates)
                    if self._are_insights_similar(insight1, insight2):
                        continue
                    
                    # Check for various types of contradictions
                    contradiction = await self._analyze_insight_pair(insight1, insight2)
                    if contradiction and contradiction.confidence >= self.min_confidence_for_detection:
                        contradictions.append(contradiction)
            
            # Sort by severity (highest first)
            contradictions.sort(key=lambda x: x.severity, reverse=True)
            
            self.logger.debug(f"Detected {len(contradictions)} direct contradictions")
            return contradictions
            
        except Exception as e:
            self.logger.error(f"Error detecting direct contradictions: {e}")
            return []
    
    async def detect_temporal_contradictions(
        self, 
        insights: List[CrystallizedInsight]
    ) -> List[TemporalContradiction]:
        """
        Find temporal contradictions and distinguish from evolution.
        
        Analyzes changes over time to determine:
        - Valid preference changes over time
        - vs. inconsistent statements within short timeframes
        """
        temporal_contradictions = []
        
        try:
            # Group insights by type for temporal analysis
            insights_by_type = self._group_insights_by_type(insights)
            
            for insight_type, type_insights in insights_by_type.items():
                if len(type_insights) < 2:
                    continue
                
                # Sort by creation time
                type_insights.sort(key=lambda x: x.creation_timestamp)
                
                # Analyze temporal pairs
                for i in range(len(type_insights)):
                    for j in range(i + 1, len(type_insights)):
                        insight1 = type_insights[i]  # Earlier
                        insight2 = type_insights[j]  # Later
                        
                        temporal_analysis = await self._analyze_temporal_pair(insight1, insight2)
                        if temporal_analysis:
                            temporal_contradictions.append(temporal_analysis)
            
            # Sort by severity and time span
            temporal_contradictions.sort(key=lambda x: (x.severity, -x.time_span_days), reverse=True)
            
            self.logger.debug(f"Detected {len(temporal_contradictions)} temporal contradictions")
            return temporal_contradictions
            
        except Exception as e:
            self.logger.error(f"Error detecting temporal contradictions: {e}")
            return []
    
    async def suggest_contradiction_resolutions(
        self, 
        contradiction: Contradiction,
        insights: List[CrystallizedInsight]
    ) -> ContradictionResolution:
        """
        Use LLM to suggest how to resolve conflicts.
        
        Provides recommendations for:
        - Contextual preferences
        - Temporal evolution
        - Confidence-based prioritization
        """
        try:
            # Find the conflicting insights
            insight1 = next((i for i in insights if i.insight_id == contradiction.insight1_id), None)
            insight2 = next((i for i in insights if i.insight_id == contradiction.insight2_id), None)
            
            if not insight1 or not insight2:
                return ContradictionResolution(
                    resolution_type="manual_review",
                    confidence=0.0,
                    explanation="Cannot find conflicting insights",
                    requires_human_review=True
                )
            
            # Apply resolution strategies based on contradiction type and evidence
            if contradiction.contradiction_type == ContradictionType.TEMPORAL_INCONSISTENCY:
                return await self._resolve_temporal_contradiction(insight1, insight2, contradiction)
            elif contradiction.severity >= 0.8:
                return await self._resolve_critical_contradiction(insight1, insight2, contradiction)
            else:
                return await self._resolve_moderate_contradiction(insight1, insight2, contradiction)
                
        except Exception as e:
            self.logger.error(f"Error suggesting contradiction resolution: {e}")
            return ContradictionResolution(
                resolution_type="manual_review",
                confidence=0.0,
                explanation=f"Error in resolution analysis: {str(e)}",
                requires_human_review=True
            )
    
    def get_contradiction_statistics(
        self, 
        contradictions: List[Contradiction]
    ) -> Dict[str, Any]:
        """
        Generate statistics about detected contradictions.
        
        Provides analytics for monitoring and improvement.
        """
        try:
            if not contradictions:
                return {
                    "total": 0,
                    "by_type": {},
                    "by_severity": {},
                    "avg_confidence": 0.0,
                    "temporal_ratio": 0.0
                }
            
            # Count by type
            type_counts = {}
            for contradiction in contradictions:
                type_name = contradiction.contradiction_type.value
                type_counts[type_name] = type_counts.get(type_name, 0) + 1
            
            # Count by severity level
            severity_counts = {}
            for contradiction in contradictions:
                severity_level = contradiction.severity_level.value
                severity_counts[severity_level] = severity_counts.get(severity_level, 0) + 1
            
            # Calculate averages
            avg_confidence = sum(c.confidence for c in contradictions) / len(contradictions)
            temporal_count = sum(1 for c in contradictions if isinstance(c, TemporalContradiction))
            temporal_ratio = temporal_count / len(contradictions)
            
            return {
                "total": len(contradictions),
                "by_type": type_counts,
                "by_severity": severity_counts,
                "avg_confidence": avg_confidence,
                "temporal_ratio": temporal_ratio,
                "critical_count": severity_counts.get("critical", 0),
                "requires_attention": severity_counts.get("critical", 0) + severity_counts.get("major", 0)
            }
            
        except Exception as e:
            self.logger.error(f"Error calculating contradiction statistics: {e}")
            return {"error": str(e)}
    
    # Private helper methods
    
    def _load_contradiction_patterns(self):
        """Load patterns for contradiction detection"""
        # Opposing word pairs for direct contradictions
        self.opposing_pairs = [
            ("always", "never"),
            ("love", "hate"),
            ("prefer", "avoid"),
            ("like", "dislike"),
            ("enjoy", "despise"),
            ("morning", "evening"),
            ("early", "late"),
            ("organized", "disorganized"),
            ("planned", "spontaneous"),
            ("quiet", "loud"),
            ("social", "antisocial"),
            ("active", "passive"),
            ("fast", "slow"),
            ("detailed", "brief"),
            ("formal", "casual"),
            ("structured", "flexible")
        ]
        
        # Behavioral contradiction patterns
        self.behavioral_patterns = [
            (r"always (\w+)", r"never \1"),
            (r"I (\w+) when", r"I avoid \1"),
            (r"prefer to (\w+)", r"hate to \1"),
            (r"typically (\w+)", r"rarely \1")
        ]
        
        # Preference intensity modifiers
        self.intensity_modifiers = {
            "always": 1.0,
            "never": 1.0,
            "absolutely": 0.9,
            "definitely": 0.9,
            "usually": 0.7,
            "often": 0.6,
            "sometimes": 0.4,
            "rarely": 0.3,
            "occasionally": 0.3,
            "might": 0.2
        }
    
    def _are_insights_similar(self, insight1: CrystallizedInsight, insight2: CrystallizedInsight) -> bool:
        """Check if two insights are too similar (possible duplicates)"""
        text1 = insight1.crystallized_insight.lower()
        text2 = insight2.crystallized_insight.lower()
        
        # Simple word overlap check
        words1 = set(text1.split())
        words2 = set(text2.split())
        
        if not words1 or not words2:
            return False
        
        overlap = len(words1.intersection(words2))
        smaller_set_size = min(len(words1), len(words2))
        overlap_ratio = overlap / smaller_set_size
        
        return overlap_ratio > 0.8  # 80% overlap suggests similarity
    
    async def _analyze_insight_pair(
        self, 
        insight1: CrystallizedInsight, 
        insight2: CrystallizedInsight
    ) -> Optional[Contradiction]:
        """Analyze a pair of insights for contradictions"""
        try:
            text1 = insight1.crystallized_insight.lower()
            text2 = insight2.crystallized_insight.lower()
            
            # Check for direct word contradictions
            word_contradiction = self._check_word_contradictions(text1, text2)
            if word_contradiction:
                return Contradiction(
                    insight1_id=insight1.insight_id,
                    insight2_id=insight2.insight_id,
                    contradiction_type=ContradictionType.DIRECT_CONTRADICTION,
                    severity=word_contradiction["severity"],
                    confidence=word_contradiction["confidence"],
                    description=word_contradiction["description"],
                    evidence=word_contradiction["evidence"]
                )
            
            # Check for behavioral pattern contradictions
            behavioral_contradiction = self._check_behavioral_contradictions(text1, text2)
            if behavioral_contradiction:
                return Contradiction(
                    insight1_id=insight1.insight_id,
                    insight2_id=insight2.insight_id,
                    contradiction_type=ContradictionType.BEHAVIORAL_MISMATCH,
                    severity=behavioral_contradiction["severity"],
                    confidence=behavioral_contradiction["confidence"],
                    description=behavioral_contradiction["description"],
                    evidence=behavioral_contradiction["evidence"]
                )
            
            # Check for preference conflicts
            preference_contradiction = self._check_preference_conflicts(insight1, insight2)
            if preference_contradiction:
                return Contradiction(
                    insight1_id=insight1.insight_id,
                    insight2_id=insight2.insight_id,
                    contradiction_type=ContradictionType.PREFERENCE_CONFLICT,
                    severity=preference_contradiction["severity"],
                    confidence=preference_contradiction["confidence"],
                    description=preference_contradiction["description"],
                    evidence=preference_contradiction["evidence"]
                )
            
            return None
            
        except Exception as e:
            self.logger.error(f"Error analyzing insight pair: {e}")
            return None
    
    def _check_word_contradictions(self, text1: str, text2: str) -> Optional[Dict[str, Any]]:
        """Check for direct word contradictions"""
        for word1, word2 in self.opposing_pairs:
            if word1 in text1 and word2 in text2:
                # Calculate severity based on context
                severity = 0.8  # Base severity for direct opposites
                
                # Increase severity if words are emphasized
                if any(intensifier in text1 for intensifier in ["always", "never", "absolutely"]):
                    severity = min(1.0, severity + 0.1)
                if any(intensifier in text2 for intensifier in ["always", "never", "absolutely"]):
                    severity = min(1.0, severity + 0.1)
                
                return {
                    "severity": severity,
                    "confidence": 0.8,
                    "description": f"Direct contradiction: '{word1}' vs '{word2}'",
                    "evidence": {
                        "word1": word1,
                        "word2": word2,
                        "text1_snippet": self._extract_snippet(text1, word1),
                        "text2_snippet": self._extract_snippet(text2, word2)
                    }
                }
        
        return None
    
    def _check_behavioral_contradictions(self, text1: str, text2: str) -> Optional[Dict[str, Any]]:
        """Check for behavioral pattern contradictions"""
        for pattern1, pattern2 in self.behavioral_patterns:
            matches1 = re.findall(pattern1, text1)
            matches2 = re.findall(pattern2, text2)
            
            if matches1 and matches2:
                # Check if the captured groups represent the same behavior
                common_behaviors = set(matches1).intersection(set(matches2))
                if common_behaviors:
                    behavior = list(common_behaviors)[0]
                    return {
                        "severity": 0.7,
                        "confidence": 0.7,
                        "description": f"Behavioral contradiction regarding '{behavior}'",
                        "evidence": {
                            "behavior": behavior,
                            "pattern1": pattern1,
                            "pattern2": pattern2,
                            "matches1": matches1,
                            "matches2": matches2
                        }
                    }
        
        return None
    
    def _check_preference_conflicts(
        self, 
        insight1: CrystallizedInsight, 
        insight2: CrystallizedInsight
    ) -> Optional[Dict[str, Any]]:
        """Check for preference conflicts based on insight types and confidence"""
        # If insights are of the same type but have very different content
        if insight1.insight_type == insight2.insight_type:
            # Check confidence levels - conflicting high-confidence insights are more severe
            min_confidence = min(insight1.confidence, insight2.confidence)
            if min_confidence > 0.7:
                # High confidence conflicting insights of the same type
                return {
                    "severity": 0.6,
                    "confidence": min_confidence,
                    "description": f"High-confidence conflicting insights of type '{insight1.insight_type}'",
                    "evidence": {
                        "insight_type": insight1.insight_type,
                        "confidence1": insight1.confidence,
                        "confidence2": insight2.confidence,
                        "same_type_conflict": True
                    }
                }
        
        return None
    
    async def _analyze_temporal_pair(
        self, 
        earlier_insight: CrystallizedInsight, 
        later_insight: CrystallizedInsight
    ) -> Optional[TemporalContradiction]:
        """Analyze temporal pair for evolution vs contradiction"""
        try:
            time_diff_ms = later_insight.creation_timestamp - earlier_insight.creation_timestamp
            time_span_days = time_diff_ms / (1000 * 60 * 60 * 24)
            
            # Skip if time span is too small (likely duplicate or very close insights)
            if time_span_days < 1:
                return None
            
            # Check for basic contradiction
            base_contradiction = await self._analyze_insight_pair(earlier_insight, later_insight)
            if not base_contradiction:
                return None
            
            # Determine if this is evolution or contradiction
            is_evolution = False
            evolution_confidence = 0.0
            
            # Factors that suggest evolution:
            # 1. Longer time span
            # 2. Evolution history in the later insight
            # 3. Gradual confidence changes
            
            if time_span_days > self.evolution_time_window_days:
                evolution_confidence += 0.3
            
            if later_insight.evolution_history:
                evolution_confidence += 0.4
                is_evolution = True
            
            # Check for gradual confidence change (suggests natural evolution)
            confidence_diff = abs(later_insight.confidence - earlier_insight.confidence)
            if confidence_diff < 0.3:  # Gradual change
                evolution_confidence += 0.2
            
            # Temporal stability suggests resistance to change
            avg_stability = (earlier_insight.temporal_stability + later_insight.temporal_stability) / 2
            if avg_stability > 0.7 and not is_evolution:
                # High stability but contradicting - likely real contradiction
                evolution_confidence -= 0.3
            
            evolution_confidence = max(0.0, min(1.0, evolution_confidence))
            
            # Adjust severity based on evolution likelihood
            adjusted_severity = base_contradiction.severity
            if evolution_confidence > 0.6:
                adjusted_severity *= (1.0 - evolution_confidence * 0.5)  # Reduce severity for likely evolution
            
            return TemporalContradiction(
                insight1_id=base_contradiction.insight1_id,
                insight2_id=base_contradiction.insight2_id,
                contradiction_type=ContradictionType.TEMPORAL_INCONSISTENCY,
                severity=adjusted_severity,
                confidence=base_contradiction.confidence,
                description=f"Temporal change over {time_span_days:.1f} days: {base_contradiction.description}",
                evidence={
                    **base_contradiction.evidence,
                    "time_span_days": time_span_days,
                    "evolution_indicators": {
                        "has_evolution_history": bool(later_insight.evolution_history),
                        "avg_temporal_stability": avg_stability,
                        "confidence_change": confidence_diff
                    }
                },
                time_span_days=time_span_days,
                is_evolution=is_evolution,
                evolution_confidence=evolution_confidence
            )
            
        except Exception as e:
            self.logger.error(f"Error analyzing temporal pair: {e}")
            return None
    
    def _group_insights_by_type(self, insights: List[CrystallizedInsight]) -> Dict[str, List[CrystallizedInsight]]:
        """Group insights by their type for temporal analysis"""
        groups = {}
        for insight in insights:
            insight_type = insight.insight_type or "unknown"
            if insight_type not in groups:
                groups[insight_type] = []
            groups[insight_type].append(insight)
        return groups
    
    async def _resolve_temporal_contradiction(
        self, 
        insight1: CrystallizedInsight, 
        insight2: CrystallizedInsight, 
        contradiction: Contradiction
    ) -> ContradictionResolution:
        """Resolve temporal contradictions"""
        # For temporal contradictions, prefer the newer insight with higher confidence
        if isinstance(contradiction, TemporalContradiction) and contradiction.is_evolution:
            return ContradictionResolution(
                resolution_type="keep_newer",
                confidence=0.8,
                explanation="Detected natural evolution of preferences over time",
                suggested_insight=insight2.crystallized_insight,
                requires_human_review=False
            )
        
        # For contradictions over short time spans, flag for review
        if hasattr(contradiction, 'time_span_days') and contradiction.time_span_days < 7:
            return ContradictionResolution(
                resolution_type="manual_review",
                confidence=0.6,
                explanation="Rapid contradiction within short timeframe requires human review",
                requires_human_review=True
            )
        
        # Default to confidence-based resolution
        if insight2.confidence > insight1.confidence + 0.2:
            return ContradictionResolution(
                resolution_type="keep_higher_confidence",
                confidence=0.7,
                explanation=f"Keeping insight with higher confidence ({insight2.confidence:.2f} vs {insight1.confidence:.2f})",
                suggested_insight=insight2.crystallized_insight,
                requires_human_review=False
            )
        
        return ContradictionResolution(
            resolution_type="manual_review",
            confidence=0.5,
            explanation="Temporal contradiction requires human analysis",
            requires_human_review=True
        )
    
    async def _resolve_critical_contradiction(
        self, 
        insight1: CrystallizedInsight, 
        insight2: CrystallizedInsight, 
        contradiction: Contradiction
    ) -> ContradictionResolution:
        """Resolve critical contradictions"""
        return ContradictionResolution(
            resolution_type="manual_review",
            confidence=0.9,
            explanation=f"Critical contradiction (severity: {contradiction.severity:.2f}) requires human intervention",
            requires_human_review=True
        )
    
    async def _resolve_moderate_contradiction(
        self, 
        insight1: CrystallizedInsight, 
        insight2: CrystallizedInsight, 
        contradiction: Contradiction
    ) -> ContradictionResolution:
        """Resolve moderate contradictions"""
        # Use confidence-based resolution for moderate contradictions
        confidence_diff = abs(insight1.confidence - insight2.confidence)
        
        if confidence_diff > 0.2:
            higher_confidence_insight = insight1 if insight1.confidence > insight2.confidence else insight2
            return ContradictionResolution(
                resolution_type="keep_higher_confidence",
                confidence=0.7,
                explanation=f"Resolved based on confidence difference ({confidence_diff:.2f})",
                suggested_insight=higher_confidence_insight.crystallized_insight,
                requires_human_review=False
            )
        
        # If confidences are similar, suggest merging
        return ContradictionResolution(
            resolution_type="merge",
            confidence=0.6,
            explanation="Similar confidence levels suggest need for contextual merging",
            suggested_insight=f"Context-dependent preference: {insight1.crystallized_insight} in some situations, {insight2.crystallized_insight} in others",
            requires_human_review=True
        )
    
    def _extract_snippet(self, text: str, keyword: str, context_words: int = 5) -> str:
        """Extract snippet around keyword for evidence"""
        words = text.split()
        try:
            keyword_index = next(i for i, word in enumerate(words) if keyword in word.lower())
            start = max(0, keyword_index - context_words)
            end = min(len(words), keyword_index + context_words + 1)
            snippet = " ".join(words[start:end])
            return f"...{snippet}..." if start > 0 or end < len(words) else snippet
        except StopIteration:
            # Keyword not found in words, return first part of text
            return f"{' '.join(words[:context_words * 2])}..."
