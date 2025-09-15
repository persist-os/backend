"""
Persona Performance Tracker

Provides comprehensive performance monitoring for the Autonomous Persona Crystallization 
System (APCS). Tracks processing latency, resource usage, costs, and performance trends 
without adding overhead to core processing.

This module follows established performance monitoring patterns from the codebase.
"""

import logging
import os
import time
from datetime import datetime, timedelta
from typing import Dict, List, Any, Optional
from dataclasses import dataclass, field
from enum import Enum
import asyncio

logger = logging.getLogger(__name__)


class PerformanceLevel(str, Enum):
    """Performance assessment levels"""
    EXCELLENT = "excellent"
    GOOD = "good"
    FAIR = "fair"
    POOR = "poor"
    CRITICAL = "critical"


@dataclass
class PerformanceMetrics:
    """Individual performance metrics"""
    metric_name: str
    value: float
    unit: str
    threshold_good: float
    threshold_poor: float
    timestamp: float = field(default_factory=lambda: datetime.now().timestamp())
    
    @property
    def level(self) -> PerformanceLevel:
        """Calculate performance level based on thresholds"""
        if self.value <= self.threshold_good:
            return PerformanceLevel.EXCELLENT
        elif self.value <= self.threshold_good * 1.5:
            return PerformanceLevel.GOOD
        elif self.value <= self.threshold_poor:
            return PerformanceLevel.FAIR
        elif self.value <= self.threshold_poor * 2:
            return PerformanceLevel.POOR
        else:
            return PerformanceLevel.CRITICAL
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for serialization"""
        return {
            "metric_name": self.metric_name,
            "value": self.value,
            "unit": self.unit,
            "level": self.level.value,
            "threshold_good": self.threshold_good,
            "threshold_poor": self.threshold_poor,
            "timestamp": self.timestamp
        }


@dataclass
class ExtractionPerformanceReport:
    """Performance report for trace extraction"""
    processing_latency: PerformanceMetrics
    llm_token_usage: PerformanceMetrics
    cost_per_extraction: PerformanceMetrics
    throughput: PerformanceMetrics
    memory_usage: PerformanceMetrics
    success_rate: PerformanceMetrics
    conversation_length: int
    traces_extracted: int
    timestamp: float = field(default_factory=lambda: datetime.now().timestamp())
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for serialization"""
        return {
            "processing_latency": self.processing_latency.to_dict(),
            "llm_token_usage": self.llm_token_usage.to_dict(),
            "cost_per_extraction": self.cost_per_extraction.to_dict(),
            "throughput": self.throughput.to_dict(),
            "memory_usage": self.memory_usage.to_dict(),
            "success_rate": self.success_rate.to_dict(),
            "conversation_length": self.conversation_length,
            "traces_extracted": self.traces_extracted,
            "timestamp": self.timestamp
        }


@dataclass
class CrystallizationPerformanceReport:
    """Performance report for insight crystallization"""
    processing_latency: PerformanceMetrics
    pattern_recognition_time: PerformanceMetrics
    database_operation_time: PerformanceMetrics
    memory_usage: PerformanceMetrics
    throughput: PerformanceMetrics
    success_rate: PerformanceMetrics
    trace_count: int
    insight_count: int
    timestamp: float = field(default_factory=lambda: datetime.now().timestamp())
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for serialization"""
        return {
            "processing_latency": self.processing_latency.to_dict(),
            "pattern_recognition_time": self.pattern_recognition_time.to_dict(),
            "database_operation_time": self.database_operation_time.to_dict(),
            "memory_usage": self.memory_usage.to_dict(),
            "throughput": self.throughput.to_dict(),
            "success_rate": self.success_rate.to_dict(),
            "trace_count": self.trace_count,
            "insight_count": self.insight_count,
            "timestamp": self.timestamp
        }


@dataclass
class SystemPerformanceReport:
    """Overall system performance report"""
    extraction_performance: ExtractionPerformanceReport
    crystallization_performance: CrystallizationPerformanceReport
    overall_health: PerformanceLevel
    resource_utilization: Dict[str, float]
    cost_analysis: Dict[str, float]
    trend_analysis: Dict[str, Any]
    timestamp: float = field(default_factory=lambda: datetime.now().timestamp())
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for serialization"""
        return {
            "extraction_performance": self.extraction_performance.to_dict(),
            "crystallization_performance": self.crystallization_performance.to_dict(),
            "overall_health": self.overall_health.value,
            "resource_utilization": self.resource_utilization,
            "cost_analysis": self.cost_analysis,
            "trend_analysis": self.trend_analysis,
            "timestamp": self.timestamp
        }


class PersonaPerformanceTracker:
    """
    Comprehensive performance monitoring for persona crystallization system.
    
    Provides low-overhead performance tracking following established patterns
    from the codebase's monitoring infrastructure.
    """
    
    def __init__(self):
        """Initialize performance tracker with configuration"""
        self.logger = logging.getLogger(f"{__name__}.PersonaPerformanceTracker")
        
        # Performance thresholds from environment (in milliseconds)
        self.extraction_latency_good = float(os.environ.get("PERSONA_EXTRACTION_LATENCY_GOOD", "2000"))
        self.extraction_latency_poor = float(os.environ.get("PERSONA_EXTRACTION_LATENCY_POOR", "5000"))
        self.crystallization_latency_good = float(os.environ.get("PERSONA_CRYSTALLIZATION_LATENCY_GOOD", "1000"))
        self.crystallization_latency_poor = float(os.environ.get("PERSONA_CRYSTALLIZATION_LATENCY_POOR", "3000"))
        
        # Token usage thresholds
        self.token_usage_good = float(os.environ.get("PERSONA_TOKEN_USAGE_GOOD", "1000"))
        self.token_usage_poor = float(os.environ.get("PERSONA_TOKEN_USAGE_POOR", "5000"))
        
        # Cost thresholds (in cents)
        self.cost_per_extraction_good = float(os.environ.get("PERSONA_COST_EXTRACTION_GOOD", "1.0"))
        self.cost_per_extraction_poor = float(os.environ.get("PERSONA_COST_EXTRACTION_POOR", "5.0"))
        
        # Memory usage thresholds (in MB)
        self.memory_usage_good = float(os.environ.get("PERSONA_MEMORY_GOOD", "100"))
        self.memory_usage_poor = float(os.environ.get("PERSONA_MEMORY_POOR", "500"))
        
        # Performance data storage (in-memory for now, could be Redis/DB later)
        self._extraction_metrics: List[Dict[str, Any]] = []
        self._crystallization_metrics: List[Dict[str, Any]] = []
        self._max_metrics_stored = int(os.environ.get("PERSONA_MAX_METRICS_STORED", "1000"))
        
        self.logger.info(f"PersonaPerformanceTracker initialized with thresholds: "
                        f"extraction=[{self.extraction_latency_good}, {self.extraction_latency_poor}]ms, "
                        f"crystallization=[{self.crystallization_latency_good}, {self.crystallization_latency_poor}]ms")
    
    async def track_trace_extraction_performance(
        self, 
        conversation_length: int, 
        processing_time_ms: float,
        llm_tokens_used: int,
        success: bool = True,
        memory_usage_mb: Optional[float] = None,
        cost_cents: Optional[float] = None
    ) -> None:
        """
        Track extraction performance metrics.
        
        Records detailed information about trace extraction performance including
        processing latency, token usage, costs, and resource utilization.
        """
        try:
            timestamp = datetime.now().timestamp()
            
            # Calculate derived metrics
            throughput = conversation_length / max(processing_time_ms / 1000, 0.001)  # chars per second
            estimated_cost = cost_cents if cost_cents is not None else self._estimate_extraction_cost(llm_tokens_used)
            estimated_memory = memory_usage_mb if memory_usage_mb is not None else self._estimate_memory_usage(conversation_length)
            
            # Create performance metrics
            latency_metric = PerformanceMetrics(
                metric_name="extraction_latency",
                value=processing_time_ms,
                unit="milliseconds",
                threshold_good=self.extraction_latency_good,
                threshold_poor=self.extraction_latency_poor,
                timestamp=timestamp
            )
            
            token_metric = PerformanceMetrics(
                metric_name="llm_token_usage",
                value=llm_tokens_used,
                unit="tokens",
                threshold_good=self.token_usage_good,
                threshold_poor=self.token_usage_poor,
                timestamp=timestamp
            )
            
            cost_metric = PerformanceMetrics(
                metric_name="cost_per_extraction",
                value=estimated_cost,
                unit="cents",
                threshold_good=self.cost_per_extraction_good,
                threshold_poor=self.cost_per_extraction_poor,
                timestamp=timestamp
            )
            
            throughput_metric = PerformanceMetrics(
                metric_name="throughput",
                value=throughput,
                unit="chars_per_second",
                threshold_good=100.0,  # 100 chars/sec is good
                threshold_poor=20.0,   # 20 chars/sec is poor
                timestamp=timestamp
            )
            
            memory_metric = PerformanceMetrics(
                metric_name="memory_usage",
                value=estimated_memory,
                unit="megabytes",
                threshold_good=self.memory_usage_good,
                threshold_poor=self.memory_usage_poor,
                timestamp=timestamp
            )
            
            success_rate_metric = PerformanceMetrics(
                metric_name="success_rate",
                value=1.0 if success else 0.0,
                unit="ratio",
                threshold_good=0.95,
                threshold_poor=0.80,
                timestamp=timestamp
            )
            
            # Store metrics
            extraction_data = {
                "timestamp": timestamp,
                "conversation_length": conversation_length,
                "processing_time_ms": processing_time_ms,
                "llm_tokens_used": llm_tokens_used,
                "success": success,
                "memory_usage_mb": estimated_memory,
                "cost_cents": estimated_cost,
                "throughput": throughput,
                "metrics": {
                    "latency": latency_metric.to_dict(),
                    "tokens": token_metric.to_dict(),
                    "cost": cost_metric.to_dict(),
                    "throughput": throughput_metric.to_dict(),
                    "memory": memory_metric.to_dict(),
                    "success_rate": success_rate_metric.to_dict()
                }
            }
            
            self._extraction_metrics.append(extraction_data)
            self._cleanup_old_metrics()
            
            # Log performance info (debug level to avoid spam)
            self.logger.debug(f"Extraction performance: {processing_time_ms:.0f}ms, "
                            f"{llm_tokens_used} tokens, {estimated_cost:.2f}¢, "
                            f"{throughput:.1f} chars/sec, {estimated_memory:.1f}MB")
            
            # Log warnings for poor performance
            if latency_metric.level in [PerformanceLevel.POOR, PerformanceLevel.CRITICAL]:
                self.logger.warning(f"Slow extraction performance: {processing_time_ms:.0f}ms "
                                  f"(threshold: {self.extraction_latency_poor}ms)")
            
            if token_metric.level in [PerformanceLevel.POOR, PerformanceLevel.CRITICAL]:
                self.logger.warning(f"High token usage: {llm_tokens_used} tokens "
                                  f"(threshold: {self.token_usage_poor})")
            
        except Exception as e:
            self.logger.error(f"Error tracking extraction performance: {e}")
    
    async def track_crystallization_performance(
        self, 
        trace_count: int, 
        insight_count: int,
        processing_time_ms: float,
        pattern_recognition_time_ms: Optional[float] = None,
        database_time_ms: Optional[float] = None,
        success: bool = True,
        memory_usage_mb: Optional[float] = None
    ) -> None:
        """
        Track crystallization performance.
        
        Records detailed information about insight crystallization performance including
        pattern recognition latency, database operations, and resource usage.
        """
        try:
            timestamp = datetime.now().timestamp()
            
            # Calculate derived metrics
            throughput = trace_count / max(processing_time_ms / 1000, 0.001)  # traces per second
            estimated_pattern_time = pattern_recognition_time_ms if pattern_recognition_time_ms is not None else processing_time_ms * 0.7
            estimated_db_time = database_time_ms if database_time_ms is not None else processing_time_ms * 0.3
            estimated_memory = memory_usage_mb if memory_usage_mb is not None else self._estimate_crystallization_memory(trace_count)
            
            # Create performance metrics
            latency_metric = PerformanceMetrics(
                metric_name="crystallization_latency",
                value=processing_time_ms,
                unit="milliseconds",
                threshold_good=self.crystallization_latency_good,
                threshold_poor=self.crystallization_latency_poor,
                timestamp=timestamp
            )
            
            pattern_metric = PerformanceMetrics(
                metric_name="pattern_recognition_time",
                value=estimated_pattern_time,
                unit="milliseconds",
                threshold_good=self.crystallization_latency_good * 0.7,
                threshold_poor=self.crystallization_latency_poor * 0.7,
                timestamp=timestamp
            )
            
            db_metric = PerformanceMetrics(
                metric_name="database_operation_time",
                value=estimated_db_time,
                unit="milliseconds",
                threshold_good=500.0,  # 500ms for DB ops is good
                threshold_poor=2000.0, # 2s for DB ops is poor
                timestamp=timestamp
            )
            
            throughput_metric = PerformanceMetrics(
                metric_name="throughput",
                value=throughput,
                unit="traces_per_second",
                threshold_good=5.0,   # 5 traces/sec is good
                threshold_poor=1.0,   # 1 trace/sec is poor
                timestamp=timestamp
            )
            
            memory_metric = PerformanceMetrics(
                metric_name="memory_usage",
                value=estimated_memory,
                unit="megabytes",
                threshold_good=self.memory_usage_good,
                threshold_poor=self.memory_usage_poor,
                timestamp=timestamp
            )
            
            success_rate_metric = PerformanceMetrics(
                metric_name="success_rate",
                value=1.0 if success else 0.0,
                unit="ratio",
                threshold_good=0.95,
                threshold_poor=0.80,
                timestamp=timestamp
            )
            
            # Store metrics
            crystallization_data = {
                "timestamp": timestamp,
                "trace_count": trace_count,
                "insight_count": insight_count,
                "processing_time_ms": processing_time_ms,
                "pattern_recognition_time_ms": estimated_pattern_time,
                "database_time_ms": estimated_db_time,
                "success": success,
                "memory_usage_mb": estimated_memory,
                "throughput": throughput,
                "metrics": {
                    "latency": latency_metric.to_dict(),
                    "pattern_recognition": pattern_metric.to_dict(),
                    "database": db_metric.to_dict(),
                    "throughput": throughput_metric.to_dict(),
                    "memory": memory_metric.to_dict(),
                    "success_rate": success_rate_metric.to_dict()
                }
            }
            
            self._crystallization_metrics.append(crystallization_data)
            self._cleanup_old_metrics()
            
            # Log performance info (debug level to avoid spam)
            self.logger.debug(f"Crystallization performance: {processing_time_ms:.0f}ms, "
                            f"{trace_count} traces → {insight_count} insights, "
                            f"{throughput:.1f} traces/sec, {estimated_memory:.1f}MB")
            
            # Log warnings for poor performance
            if latency_metric.level in [PerformanceLevel.POOR, PerformanceLevel.CRITICAL]:
                self.logger.warning(f"Slow crystallization performance: {processing_time_ms:.0f}ms "
                                  f"(threshold: {self.crystallization_latency_poor}ms)")
            
        except Exception as e:
            self.logger.error(f"Error tracking crystallization performance: {e}")
    
    def generate_performance_report(
        self, 
        time_range_hours: int = 24
    ) -> SystemPerformanceReport:
        """
        Generate comprehensive performance analytics report.
        
        Analyzes performance over the specified time range and provides
        actionable insights and trend analysis.
        """
        try:
            cutoff_time = datetime.now().timestamp() - (time_range_hours * 3600)
            
            # Filter metrics by time range
            recent_extraction = [m for m in self._extraction_metrics if m["timestamp"] >= cutoff_time]
            recent_crystallization = [m for m in self._crystallization_metrics if m["timestamp"] >= cutoff_time]
            
            # Generate extraction performance report
            extraction_report = self._generate_extraction_report(recent_extraction)
            
            # Generate crystallization performance report
            crystallization_report = self._generate_crystallization_report(recent_crystallization)
            
            # Calculate overall health
            overall_health = self._calculate_overall_health(extraction_report, crystallization_report)
            
            # Calculate resource utilization
            resource_utilization = self._calculate_resource_utilization(recent_extraction, recent_crystallization)
            
            # Calculate cost analysis
            cost_analysis = self._calculate_cost_analysis(recent_extraction)
            
            # Generate trend analysis
            trend_analysis = self._generate_trend_analysis(recent_extraction, recent_crystallization)
            
            return SystemPerformanceReport(
                extraction_performance=extraction_report,
                crystallization_performance=crystallization_report,
                overall_health=overall_health,
                resource_utilization=resource_utilization,
                cost_analysis=cost_analysis,
                trend_analysis=trend_analysis
            )
            
        except Exception as e:
            self.logger.error(f"Error generating performance report: {e}")
            # Return empty report on error
            return SystemPerformanceReport(
                extraction_performance=self._get_empty_extraction_report(),
                crystallization_performance=self._get_empty_crystallization_report(),
                overall_health=PerformanceLevel.CRITICAL,
                resource_utilization={},
                cost_analysis={},
                trend_analysis={"error": str(e)}
            )
    
    def get_real_time_metrics(self) -> Dict[str, Any]:
        """
        Get real-time performance metrics for monitoring dashboards.
        
        Returns current performance indicators without historical analysis.
        """
        try:
            # Get last 5 minutes of data for real-time view
            cutoff_time = datetime.now().timestamp() - 300  # 5 minutes
            
            recent_extraction = [m for m in self._extraction_metrics if m["timestamp"] >= cutoff_time]
            recent_crystallization = [m for m in self._crystallization_metrics if m["timestamp"] >= cutoff_time]
            
            # Calculate current averages
            current_metrics = {
                "timestamp": datetime.now().timestamp(),
                "extraction": {
                    "count": len(recent_extraction),
                    "avg_latency_ms": self._safe_avg([m["processing_time_ms"] for m in recent_extraction]),
                    "avg_tokens": self._safe_avg([m["llm_tokens_used"] for m in recent_extraction]),
                    "success_rate": self._safe_avg([1.0 if m["success"] else 0.0 for m in recent_extraction]),
                    "avg_cost_cents": self._safe_avg([m["cost_cents"] for m in recent_extraction])
                },
                "crystallization": {
                    "count": len(recent_crystallization),
                    "avg_latency_ms": self._safe_avg([m["processing_time_ms"] for m in recent_crystallization]),
                    "avg_traces_per_operation": self._safe_avg([m["trace_count"] for m in recent_crystallization]),
                    "avg_insights_per_operation": self._safe_avg([m["insight_count"] for m in recent_crystallization]),
                    "success_rate": self._safe_avg([1.0 if m["success"] else 0.0 for m in recent_crystallization])
                },
                "system": {
                    "total_operations": len(recent_extraction) + len(recent_crystallization),
                    "overall_success_rate": self._safe_avg([
                        1.0 if m["success"] else 0.0 
                        for m in recent_extraction + recent_crystallization
                    ]),
                    "status": "healthy" if len(recent_extraction + recent_crystallization) > 0 else "idle"
                }
            }
            
            return current_metrics
            
        except Exception as e:
            self.logger.error(f"Error getting real-time metrics: {e}")
            return {
                "timestamp": datetime.now().timestamp(),
                "error": str(e),
                "status": "error"
            }
    
    # Private helper methods
    
    def _estimate_extraction_cost(self, tokens: int) -> float:
        """Estimate extraction cost in cents based on token usage"""
        # Rough estimate: $0.002 per 1K tokens for GPT-4
        return (tokens / 1000) * 0.2  # 0.2 cents per 1K tokens
    
    def _estimate_memory_usage(self, conversation_length: int) -> float:
        """Estimate memory usage in MB based on conversation length"""
        # Rough estimate: 1KB per 100 characters
        return (conversation_length / 100) / 1024  # Convert to MB
    
    def _estimate_crystallization_memory(self, trace_count: int) -> float:
        """Estimate crystallization memory usage in MB"""
        # Rough estimate: 10KB per trace for processing
        return (trace_count * 10) / 1024  # Convert to MB
    
    def _cleanup_old_metrics(self):
        """Remove old metrics to prevent memory bloat"""
        if len(self._extraction_metrics) > self._max_metrics_stored:
            self._extraction_metrics = self._extraction_metrics[-self._max_metrics_stored:]
        
        if len(self._crystallization_metrics) > self._max_metrics_stored:
            self._crystallization_metrics = self._crystallization_metrics[-self._max_metrics_stored:]
    
    def _generate_extraction_report(self, metrics: List[Dict[str, Any]]) -> ExtractionPerformanceReport:
        """Generate extraction performance report from metrics"""
        if not metrics:
            return self._get_empty_extraction_report()
        
        # Calculate averages
        avg_latency = self._safe_avg([m["processing_time_ms"] for m in metrics])
        avg_tokens = self._safe_avg([m["llm_tokens_used"] for m in metrics])
        avg_cost = self._safe_avg([m["cost_cents"] for m in metrics])
        avg_throughput = self._safe_avg([m["throughput"] for m in metrics])
        avg_memory = self._safe_avg([m["memory_usage_mb"] for m in metrics])
        success_rate = self._safe_avg([1.0 if m["success"] else 0.0 for m in metrics])
        
        # Create metrics
        return ExtractionPerformanceReport(
            processing_latency=PerformanceMetrics(
                metric_name="avg_extraction_latency",
                value=avg_latency,
                unit="milliseconds",
                threshold_good=self.extraction_latency_good,
                threshold_poor=self.extraction_latency_poor
            ),
            llm_token_usage=PerformanceMetrics(
                metric_name="avg_token_usage",
                value=avg_tokens,
                unit="tokens",
                threshold_good=self.token_usage_good,
                threshold_poor=self.token_usage_poor
            ),
            cost_per_extraction=PerformanceMetrics(
                metric_name="avg_cost",
                value=avg_cost,
                unit="cents",
                threshold_good=self.cost_per_extraction_good,
                threshold_poor=self.cost_per_extraction_poor
            ),
            throughput=PerformanceMetrics(
                metric_name="avg_throughput",
                value=avg_throughput,
                unit="chars_per_second",
                threshold_good=100.0,
                threshold_poor=20.0
            ),
            memory_usage=PerformanceMetrics(
                metric_name="avg_memory",
                value=avg_memory,
                unit="megabytes",
                threshold_good=self.memory_usage_good,
                threshold_poor=self.memory_usage_poor
            ),
            success_rate=PerformanceMetrics(
                metric_name="success_rate",
                value=success_rate,
                unit="ratio",
                threshold_good=0.95,
                threshold_poor=0.80
            ),
            conversation_length=int(self._safe_avg([m["conversation_length"] for m in metrics])),
            traces_extracted=len(metrics)
        )
    
    def _generate_crystallization_report(self, metrics: List[Dict[str, Any]]) -> CrystallizationPerformanceReport:
        """Generate crystallization performance report from metrics"""
        if not metrics:
            return self._get_empty_crystallization_report()
        
        # Calculate averages
        avg_latency = self._safe_avg([m["processing_time_ms"] for m in metrics])
        avg_pattern_time = self._safe_avg([m["pattern_recognition_time_ms"] for m in metrics])
        avg_db_time = self._safe_avg([m["database_time_ms"] for m in metrics])
        avg_throughput = self._safe_avg([m["throughput"] for m in metrics])
        avg_memory = self._safe_avg([m["memory_usage_mb"] for m in metrics])
        success_rate = self._safe_avg([1.0 if m["success"] else 0.0 for m in metrics])
        
        return CrystallizationPerformanceReport(
            processing_latency=PerformanceMetrics(
                metric_name="avg_crystallization_latency",
                value=avg_latency,
                unit="milliseconds",
                threshold_good=self.crystallization_latency_good,
                threshold_poor=self.crystallization_latency_poor
            ),
            pattern_recognition_time=PerformanceMetrics(
                metric_name="avg_pattern_time",
                value=avg_pattern_time,
                unit="milliseconds",
                threshold_good=self.crystallization_latency_good * 0.7,
                threshold_poor=self.crystallization_latency_poor * 0.7
            ),
            database_operation_time=PerformanceMetrics(
                metric_name="avg_db_time",
                value=avg_db_time,
                unit="milliseconds",
                threshold_good=500.0,
                threshold_poor=2000.0
            ),
            throughput=PerformanceMetrics(
                metric_name="avg_throughput",
                value=avg_throughput,
                unit="traces_per_second",
                threshold_good=5.0,
                threshold_poor=1.0
            ),
            memory_usage=PerformanceMetrics(
                metric_name="avg_memory",
                value=avg_memory,
                unit="megabytes",
                threshold_good=self.memory_usage_good,
                threshold_poor=self.memory_usage_poor
            ),
            success_rate=PerformanceMetrics(
                metric_name="success_rate",
                value=success_rate,
                unit="ratio",
                threshold_good=0.95,
                threshold_poor=0.80
            ),
            trace_count=int(self._safe_avg([m["trace_count"] for m in metrics])),
            insight_count=int(self._safe_avg([m["insight_count"] for m in metrics]))
        )
    
    def _calculate_overall_health(
        self, 
        extraction: ExtractionPerformanceReport, 
        crystallization: CrystallizationPerformanceReport
    ) -> PerformanceLevel:
        """Calculate overall system health"""
        try:
            # Get performance levels
            extraction_levels = [
                extraction.processing_latency.level,
                extraction.success_rate.level
            ]
            
            crystallization_levels = [
                crystallization.processing_latency.level,
                crystallization.success_rate.level
            ]
            
            all_levels = extraction_levels + crystallization_levels
            
            # Count critical and poor levels
            critical_count = sum(1 for level in all_levels if level == PerformanceLevel.CRITICAL)
            poor_count = sum(1 for level in all_levels if level == PerformanceLevel.POOR)
            
            # Determine overall health
            if critical_count > 0:
                return PerformanceLevel.CRITICAL
            elif poor_count > len(all_levels) // 2:
                return PerformanceLevel.POOR
            elif poor_count > 0:
                return PerformanceLevel.FAIR
            else:
                good_count = sum(1 for level in all_levels if level in [PerformanceLevel.GOOD, PerformanceLevel.EXCELLENT])
                if good_count >= len(all_levels) * 0.8:
                    return PerformanceLevel.EXCELLENT
                else:
                    return PerformanceLevel.GOOD
                    
        except Exception:
            return PerformanceLevel.CRITICAL
    
    def _calculate_resource_utilization(
        self, 
        extraction_metrics: List[Dict[str, Any]], 
        crystallization_metrics: List[Dict[str, Any]]
    ) -> Dict[str, float]:
        """Calculate resource utilization statistics"""
        try:
            all_metrics = extraction_metrics + crystallization_metrics
            
            if not all_metrics:
                return {}
            
            # Calculate utilization stats
            avg_memory = self._safe_avg([m.get("memory_usage_mb", 0) for m in all_metrics])
            max_memory = max([m.get("memory_usage_mb", 0) for m in all_metrics]) if all_metrics else 0
            
            # CPU utilization estimate based on processing time
            avg_cpu_time = self._safe_avg([m.get("processing_time_ms", 0) for m in all_metrics])
            
            return {
                "avg_memory_mb": avg_memory,
                "max_memory_mb": max_memory,
                "avg_processing_time_ms": avg_cpu_time,
                "operations_per_hour": len(all_metrics) * (3600 / max(1, len(all_metrics))),
                "memory_efficiency": min(100.0, (avg_memory / max(self.memory_usage_poor, 1)) * 100)
            }
            
        except Exception as e:
            self.logger.error(f"Error calculating resource utilization: {e}")
            return {}
    
    def _calculate_cost_analysis(self, extraction_metrics: List[Dict[str, Any]]) -> Dict[str, float]:
        """Calculate cost analysis"""
        try:
            if not extraction_metrics:
                return {}
            
            costs = [m.get("cost_cents", 0) for m in extraction_metrics]
            tokens = [m.get("llm_tokens_used", 0) for m in extraction_metrics]
            
            total_cost = sum(costs)
            total_tokens = sum(tokens)
            avg_cost = self._safe_avg(costs)
            
            # Project hourly/daily costs
            operations_per_hour = len(extraction_metrics)  # Assume metrics span 1 hour
            hourly_cost = avg_cost * operations_per_hour
            daily_cost = hourly_cost * 24
            monthly_cost = daily_cost * 30
            
            return {
                "total_cost_cents": total_cost,
                "avg_cost_per_operation_cents": avg_cost,
                "total_tokens": total_tokens,
                "cost_per_token_cents": total_cost / max(total_tokens, 1),
                "projected_hourly_cost_cents": hourly_cost,
                "projected_daily_cost_cents": daily_cost,
                "projected_monthly_cost_dollars": monthly_cost / 100
            }
            
        except Exception as e:
            self.logger.error(f"Error calculating cost analysis: {e}")
            return {}
    
    def _generate_trend_analysis(
        self, 
        extraction_metrics: List[Dict[str, Any]], 
        crystallization_metrics: List[Dict[str, Any]]
    ) -> Dict[str, Any]:
        """Generate trend analysis"""
        try:
            if len(extraction_metrics) < 2 and len(crystallization_metrics) < 2:
                return {"insufficient_data": True}
            
            trends = {}
            
            # Extraction trends
            if len(extraction_metrics) >= 2:
                sorted_extraction = sorted(extraction_metrics, key=lambda x: x["timestamp"])
                first_half = sorted_extraction[:len(sorted_extraction)//2]
                second_half = sorted_extraction[len(sorted_extraction)//2:]
                
                first_avg_latency = self._safe_avg([m["processing_time_ms"] for m in first_half])
                second_avg_latency = self._safe_avg([m["processing_time_ms"] for m in second_half])
                
                trends["extraction_latency_trend"] = {
                    "direction": "improving" if second_avg_latency < first_avg_latency else "degrading",
                    "change_percent": ((second_avg_latency - first_avg_latency) / max(first_avg_latency, 1)) * 100
                }
            
            # Crystallization trends
            if len(crystallization_metrics) >= 2:
                sorted_crystallization = sorted(crystallization_metrics, key=lambda x: x["timestamp"])
                first_half = sorted_crystallization[:len(sorted_crystallization)//2]
                second_half = sorted_crystallization[len(sorted_crystallization)//2:]
                
                first_avg_latency = self._safe_avg([m["processing_time_ms"] for m in first_half])
                second_avg_latency = self._safe_avg([m["processing_time_ms"] for m in second_half])
                
                trends["crystallization_latency_trend"] = {
                    "direction": "improving" if second_avg_latency < first_avg_latency else "degrading",
                    "change_percent": ((second_avg_latency - first_avg_latency) / max(first_avg_latency, 1)) * 100
                }
            
            return trends
            
        except Exception as e:
            self.logger.error(f"Error generating trend analysis: {e}")
            return {"error": str(e)}
    
    def _get_empty_extraction_report(self) -> ExtractionPerformanceReport:
        """Get empty extraction report for error cases"""
        return ExtractionPerformanceReport(
            processing_latency=PerformanceMetrics("latency", 0, "ms", 1000, 5000),
            llm_token_usage=PerformanceMetrics("tokens", 0, "tokens", 1000, 5000),
            cost_per_extraction=PerformanceMetrics("cost", 0, "cents", 1, 5),
            throughput=PerformanceMetrics("throughput", 0, "chars/sec", 100, 20),
            memory_usage=PerformanceMetrics("memory", 0, "MB", 100, 500),
            success_rate=PerformanceMetrics("success", 0, "ratio", 0.95, 0.8),
            conversation_length=0,
            traces_extracted=0
        )
    
    def _get_empty_crystallization_report(self) -> CrystallizationPerformanceReport:
        """Get empty crystallization report for error cases"""
        return CrystallizationPerformanceReport(
            processing_latency=PerformanceMetrics("latency", 0, "ms", 1000, 3000),
            pattern_recognition_time=PerformanceMetrics("pattern", 0, "ms", 700, 2100),
            database_operation_time=PerformanceMetrics("database", 0, "ms", 500, 2000),
            throughput=PerformanceMetrics("throughput", 0, "traces/sec", 5, 1),
            memory_usage=PerformanceMetrics("memory", 0, "MB", 100, 500),
            success_rate=PerformanceMetrics("success", 0, "ratio", 0.95, 0.8),
            trace_count=0,
            insight_count=0
        )
    
    def _safe_avg(self, values: List[float]) -> float:
        """Safely calculate average, handling empty lists"""
        return sum(values) / max(len(values), 1) if values else 0.0
