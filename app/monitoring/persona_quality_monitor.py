"""
Persona Quality Monitor

Provides comprehensive quality monitoring and validation for the Autonomous Persona 
Crystallization System (APCS). Validates trace extraction quality, crystallization 
accuracy, and overall persona coherence.

This module follows established monitoring patterns from the codebase and provides
non-intrusive quality assessment that doesn't impact system performance.
"""

import logging
import os
from datetime import datetime
from typing import Dict, List, Any
from dataclasses import dataclass, field
from enum import Enum

from ..models.persona_crystallization import (
    PersonaTrace, 
    CrystallizedInsight, 
    TraceType
)

logger = logging.getLogger(__name__)


class QualityLevel(str, Enum):
    """Quality assessment levels"""
    EXCELLENT = "excellent"
    GOOD = "good"
    FAIR = "fair"
    POOR = "poor"
    CRITICAL = "critical"


@dataclass
class QualityMetrics:
    """Quality metrics for various aspects of persona processing"""
    score: float = field(default=0.0)  # 0.0 to 1.0
    level: QualityLevel = field(default=QualityLevel.FAIR)
    details: Dict[str, Any] = field(default_factory=dict)
    warnings: List[str] = field(default_factory=list)
    errors: List[str] = field(default_factory=list)
    timestamp: float = field(default_factory=lambda: datetime.now().timestamp())


@dataclass
class TraceQualityReport:
    """Comprehensive quality report for trace extraction"""
    overall_quality: QualityMetrics
    verbatim_preservation: QualityMetrics
    insight_derivation: QualityMetrics
    confidence_calibration: QualityMetrics
    categorization_accuracy: QualityMetrics
    linguistic_marker_usage: QualityMetrics
    trace_count: int
    processing_time_ms: float
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for serialization"""
        return {
            "overall_quality": self.overall_quality.__dict__,
            "verbatim_preservation": self.verbatim_preservation.__dict__,
            "insight_derivation": self.insight_derivation.__dict__,
            "confidence_calibration": self.confidence_calibration.__dict__,
            "categorization_accuracy": self.categorization_accuracy.__dict__,
            "linguistic_marker_usage": self.linguistic_marker_usage.__dict__,
            "trace_count": self.trace_count,
            "processing_time_ms": self.processing_time_ms,
            "timestamp": datetime.now().timestamp()
        }


@dataclass
class CrystallizationQualityReport:
    """Quality report for insight crystallization"""
    overall_quality: QualityMetrics
    multi_trace_validation: QualityMetrics
    temporal_consistency: QualityMetrics
    contradiction_detection: QualityMetrics
    confidence_accuracy: QualityMetrics
    pattern_recognition: QualityMetrics
    insight_count: int
    supporting_traces_avg: float
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for serialization"""
        return {
            "overall_quality": self.overall_quality.__dict__,
            "multi_trace_validation": self.multi_trace_validation.__dict__,
            "temporal_consistency": self.temporal_consistency.__dict__,
            "contradiction_detection": self.contradiction_detection.__dict__,
            "confidence_accuracy": self.confidence_accuracy.__dict__,
            "pattern_recognition": self.pattern_recognition.__dict__,
            "insight_count": self.insight_count,
            "supporting_traces_avg": self.supporting_traces_avg,
            "timestamp": datetime.now().timestamp()
        }


class PersonaQualityMonitor:
    """
    Comprehensive quality monitoring for persona crystallization system.
    
    Provides non-intrusive quality validation and metrics collection following
    established monitoring patterns from the codebase.
    """
    
    def __init__(self):
        """Initialize quality monitor with configuration"""
        self.logger = logging.getLogger(f"{__name__}.PersonaQualityMonitor")
        
        # Configuration from environment
        self.min_verbatim_accuracy = float(os.environ.get("PERSONA_MIN_VERBATIM_ACCURACY", "0.95"))
        self.min_confidence_threshold = float(os.environ.get("PERSONA_MIN_CONFIDENCE", "0.3"))
        self.max_confidence_threshold = float(os.environ.get("PERSONA_MAX_CONFIDENCE", "0.95"))
        self.min_supporting_traces = int(os.environ.get("PERSONA_MIN_SUPPORTING_TRACES", "2"))
        
        self.logger.info(f"PersonaQualityMonitor initialized with thresholds: "
                        f"verbatim={self.min_verbatim_accuracy}, "
                        f"confidence=[{self.min_confidence_threshold}, {self.max_confidence_threshold}], "
                        f"min_traces={self.min_supporting_traces}")
    
    async def validate_trace_extraction_quality(
        self, 
        conversation: Dict[str, Any], 
        extracted_traces: List[PersonaTrace]
    ) -> TraceQualityReport:
        """
        Validate that trace extraction meets quality standards.
        
        Checks:
        - Verbatim quotes are preserved exactly
        - Insights are derived from actual content  
        - Confidence scores correlate with linguistic markers
        - All trace types are properly categorized
        """
        start_time = datetime.now()
        
        try:
            # Initialize quality metrics
            overall_quality = QualityMetrics()
            verbatim_preservation = await self._validate_verbatim_preservation(conversation, extracted_traces)
            insight_derivation = await self._validate_insight_derivation(conversation, extracted_traces)
            confidence_calibration = await self._validate_confidence_calibration(extracted_traces)
            categorization_accuracy = await self._validate_categorization(extracted_traces)
            linguistic_marker_usage = await self._validate_linguistic_markers(extracted_traces)
            
            # Calculate overall quality score
            quality_scores = [
                verbatim_preservation.score,
                insight_derivation.score,
                confidence_calibration.score,
                categorization_accuracy.score,
                linguistic_marker_usage.score
            ]
            
            overall_score = sum(quality_scores) / len(quality_scores)
            overall_quality.score = overall_score
            overall_quality.level = self._score_to_quality_level(overall_score)
            
            # Collect all warnings and errors
            all_metrics = [verbatim_preservation, insight_derivation, confidence_calibration, 
                          categorization_accuracy, linguistic_marker_usage]
            for metric in all_metrics:
                overall_quality.warnings.extend(metric.warnings)
                overall_quality.errors.extend(metric.errors)
            
            overall_quality.details = {
                "total_traces": len(extracted_traces),
                "trace_types_found": len(set(trace.trace_type for trace in extracted_traces)),
                "avg_confidence": sum(trace.confidence for trace in extracted_traces) / max(len(extracted_traces), 1),
                "component_scores": {
                    "verbatim_preservation": verbatim_preservation.score,
                    "insight_derivation": insight_derivation.score,
                    "confidence_calibration": confidence_calibration.score,
                    "categorization_accuracy": categorization_accuracy.score,
                    "linguistic_marker_usage": linguistic_marker_usage.score
                }
            }
            
            processing_time = (datetime.now() - start_time).total_seconds() * 1000
            
            return TraceQualityReport(
                overall_quality=overall_quality,
                verbatim_preservation=verbatim_preservation,
                insight_derivation=insight_derivation,
                confidence_calibration=confidence_calibration,
                categorization_accuracy=categorization_accuracy,
                linguistic_marker_usage=linguistic_marker_usage,
                trace_count=len(extracted_traces),
                processing_time_ms=processing_time
            )
            
        except Exception as e:
            self.logger.error(f"Error validating trace extraction quality: {e}")
            error_quality = QualityMetrics(
                score=0.0,
                level=QualityLevel.CRITICAL,
                errors=[f"Quality validation failed: {str(e)}"]
            )
            processing_time = (datetime.now() - start_time).total_seconds() * 1000
            
            return TraceQualityReport(
                overall_quality=error_quality,
                verbatim_preservation=error_quality,
                insight_derivation=error_quality,
                confidence_calibration=error_quality,
                categorization_accuracy=error_quality,
                linguistic_marker_usage=error_quality,
                trace_count=len(extracted_traces),
                processing_time_ms=processing_time
            )
    
    async def validate_crystallization_quality(
        self, 
        traces: List[PersonaTrace], 
        insights: List[CrystallizedInsight]
    ) -> CrystallizationQualityReport:
        """
        Validate insight crystallization quality.
        
        Checks:
        - Multi-trace validation (insights require multiple supporting traces)
        - Temporal consistency (patterns appear across timeframes)  
        - Contradiction detection and flagging
        - Confidence calibration accuracy
        """
        start_time = datetime.now()
        
        try:
            # Initialize quality metrics
            overall_quality = QualityMetrics()
            multi_trace_validation = await self._validate_multi_trace_support(traces, insights)
            temporal_consistency = await self._validate_temporal_consistency(insights)
            contradiction_detection = await self._validate_contradiction_detection(insights)
            confidence_accuracy = await self._validate_crystallization_confidence(traces, insights)
            pattern_recognition = await self._validate_pattern_recognition(traces, insights)
            
            # Calculate overall quality score
            quality_scores = [
                multi_trace_validation.score,
                temporal_consistency.score,
                contradiction_detection.score,
                confidence_accuracy.score,
                pattern_recognition.score
            ]
            
            overall_score = sum(quality_scores) / len(quality_scores)
            overall_quality.score = overall_score
            overall_quality.level = self._score_to_quality_level(overall_score)
            
            # Collect all warnings and errors
            all_metrics = [multi_trace_validation, temporal_consistency, contradiction_detection,
                          confidence_accuracy, pattern_recognition]
            for metric in all_metrics:
                overall_quality.warnings.extend(metric.warnings)
                overall_quality.errors.extend(metric.errors)
            
            # Calculate supporting traces average
            supporting_traces_avg = (
                sum(len(insight.supporting_traces) for insight in insights) / max(len(insights), 1)
            )
            
            overall_quality.details = {
                "total_insights": len(insights),
                "total_traces_used": len(traces),
                "avg_supporting_traces": supporting_traces_avg,
                "avg_confidence": sum(insight.confidence for insight in insights) / max(len(insights), 1),
                "component_scores": {
                    "multi_trace_validation": multi_trace_validation.score,
                    "temporal_consistency": temporal_consistency.score,
                    "contradiction_detection": contradiction_detection.score,
                    "confidence_accuracy": confidence_accuracy.score,
                    "pattern_recognition": pattern_recognition.score
                }
            }
            
            return CrystallizationQualityReport(
                overall_quality=overall_quality,
                multi_trace_validation=multi_trace_validation,
                temporal_consistency=temporal_consistency,
                contradiction_detection=contradiction_detection,
                confidence_accuracy=confidence_accuracy,
                pattern_recognition=pattern_recognition,
                insight_count=len(insights),
                supporting_traces_avg=supporting_traces_avg
            )
            
        except Exception as e:
            self.logger.error(f"Error validating crystallization quality: {e}")
            error_quality = QualityMetrics(
                score=0.0,
                level=QualityLevel.CRITICAL,
                errors=[f"Crystallization quality validation failed: {str(e)}"]
            )
            
            return CrystallizationQualityReport(
                overall_quality=error_quality,
                multi_trace_validation=error_quality,
                temporal_consistency=error_quality,
                contradiction_detection=error_quality,
                confidence_accuracy=error_quality,
                pattern_recognition=error_quality,
                insight_count=len(insights),
                supporting_traces_avg=0.0
            )
    
    def calculate_persona_consistency_score(
        self, 
        insights: List[CrystallizedInsight]
    ) -> float:
        """
        Calculate overall consistency of user's persona profile.
        
        Checks:
        - Logical contradictions
        - Temporal coherence  
        - Confidence distribution
        """
        if not insights:
            return 0.0
        
        try:
            # Check for logical contradictions
            contradiction_penalty = self._calculate_contradiction_penalty(insights)
            
            # Check temporal coherence
            temporal_score = self._calculate_temporal_coherence(insights)
            
            # Check confidence distribution (avoid overconfidence or underconfidence)
            confidence_distribution_score = self._calculate_confidence_distribution_score(insights)
            
            # Weighted combination
            consistency_score = (
                (1.0 - contradiction_penalty) * 0.4 +  # Contradictions are heavily penalized
                temporal_score * 0.3 +                 # Temporal coherence is important
                confidence_distribution_score * 0.3    # Balanced confidence is good
            )
            
            return max(0.0, min(1.0, consistency_score))
            
        except Exception as e:
            self.logger.error(f"Error calculating persona consistency: {e}")
            return 0.0
    
    # Private helper methods
    
    async def _validate_verbatim_preservation(
        self, 
        conversation: Dict[str, Any], 
        traces: List[PersonaTrace]
    ) -> QualityMetrics:
        """Validate that verbatim quotes are preserved exactly"""
        quality = QualityMetrics()
        
        try:
            if not traces:
                quality.score = 1.0
                quality.level = QualityLevel.EXCELLENT
                return quality
            
            # Extract all conversation text
            conversation_text = self._extract_conversation_text(conversation)
            
            exact_matches = 0
            fuzzy_matches = 0
            total_traces = len(traces)
            
            for trace in traces:
                quote = trace.verbatim_quote.strip()
                if quote in conversation_text:
                    exact_matches += 1
                elif self._fuzzy_match(quote, conversation_text):
                    fuzzy_matches += 1
                    quality.warnings.append(f"Fuzzy match for quote: '{quote[:50]}...'")
                else:
                    quality.errors.append(f"Quote not found in conversation: '{quote[:50]}...'")
            
            # Calculate score
            exact_score = exact_matches / total_traces
            fuzzy_score = (exact_matches + fuzzy_matches * 0.8) / total_traces
            quality.score = fuzzy_score
            quality.level = self._score_to_quality_level(fuzzy_score)
            
            quality.details = {
                "exact_matches": exact_matches,
                "fuzzy_matches": fuzzy_matches,
                "total_traces": total_traces,
                "exact_match_rate": exact_score,
                "fuzzy_match_rate": fuzzy_score
            }
            
            if fuzzy_score < self.min_verbatim_accuracy:
                quality.errors.append(f"Verbatim accuracy {fuzzy_score:.2f} below threshold {self.min_verbatim_accuracy}")
            
        except Exception as e:
            quality.errors.append(f"Error validating verbatim preservation: {e}")
            quality.score = 0.0
            quality.level = QualityLevel.CRITICAL
        
        return quality
    
    async def _validate_insight_derivation(
        self, 
        conversation: Dict[str, Any], 
        traces: List[PersonaTrace]
    ) -> QualityMetrics:
        """Validate that insights are derived from actual content"""
        quality = QualityMetrics()
        
        try:
            if not traces:
                quality.score = 1.0
                quality.level = QualityLevel.EXCELLENT
                return quality
            
            valid_derivations = 0
            total_traces = len(traces)
            
            for trace in traces:
                # Check if insight is reasonable given the quote and context
                if self._is_insight_reasonable(trace):
                    valid_derivations += 1
                else:
                    quality.warnings.append(f"Questionable insight derivation for: '{trace.verbatim_quote[:50]}...'")
            
            quality.score = valid_derivations / total_traces
            quality.level = self._score_to_quality_level(quality.score)
            
            quality.details = {
                "valid_derivations": valid_derivations,
                "total_traces": total_traces,
                "derivation_accuracy": quality.score
            }
            
        except Exception as e:
            quality.errors.append(f"Error validating insight derivation: {e}")
            quality.score = 0.0
            quality.level = QualityLevel.CRITICAL
        
        return quality
    
    async def _validate_confidence_calibration(self, traces: List[PersonaTrace]) -> QualityMetrics:
        """Validate confidence scores correlate with linguistic markers"""
        quality = QualityMetrics()
        
        try:
            if not traces:
                quality.score = 1.0
                quality.level = QualityLevel.EXCELLENT
                return quality
            
            well_calibrated = 0
            total_traces = len(traces)
            
            for trace in traces:
                expected_confidence = self._calculate_expected_confidence(trace)
                actual_confidence = trace.confidence
                
                confidence_diff = abs(expected_confidence - actual_confidence)
                if confidence_diff <= 0.2:  # Allow 20% tolerance
                    well_calibrated += 1
                else:
                    quality.warnings.append(
                        f"Confidence miscalibration: expected {expected_confidence:.2f}, "
                        f"got {actual_confidence:.2f} for trace {trace.trace_id[:8]}"
                    )
            
            quality.score = well_calibrated / total_traces
            quality.level = self._score_to_quality_level(quality.score)
            
            quality.details = {
                "well_calibrated": well_calibrated,
                "total_traces": total_traces,
                "calibration_accuracy": quality.score
            }
            
        except Exception as e:
            quality.errors.append(f"Error validating confidence calibration: {e}")
            quality.score = 0.0
            quality.level = QualityLevel.CRITICAL
        
        return quality
    
    async def _validate_categorization(self, traces: List[PersonaTrace]) -> QualityMetrics:
        """Validate trace types are properly categorized"""
        quality = QualityMetrics()
        
        try:
            if not traces:
                quality.score = 1.0
                quality.level = QualityLevel.EXCELLENT
                return quality
            
            correctly_categorized = 0
            total_traces = len(traces)
            
            for trace in traces:
                if self._is_trace_properly_categorized(trace):
                    correctly_categorized += 1
                else:
                    quality.warnings.append(
                        f"Possible miscategorization: {trace.trace_type} for '{trace.verbatim_quote[:50]}...'"
                    )
            
            quality.score = correctly_categorized / total_traces
            quality.level = self._score_to_quality_level(quality.score)
            
            quality.details = {
                "correctly_categorized": correctly_categorized,
                "total_traces": total_traces,
                "categorization_accuracy": quality.score,
                "trace_type_distribution": self._get_trace_type_distribution(traces)
            }
            
        except Exception as e:
            quality.errors.append(f"Error validating categorization: {e}")
            quality.score = 0.0
            quality.level = QualityLevel.CRITICAL
        
        return quality
    
    async def _validate_linguistic_markers(self, traces: List[PersonaTrace]) -> QualityMetrics:
        """Validate proper use of linguistic markers"""
        quality = QualityMetrics()
        
        try:
            if not traces:
                quality.score = 1.0
                quality.level = QualityLevel.EXCELLENT
                return quality
            
            good_marker_usage = 0
            total_traces = len(traces)
            
            for trace in traces:
                if self._has_good_linguistic_markers(trace):
                    good_marker_usage += 1
                else:
                    quality.warnings.append(
                        f"Weak linguistic markers for trace {trace.trace_id[:8]}: {trace.metadata.linguistic_markers}"
                    )
            
            quality.score = good_marker_usage / total_traces
            quality.level = self._score_to_quality_level(quality.score)
            
            quality.details = {
                "good_marker_usage": good_marker_usage,
                "total_traces": total_traces,
                "marker_usage_rate": quality.score
            }
            
        except Exception as e:
            quality.errors.append(f"Error validating linguistic markers: {e}")
            quality.score = 0.0
            quality.level = QualityLevel.CRITICAL
        
        return quality
    
    async def _validate_multi_trace_support(
        self, 
        traces: List[PersonaTrace], 
        insights: List[CrystallizedInsight]
    ) -> QualityMetrics:
        """Validate insights have adequate trace support"""
        quality = QualityMetrics()
        
        try:
            if not insights:
                quality.score = 1.0
                quality.level = QualityLevel.EXCELLENT
                return quality
            
            well_supported = 0
            total_insights = len(insights)
            
            for insight in insights:
                supporting_count = len(insight.supporting_traces)
                if supporting_count >= self.min_supporting_traces:
                    well_supported += 1
                else:
                    quality.warnings.append(
                        f"Insight {insight.insight_id[:8]} has only {supporting_count} supporting traces "
                        f"(minimum: {self.min_supporting_traces})"
                    )
            
            quality.score = well_supported / total_insights
            quality.level = self._score_to_quality_level(quality.score)
            
            quality.details = {
                "well_supported": well_supported,
                "total_insights": total_insights,
                "support_rate": quality.score,
                "avg_supporting_traces": sum(len(i.supporting_traces) for i in insights) / total_insights
            }
            
        except Exception as e:
            quality.errors.append(f"Error validating multi-trace support: {e}")
            quality.score = 0.0
            quality.level = QualityLevel.CRITICAL
        
        return quality
    
    async def _validate_temporal_consistency(self, insights: List[CrystallizedInsight]) -> QualityMetrics:
        """Validate temporal consistency of insights"""
        quality = QualityMetrics()
        
        try:
            quality.score = self._calculate_temporal_coherence(insights)
            quality.level = self._score_to_quality_level(quality.score)
            
            quality.details = {
                "total_insights": len(insights),
                "temporal_coherence_score": quality.score
            }
            
        except Exception as e:
            quality.errors.append(f"Error validating temporal consistency: {e}")
            quality.score = 0.0
            quality.level = QualityLevel.CRITICAL
        
        return quality
    
    async def _validate_contradiction_detection(self, insights: List[CrystallizedInsight]) -> QualityMetrics:
        """Validate contradiction detection and flagging"""
        quality = QualityMetrics()
        
        try:
            contradiction_penalty = self._calculate_contradiction_penalty(insights)
            quality.score = 1.0 - contradiction_penalty
            quality.level = self._score_to_quality_level(quality.score)
            
            quality.details = {
                "total_insights": len(insights),
                "contradiction_penalty": contradiction_penalty,
                "flagged_contradictions": sum(len(i.contradiction_flags) for i in insights)
            }
            
        except Exception as e:
            quality.errors.append(f"Error validating contradiction detection: {e}")
            quality.score = 0.0
            quality.level = QualityLevel.CRITICAL
        
        return quality
    
    async def _validate_crystallization_confidence(
        self, 
        traces: List[PersonaTrace], 
        insights: List[CrystallizedInsight]
    ) -> QualityMetrics:
        """Validate crystallization confidence accuracy"""
        quality = QualityMetrics()
        
        try:
            if not insights:
                quality.score = 1.0
                quality.level = QualityLevel.EXCELLENT
                return quality
            
            # Validate confidence makes sense given supporting traces
            well_calibrated = 0
            total_insights = len(insights)
            
            for insight in insights:
                # Get supporting traces
                supporting_traces = [t for t in traces if t.trace_id in insight.supporting_traces]
                if supporting_traces:
                    avg_trace_confidence = sum(t.confidence for t in supporting_traces) / len(supporting_traces)
                    confidence_diff = abs(insight.confidence - avg_trace_confidence)
                    
                    if confidence_diff <= 0.15:  # Allow reasonable calibration tolerance
                        well_calibrated += 1
                    else:
                        quality.warnings.append(
                            f"Confidence mismatch for insight {insight.insight_id[:8]}: "
                            f"insight={insight.confidence:.2f}, avg_traces={avg_trace_confidence:.2f}"
                        )
            
            quality.score = well_calibrated / total_insights
            quality.level = self._score_to_quality_level(quality.score)
            
            quality.details = {
                "well_calibrated": well_calibrated,
                "total_insights": total_insights,
                "calibration_accuracy": quality.score
            }
            
        except Exception as e:
            quality.errors.append(f"Error validating crystallization confidence: {e}")
            quality.score = 0.0
            quality.level = QualityLevel.CRITICAL
        
        return quality
    
    async def _validate_pattern_recognition(
        self, 
        traces: List[PersonaTrace], 
        insights: List[CrystallizedInsight]
    ) -> QualityMetrics:
        """Validate pattern recognition quality"""
        quality = QualityMetrics()
        
        try:
            if not insights or not traces:
                quality.score = 1.0
                quality.level = QualityLevel.EXCELLENT
                return quality
            
            # Simple heuristic: good pattern recognition means insights cover diverse trace types
            trace_types_in_traces = set(trace.trace_type for trace in traces)
            trace_types_in_insights = set()
            
            for insight in insights:
                supporting_traces = [t for t in traces if t.trace_id in insight.supporting_traces]
                for trace in supporting_traces:
                    trace_types_in_insights.add(trace.trace_type)
            
            coverage = len(trace_types_in_insights) / max(len(trace_types_in_traces), 1)
            
            quality.score = coverage
            quality.level = self._score_to_quality_level(coverage)
            
            quality.details = {
                "trace_types_available": len(trace_types_in_traces),
                "trace_types_used": len(trace_types_in_insights),
                "coverage": coverage
            }
            
        except Exception as e:
            quality.errors.append(f"Error validating pattern recognition: {e}")
            quality.score = 0.0
            quality.level = QualityLevel.CRITICAL
        
        return quality
    
    # Utility methods
    
    def _score_to_quality_level(self, score: float) -> QualityLevel:
        """Convert numeric score to quality level"""
        if score >= 0.9:
            return QualityLevel.EXCELLENT
        elif score >= 0.75:
            return QualityLevel.GOOD
        elif score >= 0.6:
            return QualityLevel.FAIR
        elif score >= 0.3:
            return QualityLevel.POOR
        else:
            return QualityLevel.CRITICAL
    
    def _extract_conversation_text(self, conversation: Dict[str, Any]) -> str:
        """Extract all text from conversation data"""
        try:
            text_parts = []
            messages = conversation.get("messages", [])
            for message in messages:
                if isinstance(message, dict) and "content" in message:
                    text_parts.append(message["content"])
            return " ".join(text_parts)
        except Exception:
            return ""
    
    def _fuzzy_match(self, quote: str, text: str, threshold: float = 0.8) -> bool:
        """Simple fuzzy matching for verbatim quotes"""
        try:
            # Remove common variations (punctuation, case, extra spaces)
            normalized_quote = quote.lower().strip()
            normalized_text = text.lower()
            
            # Check for substring match
            if normalized_quote in normalized_text:
                return True
            
            # Simple word overlap check
            quote_words = set(normalized_quote.split())
            text_words = set(normalized_text.split())
            
            if not quote_words:
                return False
            
            overlap = len(quote_words.intersection(text_words))
            overlap_ratio = overlap / len(quote_words)
            
            return overlap_ratio >= threshold
        except Exception:
            return False
    
    def _is_insight_reasonable(self, trace: PersonaTrace) -> bool:
        """Check if insight derivation is reasonable"""
        try:
            # Basic heuristics for reasonable insights
            quote = trace.verbatim_quote.lower()
            insight = trace.extracted_insight.lower()
            
            # Check for keyword overlap
            quote_words = set(quote.split())
            insight_words = set(insight.split())
            
            # Some overlap expected but not exact duplication
            overlap = len(quote_words.intersection(insight_words))
            if overlap == 0:
                return False  # No connection at all
            if overlap == len(quote_words) and len(quote_words) > 3:
                return False  # Exact duplication
            
            return True
        except Exception:
            return False
    
    def _calculate_expected_confidence(self, trace: PersonaTrace) -> float:
        """Calculate expected confidence based on linguistic markers using standardized utility"""
        try:
            from app.agents.persona_crystallization.traces.psychological_analysis import calculate_confidence_score, detect_linguistic_markers
            
            # Use standardized confidence calculation
            markers = getattr(trace.metadata, 'linguistic_markers', [])
            if not markers:
                # Detect markers if not already present
                markers = detect_linguistic_markers(trace.verbatim_quote)
            
            # Use standardized confidence score calculation with base confidence of 0.5
            return calculate_confidence_score(trace.verbatim_quote, 0.5, markers)
        except Exception:
            return 0.5
    
    def _is_trace_properly_categorized(self, trace: PersonaTrace) -> bool:
        """Check if trace type matches content"""
        try:
            quote = trace.verbatim_quote.lower()
            trace_type = trace.trace_type
            
            # Simple keyword-based categorization check
            type_keywords = {
                TraceType.PREFERENCE: ["prefer", "like", "love", "hate", "dislike", "favorite"],
                TraceType.BEHAVIOR: ["do", "action", "always do", "never do", "habit"],
                TraceType.GOAL: ["want", "goal", "aim", "hope", "plan", "objective"],
                TraceType.CONSTRAINT: ["can't", "cannot", "unable", "limit", "constraint"],
                TraceType.WORKFLOW: ["process", "workflow", "method", "approach", "way"],
                TraceType.COMMUNICATION_STYLE: ["communicate", "talk", "speak", "write", "express"],
                TraceType.TEMPORAL_PREFERENCE: ["time", "morning", "evening", "schedule", "when"],
                TraceType.EMOTIONAL_PATTERN: ["feel", "emotion", "mood", "stress", "happy", "sad"]
            }
            
            expected_keywords = type_keywords.get(trace_type, [])
            return any(keyword in quote for keyword in expected_keywords)
        except Exception:
            return True  # Give benefit of doubt on errors
    
    def _get_trace_type_distribution(self, traces: List[PersonaTrace]) -> Dict[str, int]:
        """Get distribution of trace types"""
        distribution = {}
        for trace in traces:
            trace_type = trace.trace_type.value
            distribution[trace_type] = distribution.get(trace_type, 0) + 1
        return distribution
    
    def _has_good_linguistic_markers(self, trace: PersonaTrace) -> bool:
        """Check if trace has good linguistic markers"""
        try:
            markers = trace.metadata.linguistic_markers
            return len(markers) >= 1 and any(len(marker) > 2 for marker in markers)
        except Exception:
            return False
    
    def _calculate_contradiction_penalty(self, insights: List[CrystallizedInsight]) -> float:
        """Calculate penalty for contradictions"""
        try:
            if not insights:
                return 0.0
            
            total_contradictions = sum(len(insight.contradiction_flags) for insight in insights)
            total_insights = len(insights)
            
            # Penalty increases with contradiction rate
            contradiction_rate = total_contradictions / total_insights
            return min(1.0, contradiction_rate * 0.5)  # Cap at 50% penalty
        except Exception:
            return 0.0
    
    def _calculate_temporal_coherence(self, insights: List[CrystallizedInsight]) -> float:
        """Calculate temporal coherence score"""
        try:
            if not insights:
                return 1.0
            
            # Simple heuristic: insights with evolution history show good temporal tracking
            insights_with_evolution = sum(1 for insight in insights if insight.evolution_history)
            total_insights = len(insights)
            
            evolution_ratio = insights_with_evolution / total_insights
            
            # Higher stability scores are better for temporal coherence
            avg_stability = sum(insight.temporal_stability for insight in insights) / total_insights
            
            return (evolution_ratio * 0.3 + avg_stability * 0.7)
        except Exception:
            return 0.5
    
    def _calculate_confidence_distribution_score(self, insights: List[CrystallizedInsight]) -> float:
        """Calculate score for confidence distribution (avoiding over/under confidence)"""
        try:
            if not insights:
                return 1.0
            
            confidences = [insight.confidence for insight in insights]
            avg_confidence = sum(confidences) / len(confidences)
            
            # Ideal confidence around 0.7 (not too low, not overconfident)
            ideal_confidence = 0.7
            confidence_deviation = abs(avg_confidence - ideal_confidence)
            
            # Score decreases with deviation from ideal
            return max(0.0, 1.0 - confidence_deviation * 2)
        except Exception:
            return 0.5
