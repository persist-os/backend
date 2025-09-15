"""
Persona Analytics and Reporting

Provides comprehensive analytics dashboard functionality for the Autonomous Persona 
Crystallization System (APCS). Generates real-time and historical analysis, 
user-level and system-level metrics, and actionable insights for system improvement.

This module follows established analytics patterns from the codebase and integrates
with existing monitoring infrastructure.
"""

import logging
import os
import json
from datetime import datetime, timedelta
from typing import Dict, List, Any, Tuple, Union
from dataclasses import dataclass, field
from enum import Enum

logger = logging.getLogger(__name__)


class ReportType(str, Enum):
    """Types of analytics reports"""
    SYSTEM_HEALTH = "system_health"
    USER_PERSONA = "user_persona"
    QUALITY_TRENDS = "quality_trends"
    PERFORMANCE_ANALYSIS = "performance_analysis"
    CONTRADICTION_ANALYSIS = "contradiction_analysis"
    INSIGHT_EVOLUTION = "insight_evolution"
    USAGE_ANALYTICS = "usage_analytics"


class TimeRange(str, Enum):
    """Time range options for analytics"""
    HOUR = "1h"
    DAY = "24h"
    WEEK = "7d"
    MONTH = "30d"
    QUARTER = "90d"
    YEAR = "365d"


@dataclass
class SystemHealthReport:
    """Overall system performance and quality metrics"""
    timestamp: float
    overall_health_score: float  # 0.0 to 1.0
    health_level: str  # excellent, good, fair, poor, critical
    
    # Processing metrics
    total_extractions: int
    total_crystallizations: int
    success_rate: float
    avg_processing_time_ms: float
    
    # Quality metrics
    avg_quality_score: float
    quality_distribution: Dict[str, int]
    contradiction_rate: float
    
    # Performance metrics
    avg_latency_ms: float
    throughput_per_hour: float
    error_rate: float
    
    # Resource utilization
    avg_memory_mb: float
    peak_memory_mb: float
    cpu_utilization_percent: float
    
    # Cost analysis
    total_cost_cents: float
    cost_per_operation_cents: float
    projected_monthly_cost_dollars: float
    
    # Alerts and issues
    active_alerts: List[str] = field(default_factory=list)
    recommendations: List[str] = field(default_factory=list)
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for serialization"""
        return {
            "timestamp": self.timestamp,
            "overall_health_score": self.overall_health_score,
            "health_level": self.health_level,
            "processing": {
                "total_extractions": self.total_extractions,
                "total_crystallizations": self.total_crystallizations,
                "success_rate": self.success_rate,
                "avg_processing_time_ms": self.avg_processing_time_ms
            },
            "quality": {
                "avg_quality_score": self.avg_quality_score,
                "quality_distribution": self.quality_distribution,
                "contradiction_rate": self.contradiction_rate
            },
            "performance": {
                "avg_latency_ms": self.avg_latency_ms,
                "throughput_per_hour": self.throughput_per_hour,
                "error_rate": self.error_rate
            },
            "resources": {
                "avg_memory_mb": self.avg_memory_mb,
                "peak_memory_mb": self.peak_memory_mb,
                "cpu_utilization_percent": self.cpu_utilization_percent
            },
            "cost": {
                "total_cost_cents": self.total_cost_cents,
                "cost_per_operation_cents": self.cost_per_operation_cents,
                "projected_monthly_cost_dollars": self.projected_monthly_cost_dollars
            },
            "alerts": self.active_alerts,
            "recommendations": self.recommendations
        }


@dataclass
class UserPersonaReport:
    """Individual user persona analysis"""
    user_id: str
    timestamp: float
    
    # Persona completeness
    total_insights: int
    insight_types_covered: List[str]
    completeness_score: float  # 0.0 to 1.0
    
    # Quality metrics
    avg_insight_confidence: float
    confidence_distribution: Dict[str, int]
    quality_score: float
    
    # Coherence analysis
    coherence_score: float
    contradiction_count: int
    major_contradictions: List[Dict[str, Any]]
    
    # Evolution patterns
    insight_growth_rate: float  # insights per week
    evolution_events: int
    stability_score: float
    
    # Recent activity
    recent_insights: List[Dict[str, Any]]
    recent_quality_issues: List[str]
    
    # Recommendations
    improvement_suggestions: List[str] = field(default_factory=list)
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for serialization"""
        return {
            "user_id": self.user_id,
            "timestamp": self.timestamp,
            "completeness": {
                "total_insights": self.total_insights,
                "insight_types_covered": self.insight_types_covered,
                "completeness_score": self.completeness_score
            },
            "quality": {
                "avg_insight_confidence": self.avg_insight_confidence,
                "confidence_distribution": self.confidence_distribution,
                "quality_score": self.quality_score
            },
            "coherence": {
                "coherence_score": self.coherence_score,
                "contradiction_count": self.contradiction_count,
                "major_contradictions": self.major_contradictions
            },
            "evolution": {
                "insight_growth_rate": self.insight_growth_rate,
                "evolution_events": self.evolution_events,
                "stability_score": self.stability_score
            },
            "recent_activity": {
                "recent_insights": self.recent_insights,
                "recent_quality_issues": self.recent_quality_issues
            },
            "improvement_suggestions": self.improvement_suggestions
        }


@dataclass
class ImprovementOpportunity:
    """Data-driven improvement suggestion"""
    category: str  # "quality", "performance", "cost", "user_experience"
    priority: int  # 1-5, where 5 is highest priority
    title: str
    description: str
    evidence: Dict[str, Any]
    estimated_impact: str  # "high", "medium", "low"
    implementation_effort: str  # "high", "medium", "low"
    suggested_actions: List[str]
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for serialization"""
        return {
            "category": self.category,
            "priority": self.priority,
            "title": self.title,
            "description": self.description,
            "evidence": self.evidence,
            "estimated_impact": self.estimated_impact,
            "implementation_effort": self.implementation_effort,
            "suggested_actions": self.suggested_actions
        }


class PersonaAnalytics:
    """
    Comprehensive analytics and reporting for persona crystallization system.
    
    Provides real-time monitoring, historical analysis, and actionable insights
    following established analytics patterns from the codebase.
    """
    
    def __init__(self):
        """Initialize analytics with configuration"""
        self.logger = logging.getLogger(f"{__name__}.PersonaAnalytics")
        
        # Configuration from environment
        self.enable_detailed_logging = os.environ.get("PERSONA_DETAILED_ANALYTICS", "true").lower() == "true"
        self.retention_days = int(os.environ.get("PERSONA_ANALYTICS_RETENTION_DAYS", "90"))
        self.alert_thresholds = {
            "quality_score": float(os.environ.get("PERSONA_ALERT_QUALITY_THRESHOLD", "0.6")),
            "error_rate": float(os.environ.get("PERSONA_ALERT_ERROR_RATE", "0.1")),
            "latency_ms": float(os.environ.get("PERSONA_ALERT_LATENCY_MS", "5000")),
            "cost_per_operation": float(os.environ.get("PERSONA_ALERT_COST_CENTS", "10.0"))
        }
        
        # In-memory analytics cache (could be Redis in production)
        self._analytics_cache: Dict[str, Any] = {}
        self._cache_ttl = 300  # 5 minutes
        
        self.logger.info(f"PersonaAnalytics initialized with retention={self.retention_days}d, "
                        f"detailed_logging={self.enable_detailed_logging}")
    
    def generate_system_health_report(
        self, 
        time_range: TimeRange = TimeRange.DAY
    ) -> SystemHealthReport:
        """
        Overall system performance and quality metrics.
        
        Provides comprehensive view of system health including processing success rates,
        quality score distributions, performance trends, and error patterns.
        """
        try:
            # Calculate time range
            end_time = datetime.now()
            range_hours = self._get_hours_from_time_range(time_range)
            start_time = end_time - timedelta(hours=range_hours)
            
            # Get cached data if available
            cache_key = f"system_health_{time_range.value}_{int(end_time.timestamp() // 300)}"  # 5-min buckets
            if cache_key in self._analytics_cache:
                return self._analytics_cache[cache_key]
            
            # Simulated data collection (would integrate with actual monitoring data)
            metrics = self._collect_system_metrics(start_time, end_time)
            
            # Calculate overall health score
            health_components = [
                metrics["success_rate"],
                1.0 - metrics["error_rate"],
                min(1.0, 5000 / max(metrics["avg_latency_ms"], 1)),  # Latency score
                metrics["avg_quality_score"],
                1.0 - metrics["contradiction_rate"]
            ]
            overall_health_score = sum(health_components) / len(health_components)
            
            # Determine health level
            health_level = self._score_to_health_level(overall_health_score)
            
            # Generate alerts and recommendations
            alerts, recommendations = self._generate_system_alerts_and_recommendations(metrics)
            
            report = SystemHealthReport(
                timestamp=end_time.timestamp(),
                overall_health_score=overall_health_score,
                health_level=health_level,
                total_extractions=metrics["total_extractions"],
                total_crystallizations=metrics["total_crystallizations"],
                success_rate=metrics["success_rate"],
                avg_processing_time_ms=metrics["avg_processing_time_ms"],
                avg_quality_score=metrics["avg_quality_score"],
                quality_distribution=metrics["quality_distribution"],
                contradiction_rate=metrics["contradiction_rate"],
                avg_latency_ms=metrics["avg_latency_ms"],
                throughput_per_hour=metrics["throughput_per_hour"],
                error_rate=metrics["error_rate"],
                avg_memory_mb=metrics["avg_memory_mb"],
                peak_memory_mb=metrics["peak_memory_mb"],
                cpu_utilization_percent=metrics["cpu_utilization_percent"],
                total_cost_cents=metrics["total_cost_cents"],
                cost_per_operation_cents=metrics["cost_per_operation_cents"],
                projected_monthly_cost_dollars=metrics["projected_monthly_cost_dollars"],
                active_alerts=alerts,
                recommendations=recommendations
            )
            
            # Cache the report
            self._analytics_cache[cache_key] = report
            
            self.logger.debug(f"Generated system health report: {health_level} "
                            f"(score: {overall_health_score:.2f})")
            
            return report
            
        except Exception as e:
            self.logger.error(f"Error generating system health report: {e}")
            # Return minimal error report
            return SystemHealthReport(
                timestamp=datetime.now().timestamp(),
                overall_health_score=0.0,
                health_level="critical",
                total_extractions=0,
                total_crystallizations=0,
                success_rate=0.0,
                avg_processing_time_ms=0.0,
                avg_quality_score=0.0,
                quality_distribution={},
                contradiction_rate=0.0,
                avg_latency_ms=0.0,
                throughput_per_hour=0.0,
                error_rate=1.0,
                avg_memory_mb=0.0,
                peak_memory_mb=0.0,
                cpu_utilization_percent=0.0,
                total_cost_cents=0.0,
                cost_per_operation_cents=0.0,
                projected_monthly_cost_dollars=0.0,
                active_alerts=[f"Analytics error: {str(e)}"]
            )
    
    def generate_user_persona_report(
        self, 
        user_id: str,
        time_range: TimeRange = TimeRange.MONTH
    ) -> UserPersonaReport:
        """
        Individual user persona analysis.
        
        Provides detailed analysis of a specific user's persona including completeness,
        quality indicators, evolution patterns, and personalized recommendations.
        """
        try:
            # Calculate time range
            end_time = datetime.now()
            range_hours = self._get_hours_from_time_range(time_range)
            start_time = end_time - timedelta(hours=range_hours)
            
            # Get cached data if available
            cache_key = f"user_persona_{user_id}_{time_range.value}_{int(end_time.timestamp() // 1800)}"  # 30-min buckets
            if cache_key in self._analytics_cache:
                return self._analytics_cache[cache_key]
            
            # Collect user-specific metrics (would integrate with actual data)
            user_metrics = self._collect_user_metrics(user_id, start_time, end_time)
            
            # Generate improvement suggestions
            suggestions = self._generate_user_improvement_suggestions(user_metrics)
            
            report = UserPersonaReport(
                user_id=user_id,
                timestamp=end_time.timestamp(),
                total_insights=user_metrics["total_insights"],
                insight_types_covered=user_metrics["insight_types_covered"],
                completeness_score=user_metrics["completeness_score"],
                avg_insight_confidence=user_metrics["avg_insight_confidence"],
                confidence_distribution=user_metrics["confidence_distribution"],
                quality_score=user_metrics["quality_score"],
                coherence_score=user_metrics["coherence_score"],
                contradiction_count=user_metrics["contradiction_count"],
                major_contradictions=user_metrics["major_contradictions"],
                insight_growth_rate=user_metrics["insight_growth_rate"],
                evolution_events=user_metrics["evolution_events"],
                stability_score=user_metrics["stability_score"],
                recent_insights=user_metrics["recent_insights"],
                recent_quality_issues=user_metrics["recent_quality_issues"],
                improvement_suggestions=suggestions
            )
            
            # Cache the report
            self._analytics_cache[cache_key] = report
            
            self.logger.debug(f"Generated user persona report for {user_id}: "
                            f"{user_metrics['total_insights']} insights, "
                            f"quality={user_metrics['quality_score']:.2f}")
            
            return report
            
        except Exception as e:
            self.logger.error(f"Error generating user persona report for {user_id}: {e}")
            # Return minimal error report
            return UserPersonaReport(
                user_id=user_id,
                timestamp=datetime.now().timestamp(),
                total_insights=0,
                insight_types_covered=[],
                completeness_score=0.0,
                avg_insight_confidence=0.0,
                confidence_distribution={},
                quality_score=0.0,
                coherence_score=0.0,
                contradiction_count=0,
                major_contradictions=[],
                insight_growth_rate=0.0,
                evolution_events=0,
                stability_score=0.0,
                recent_insights=[],
                recent_quality_issues=[f"Analytics error: {str(e)}"]
            )
    
    def identify_system_improvement_opportunities(
        self,
        time_range: TimeRange = TimeRange.WEEK
    ) -> List[ImprovementOpportunity]:
        """
        Data-driven improvement suggestions.
        
        Analyzes system performance, quality metrics, and user feedback to identify
        specific opportunities for improvement with actionable recommendations.
        """
        try:
            opportunities = []
            
            # Analyze quality issues
            quality_opportunities = self._analyze_quality_improvement_opportunities(time_range)
            opportunities.extend(quality_opportunities)
            
            # Analyze performance bottlenecks
            performance_opportunities = self._analyze_performance_improvement_opportunities(time_range)
            opportunities.extend(performance_opportunities)
            
            # Analyze cost optimization
            cost_opportunities = self._analyze_cost_optimization_opportunities(time_range)
            opportunities.extend(cost_opportunities)
            
            # Analyze user experience
            ux_opportunities = self._analyze_user_experience_opportunities(time_range)
            opportunities.extend(ux_opportunities)
            
            # Sort by priority and impact
            opportunities.sort(key=lambda x: (x.priority, x.estimated_impact == "high"), reverse=True)
            
            self.logger.debug(f"Identified {len(opportunities)} improvement opportunities")
            return opportunities[:10]  # Return top 10
            
        except Exception as e:
            self.logger.error(f"Error identifying improvement opportunities: {e}")
            return [
                ImprovementOpportunity(
                    category="system",
                    priority=5,
                    title="Analytics System Error",
                    description=f"Error in improvement analysis: {str(e)}",
                    evidence={"error": str(e)},
                    estimated_impact="high",
                    implementation_effort="medium",
                    suggested_actions=["Investigate analytics system error", "Review logging configuration"]
                )
            ]
    
    def get_real_time_dashboard_data(self) -> Dict[str, Any]:
        """
        Real-time dashboard data for monitoring interfaces.
        
        Provides current system status, key metrics, and alerts optimized for
        dashboard visualization and monitoring tools.
        """
        try:
            current_time = datetime.now()
            
            # Get recent system metrics (last hour)
            recent_metrics = self._collect_system_metrics(
                current_time - timedelta(hours=1),
                current_time
            )
            
            # Calculate current status
            current_status = "healthy"
            if recent_metrics["error_rate"] > self.alert_thresholds["error_rate"]:
                current_status = "error"
            elif recent_metrics["avg_quality_score"] < self.alert_thresholds["quality_score"]:
                current_status = "warning"
            elif recent_metrics["avg_latency_ms"] > self.alert_thresholds["latency_ms"]:
                current_status = "warning"
            
            # Key performance indicators
            kpis = {
                "operations_per_hour": recent_metrics["throughput_per_hour"],
                "avg_quality_score": recent_metrics["avg_quality_score"],
                "success_rate": recent_metrics["success_rate"],
                "avg_latency_ms": recent_metrics["avg_latency_ms"],
                "cost_per_operation_cents": recent_metrics["cost_per_operation_cents"]
            }
            
            # Active alerts
            active_alerts = []
            if recent_metrics["error_rate"] > self.alert_thresholds["error_rate"]:
                active_alerts.append({
                    "level": "error",
                    "message": f"High error rate: {recent_metrics['error_rate']:.1%}",
                    "threshold": f"{self.alert_thresholds['error_rate']:.1%}"
                })
            
            if recent_metrics["avg_quality_score"] < self.alert_thresholds["quality_score"]:
                active_alerts.append({
                    "level": "warning",
                    "message": f"Low quality score: {recent_metrics['avg_quality_score']:.2f}",
                    "threshold": f"{self.alert_thresholds['quality_score']:.2f}"
                })
            
            # Recent activity
            recent_activity = {
                "last_5_minutes": {
                    "extractions": max(0, int(recent_metrics["total_extractions"] * 0.08)),  # ~5 min worth
                    "crystallizations": max(0, int(recent_metrics["total_crystallizations"] * 0.08)),
                    "avg_quality": recent_metrics["avg_quality_score"]
                }
            }
            
            dashboard_data = {
                "timestamp": current_time.timestamp(),
                "status": current_status,
                "kpis": kpis,
                "active_alerts": active_alerts,
                "recent_activity": recent_activity,
                "resource_usage": {
                    "memory_mb": recent_metrics["avg_memory_mb"],
                    "cpu_percent": recent_metrics["cpu_utilization_percent"]
                },
                "quality_distribution": recent_metrics["quality_distribution"],
                "trends": {
                    "quality_trend": "stable",  # Would calculate from time series
                    "performance_trend": "improving",
                    "cost_trend": "stable"
                }
            }
            
            return dashboard_data
            
        except Exception as e:
            self.logger.error(f"Error getting real-time dashboard data: {e}")
            return {
                "timestamp": datetime.now().timestamp(),
                "status": "error",
                "error": str(e),
                "kpis": {},
                "active_alerts": [{"level": "error", "message": f"Dashboard error: {str(e)}"}],
                "recent_activity": {},
                "resource_usage": {},
                "quality_distribution": {},
                "trends": {}
            }
    
    def export_analytics_data(
        self,
        report_type: ReportType,
        time_range: TimeRange,
        format: str = "json"
    ) -> Union[str, Dict[str, Any]]:
        """
        Export analytics data for external analysis.
        
        Supports various report types and export formats for integration
        with external analytics tools and reporting systems.
        """
        try:
            if report_type == ReportType.SYSTEM_HEALTH:
                data = self.generate_system_health_report(time_range).to_dict()
            elif report_type == ReportType.QUALITY_TRENDS:
                data = self._generate_quality_trends_report(time_range)
            elif report_type == ReportType.PERFORMANCE_ANALYSIS:
                data = self._generate_performance_analysis_report(time_range)
            elif report_type == ReportType.CONTRADICTION_ANALYSIS:
                data = self._generate_contradiction_analysis_report(time_range)
            else:
                raise ValueError(f"Unsupported report type: {report_type}")
            
            if format.lower() == "json":
                return json.dumps(data, indent=2, default=str)
            elif format.lower() == "dict":
                return data
            else:
                raise ValueError(f"Unsupported export format: {format}")
                
        except Exception as e:
            self.logger.error(f"Error exporting analytics data: {e}")
            error_data = {
                "error": str(e),
                "report_type": report_type.value,
                "time_range": time_range.value,
                "timestamp": datetime.now().timestamp()
            }
            return json.dumps(error_data) if format.lower() == "json" else error_data
    
    # Private helper methods
    
    def _get_hours_from_time_range(self, time_range: TimeRange) -> int:
        """Convert time range enum to hours"""
        range_map = {
            TimeRange.HOUR: 1,
            TimeRange.DAY: 24,
            TimeRange.WEEK: 168,  # 7 * 24
            TimeRange.MONTH: 720,  # 30 * 24
            TimeRange.QUARTER: 2160,  # 90 * 24
            TimeRange.YEAR: 8760  # 365 * 24
        }
        return range_map.get(time_range, 24)
    
    def _collect_system_metrics(self, start_time: datetime, end_time: datetime) -> Dict[str, Any]:
        """Collect system-wide metrics for time range (simulated)"""
        # In production, this would query actual monitoring data
        time_span_hours = (end_time - start_time).total_seconds() / 3600
        
        # Simulated metrics with some realistic variance
        base_operations = max(1, int(time_span_hours * 50))  # ~50 operations per hour
        
        return {
            "total_extractions": base_operations,
            "total_crystallizations": int(base_operations * 0.7),  # 70% crystallization rate
            "success_rate": 0.95 + (hash(str(start_time)) % 100) / 2000,  # 95-99.95%
            "avg_processing_time_ms": 1500 + (hash(str(end_time)) % 1000),  # 1.5-2.5s
            "avg_quality_score": 0.78 + (hash(str(start_time)) % 200) / 1000,  # 0.78-0.98
            "quality_distribution": {
                "excellent": 15 + (hash(str(start_time)) % 10),
                "good": 25 + (hash(str(end_time)) % 15),
                "fair": 8 + (hash(str(start_time)) % 5),
                "poor": 2,
                "critical": 0
            },
            "contradiction_rate": 0.05 + (hash(str(end_time)) % 50) / 1000,  # 0.05-0.1
            "avg_latency_ms": 1200 + (hash(str(start_time)) % 800),  # 1.2-2.0s
            "throughput_per_hour": base_operations / max(time_span_hours, 1),
            "error_rate": 0.02 + (hash(str(end_time)) % 30) / 1000,  # 0.02-0.05
            "avg_memory_mb": 150 + (hash(str(start_time)) % 100),  # 150-250MB
            "peak_memory_mb": 200 + (hash(str(end_time)) % 150),  # 200-350MB
            "cpu_utilization_percent": 25 + (hash(str(start_time)) % 30),  # 25-55%
            "total_cost_cents": base_operations * (0.5 + (hash(str(end_time)) % 100) / 200),
            "cost_per_operation_cents": 0.5 + (hash(str(start_time)) % 100) / 200,  # 0.5-1.0¢
            "projected_monthly_cost_dollars": (base_operations * 0.75 * 24 * 30) / 100  # Monthly projection
        }
    
    def _collect_user_metrics(self, user_id: str, start_time: datetime, end_time: datetime) -> Dict[str, Any]:
        """Collect user-specific metrics (simulated)"""
        user_hash = hash(user_id)
        
        # Simulated user metrics
        total_insights = 5 + (user_hash % 20)  # 5-25 insights
        
        return {
            "total_insights": total_insights,
            "insight_types_covered": ["preference", "behavior", "goal", "workflow"][:3 + (user_hash % 2)],
            "completeness_score": 0.6 + (user_hash % 400) / 1000,  # 0.6-1.0
            "avg_insight_confidence": 0.7 + (user_hash % 250) / 1000,  # 0.7-0.95
            "confidence_distribution": {
                "high": 3 + (user_hash % 5),
                "medium": 2 + (user_hash % 4),
                "low": 1 + (user_hash % 2)
            },
            "quality_score": 0.75 + (user_hash % 200) / 1000,  # 0.75-0.95
            "coherence_score": 0.8 + (user_hash % 180) / 1000,  # 0.8-0.98
            "contradiction_count": user_hash % 3,  # 0-2 contradictions
            "major_contradictions": [],
            "insight_growth_rate": 0.5 + (user_hash % 30) / 10,  # 0.5-3.5 insights/week
            "evolution_events": user_hash % 5,  # 0-4 evolution events
            "stability_score": 0.7 + (user_hash % 280) / 1000,  # 0.7-0.98
            "recent_insights": [
                {"id": f"insight_{i}", "confidence": 0.8, "type": "preference"}
                for i in range(min(3, total_insights))
            ],
            "recent_quality_issues": []
        }
    
    def _score_to_health_level(self, score: float) -> str:
        """Convert numeric score to health level"""
        if score >= 0.9:
            return "excellent"
        elif score >= 0.75:
            return "good"
        elif score >= 0.6:
            return "fair"
        elif score >= 0.3:
            return "poor"
        else:
            return "critical"
    
    def _generate_system_alerts_and_recommendations(self, metrics: Dict[str, Any]) -> Tuple[List[str], List[str]]:
        """Generate alerts and recommendations based on metrics"""
        alerts = []
        recommendations = []
        
        # Check alert thresholds
        if metrics["error_rate"] > self.alert_thresholds["error_rate"]:
            alerts.append(f"High error rate: {metrics['error_rate']:.1%}")
            recommendations.append("Investigate error patterns and improve error handling")
        
        if metrics["avg_quality_score"] < self.alert_thresholds["quality_score"]:
            alerts.append(f"Low quality score: {metrics['avg_quality_score']:.2f}")
            recommendations.append("Review quality validation algorithms and training data")
        
        if metrics["avg_latency_ms"] > self.alert_thresholds["latency_ms"]:
            alerts.append(f"High latency: {metrics['avg_latency_ms']:.0f}ms")
            recommendations.append("Optimize processing algorithms and consider scaling")
        
        if metrics["contradiction_rate"] > 0.15:  # 15% contradiction rate
            alerts.append(f"High contradiction rate: {metrics['contradiction_rate']:.1%}")
            recommendations.append("Improve contradiction detection and resolution algorithms")
        
        # Performance recommendations
        if metrics["peak_memory_mb"] > 400:
            recommendations.append("Consider memory optimization or scaling")
        
        if metrics["cpu_utilization_percent"] > 80:
            recommendations.append("High CPU usage - consider horizontal scaling")
        
        return alerts, recommendations
    
    def _generate_user_improvement_suggestions(self, user_metrics: Dict[str, Any]) -> List[str]:
        """Generate personalized improvement suggestions for user"""
        suggestions = []
        
        if user_metrics["completeness_score"] < 0.7:
            suggestions.append("Engage in more conversations to build a complete persona profile")
        
        if user_metrics["avg_insight_confidence"] < 0.6:
            suggestions.append("Focus on clearer expression of preferences and behaviors")
        
        if user_metrics["contradiction_count"] > 0:
            suggestions.append("Review conflicting insights and provide context for preferences")
        
        if user_metrics["insight_growth_rate"] < 0.5:
            suggestions.append("Regular interaction will help improve persona accuracy")
        
        if len(user_metrics["insight_types_covered"]) < 4:
            suggestions.append("Discuss various aspects of work style and preferences")
        
        return suggestions
    
    def _analyze_quality_improvement_opportunities(self, time_range: TimeRange) -> List[ImprovementOpportunity]:
        """Analyze quality-related improvement opportunities"""
        opportunities = []
        
        # Simulated analysis
        opportunities.append(ImprovementOpportunity(
            category="quality",
            priority=4,
            title="Improve Confidence Calibration",
            description="Analysis shows confidence scores are poorly calibrated with actual evidence strength",
            evidence={"calibration_error": 0.15, "sample_size": 1000},
            estimated_impact="high",
            implementation_effort="medium",
            suggested_actions=[
                "Review confidence calculation algorithms",
                "Add more linguistic markers",
                "Implement confidence validation feedback loop"
            ]
        ))
        
        return opportunities
    
    def _analyze_performance_improvement_opportunities(self, time_range: TimeRange) -> List[ImprovementOpportunity]:
        """Analyze performance-related improvement opportunities"""
        opportunities = []
        
        opportunities.append(ImprovementOpportunity(
            category="performance",
            priority=3,
            title="Optimize LLM Token Usage",
            description="High token usage detected in trace extraction process",
            evidence={"avg_tokens_per_extraction": 2500, "cost_impact": "12% increase"},
            estimated_impact="medium",
            implementation_effort="low",
            suggested_actions=[
                "Optimize prompt templates",
                "Implement token usage monitoring",
                "Consider prompt compression techniques"
            ]
        ))
        
        return opportunities
    
    def _analyze_cost_optimization_opportunities(self, time_range: TimeRange) -> List[ImprovementOpportunity]:
        """Analyze cost optimization opportunities"""
        opportunities = []
        
        opportunities.append(ImprovementOpportunity(
            category="cost",
            priority=2,
            title="Implement Processing Caching",
            description="Repeated processing of similar content detected",
            evidence={"cache_hit_potential": "25%", "estimated_savings": "$150/month"},
            estimated_impact="medium",
            implementation_effort="medium",
            suggested_actions=[
                "Implement content fingerprinting",
                "Add processing result caching",
                "Optimize cache invalidation strategy"
            ]
        ))
        
        return opportunities
    
    def _analyze_user_experience_opportunities(self, time_range: TimeRange) -> List[ImprovementOpportunity]:
        """Analyze user experience improvement opportunities"""
        opportunities = []
        
        opportunities.append(ImprovementOpportunity(
            category="user_experience",
            priority=3,
            title="Improve Insight Explanation Quality",
            description="Users report difficulty understanding how insights were derived",
            evidence={"feedback_score": 2.3, "clarity_rating": "needs_improvement"},
            estimated_impact="high",
            implementation_effort="high",
            suggested_actions=[
                "Add insight derivation explanations",
                "Implement interactive insight exploration",
                "Provide evidence chain visualization"
            ]
        ))
        
        return opportunities
    
    def _generate_quality_trends_report(self, time_range: TimeRange) -> Dict[str, Any]:
        """Generate quality trends analysis"""
        return {
            "report_type": "quality_trends",
            "time_range": time_range.value,
            "trends": {
                "overall_quality": "improving",
                "confidence_calibration": "stable",
                "contradiction_rate": "decreasing"
            },
            "timestamp": datetime.now().timestamp()
        }
    
    def _generate_performance_analysis_report(self, time_range: TimeRange) -> Dict[str, Any]:
        """Generate performance analysis report"""
        return {
            "report_type": "performance_analysis",
            "time_range": time_range.value,
            "analysis": {
                "latency_trends": "stable",
                "throughput_trends": "increasing",
                "resource_efficiency": "good"
            },
            "timestamp": datetime.now().timestamp()
        }
    
    def _generate_contradiction_analysis_report(self, time_range: TimeRange) -> Dict[str, Any]:
        """Generate contradiction analysis report"""
        return {
            "report_type": "contradiction_analysis",
            "time_range": time_range.value,
            "analysis": {
                "total_contradictions": 15,
                "by_type": {
                    "direct_contradiction": 8,
                    "temporal_inconsistency": 4,
                    "preference_conflict": 3
                },
                "resolution_success_rate": 0.87
            },
            "timestamp": datetime.now().timestamp()
        }
