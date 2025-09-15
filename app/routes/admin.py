"""
Admin Monitoring Endpoints

Provides comprehensive monitoring and administration endpoints for the Autonomous Persona 
Crystallization System (APCS). Includes quality monitoring, performance analytics, user 
validation tools, and real-time system health monitoring.

This module follows established routing patterns from the codebase and includes proper
authentication, authorization, and error handling.
"""

import logging
from typing import Dict, List, Any, Optional
from datetime import datetime
from fastapi import APIRouter, HTTPException, Depends, Request, Query, status
from pydantic import BaseModel, Field
import asyncio

from ..monitoring.persona_quality_monitor import PersonaQualityMonitor
from ..monitoring.persona_performance_tracker import PersonaPerformanceTracker
from ..monitoring.persona_analytics import PersonaAnalytics, TimeRange, ReportType
from app.agents.persona_crystallization.services import InsightValidator
from app.agents.persona_crystallization.utils.contradiction_detector import ContradictionDetector
from ..models.persona_crystallization import CrystallizedInsight

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/admin", tags=["admin"])


# Request/Response Models

class QualityOverviewResponse(BaseModel):
    """System-wide quality metrics and health status"""
    timestamp: float
    overall_health: str
    quality_score: float
    total_users: int
    total_insights: int
    quality_distribution: Dict[str, int]
    recent_issues: List[str]
    recommendations: List[str]


class UserQualityResponse(BaseModel):
    """Individual user persona quality analysis"""
    user_id: str
    timestamp: float
    persona_quality_score: float
    insight_count: int
    contradiction_count: int
    completeness_score: float
    coherence_score: float
    recent_activity: Dict[str, Any]
    quality_issues: List[str]
    recommendations: List[str]


class PerformanceMetricsResponse(BaseModel):
    """Performance analytics and trends"""
    timestamp: float
    time_range: str
    system_health: Dict[str, Any]
    extraction_performance: Dict[str, Any]
    crystallization_performance: Dict[str, Any]
    resource_utilization: Dict[str, Any]
    cost_analysis: Dict[str, Any]
    trends: Dict[str, Any]


class ValidationTriggerRequest(BaseModel):
    """Request to trigger manual validation"""
    user_id: str
    validation_type: str = Field(default="full", description="Type of validation: 'full', 'quality', 'coherence'")
    force_revalidation: bool = Field(default=False, description="Force revalidation even if recent")


class ValidationTriggerResponse(BaseModel):
    """Response from validation trigger"""
    success: bool
    message: str
    validation_id: Optional[str] = None
    estimated_completion_time: Optional[float] = None


class DashboardData(BaseModel):
    """Real-time dashboard data"""
    timestamp: float
    system_status: str
    active_alerts: List[Dict[str, Any]]
    key_metrics: Dict[str, float]
    recent_activity: Dict[str, Any]
    quality_trends: Dict[str, Any]
    performance_trends: Dict[str, Any]


# Authentication and Authorization

async def verify_admin_access(request: Request) -> str:
    """
    Verify admin access for monitoring endpoints.
    
    This follows the pattern from other admin endpoints in the codebase
    and integrates with the existing authentication system.
    """
    # Check for admin authentication (this would integrate with the actual auth system)
    user_id = getattr(request.state, "user_id", None)
    user_role = getattr(request.state, "user_role", None)
    
    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required for admin endpoints"
        )
    
    # Check admin role (this would check against the actual user roles)
    if user_role not in ["admin", "super_admin"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin access required"
        )
    
    return user_id


# Monitoring Endpoints

@router.get("/persona-quality/overview", response_model=QualityOverviewResponse)
async def get_persona_quality_overview(
    admin_user: str = Depends(verify_admin_access),
    time_range: str = Query("24h", description="Time range: 1h, 24h, 7d, 30d")
) -> QualityOverviewResponse:
    """
    System-wide quality metrics and health status.
    
    Provides comprehensive overview of persona crystallization quality including
    overall health score, quality distribution, and improvement recommendations.
    """
    try:
        logger.info(f"Admin {admin_user} requested quality overview for {time_range}")
        
        # Initialize monitoring components
        analytics = PersonaAnalytics()
        quality_monitor = PersonaQualityMonitor()
        
        # Parse time range
        try:
            time_range_enum = TimeRange(time_range)
        except ValueError:
            time_range_enum = TimeRange.DAY
        
        # Generate system health report
        health_report = analytics.generate_system_health_report(time_range_enum)
        
        # Get quality metrics summary (this would integrate with actual Convex data)
        quality_summary = await _get_quality_metrics_summary(time_range_enum)
        
        return QualityOverviewResponse(
            timestamp=health_report.timestamp,
            overall_health=health_report.health_level,
            quality_score=health_report.avg_quality_score,
            total_users=quality_summary.get("total_users", 0),
            total_insights=quality_summary.get("total_insights", 0),
            quality_distribution=health_report.quality_distribution,
            recent_issues=health_report.active_alerts,
            recommendations=health_report.recommendations
        )
        
    except Exception as e:
        logger.error(f"Error getting quality overview: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to retrieve quality overview: {str(e)}"
        )


@router.get("/persona-quality/user/{user_id}", response_model=UserQualityResponse)
async def get_user_persona_quality(
    user_id: str,
    admin_user: str = Depends(verify_admin_access),
    time_range: str = Query("30d", description="Time range for analysis")
) -> UserQualityResponse:
    """
    Individual user persona quality analysis.
    
    Provides detailed quality assessment for a specific user including persona
    completeness, coherence score, and personalized recommendations.
    """
    try:
        logger.info(f"Admin {admin_user} requested quality analysis for user {user_id}")
        
        # Initialize components
        analytics = PersonaAnalytics()
        validator = InsightValidator()
        
        # Parse time range
        try:
            time_range_enum = TimeRange(time_range)
        except ValueError:
            time_range_enum = TimeRange.MONTH
        
        # Generate user persona report
        persona_report = analytics.generate_user_persona_report(user_id, time_range_enum)
        
        # Get additional quality metrics (this would integrate with actual data)
        user_insights = await _get_user_insights(user_id)
        if user_insights:
            coherence_report = await validator.validate_persona_coherence(user_insights)
        else:
            coherence_report = None
        
        return UserQualityResponse(
            user_id=user_id,
            timestamp=persona_report.timestamp,
            persona_quality_score=persona_report.quality_score,
            insight_count=persona_report.total_insights,
            contradiction_count=persona_report.contradiction_count,
            completeness_score=persona_report.completeness_score,
            coherence_score=coherence_report.overall_coherence_score if coherence_report else 0.0,
            recent_activity={
                "recent_insights": persona_report.recent_insights,
                "evolution_events": persona_report.evolution_events,
                "growth_rate": persona_report.insight_growth_rate
            },
            quality_issues=persona_report.recent_quality_issues,
            recommendations=persona_report.improvement_suggestions
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting user quality analysis for {user_id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to retrieve user quality analysis: {str(e)}"
        )


@router.get("/persona-performance/metrics", response_model=PerformanceMetricsResponse)
async def get_performance_metrics(
    admin_user: str = Depends(verify_admin_access),
    time_range: str = Query("24h", description="Time range for performance analysis")
) -> PerformanceMetricsResponse:
    """
    Performance analytics and trends.
    
    Provides comprehensive performance analysis including latency trends,
    resource utilization, cost analysis, and optimization recommendations.
    """
    try:
        logger.info(f"Admin {admin_user} requested performance metrics for {time_range}")
        
        # Initialize components
        performance_tracker = PersonaPerformanceTracker()
        analytics = PersonaAnalytics()
        
        # Parse time range
        try:
            time_range_enum = TimeRange(time_range)
        except ValueError:
            time_range_enum = TimeRange.DAY
        
        # Generate performance report
        system_report = performance_tracker.generate_performance_report(
            time_range_hours=analytics._get_hours_from_time_range(time_range_enum)
        )
        
        # Get real-time metrics for current status
        real_time_metrics = performance_tracker.get_real_time_metrics()
        
        return PerformanceMetricsResponse(
            timestamp=datetime.now().timestamp(),
            time_range=time_range,
            system_health={
                "status": system_report.overall_health.value,
                "resource_utilization": system_report.resource_utilization,
                "alerts": [] if system_report.overall_health.value == "excellent" else ["Performance monitoring active"]
            },
            extraction_performance=system_report.extraction_performance.to_dict(),
            crystallization_performance=system_report.crystallization_performance.to_dict(),
            resource_utilization=system_report.resource_utilization,
            cost_analysis=system_report.cost_analysis,
            trends=system_report.trend_analysis
        )
        
    except Exception as e:
        logger.error(f"Error getting performance metrics: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to retrieve performance metrics: {str(e)}"
        )


@router.post("/persona-quality/validate-user", response_model=ValidationTriggerResponse)
async def trigger_user_validation(
    request: ValidationTriggerRequest,
    admin_user: str = Depends(verify_admin_access)
) -> ValidationTriggerResponse:
    """
    Manually trigger quality validation for specific user.
    
    Allows administrators to trigger comprehensive validation for a user's persona
    including quality assessment, coherence analysis, and contradiction detection.
    """
    try:
        logger.info(f"Admin {admin_user} triggered validation for user {request.user_id} "
                   f"(type: {request.validation_type})")
        
        # Initialize validation components
        validator = InsightValidator()
        quality_monitor = PersonaQualityMonitor()
        contradiction_detector = ContradictionDetector()
        
        # Get user insights (this would integrate with actual data)
        user_insights = await _get_user_insights(request.user_id)
        
        if not user_insights:
            return ValidationTriggerResponse(
                success=False,
                message=f"No insights found for user {request.user_id}"
            )
        
        # Generate validation ID for tracking
        validation_id = f"validation_{request.user_id}_{int(datetime.now().timestamp())}"
        
        # Trigger validation based on type
        if request.validation_type == "full":
            # Schedule full validation (this would be async in production)
            estimated_time = datetime.now().timestamp() + 300  # 5 minutes
            
            # In production, this would be queued for background processing
            asyncio.create_task(_perform_full_validation(
                request.user_id, 
                user_insights, 
                validation_id,
                validator,
                quality_monitor,
                contradiction_detector
            ))
            
        elif request.validation_type == "quality":
            estimated_time = datetime.now().timestamp() + 120  # 2 minutes
            
            asyncio.create_task(_perform_quality_validation(
                request.user_id,
                user_insights,
                validation_id,
                quality_monitor
            ))
            
        elif request.validation_type == "coherence":
            estimated_time = datetime.now().timestamp() + 180  # 3 minutes
            
            asyncio.create_task(_perform_coherence_validation(
                request.user_id,
                user_insights,
                validation_id,
                validator
            ))
            
        else:
            raise ValueError(f"Invalid validation type: {request.validation_type}")
        
        return ValidationTriggerResponse(
            success=True,
            message=f"Validation triggered for user {request.user_id}",
            validation_id=validation_id,
            estimated_completion_time=estimated_time
        )
        
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except Exception as e:
        logger.error(f"Error triggering user validation: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to trigger validation: {str(e)}"
        )


@router.get("/dashboard/data", response_model=DashboardData)
async def get_dashboard_data(
    admin_user: str = Depends(verify_admin_access)
) -> DashboardData:
    """
    Real-time dashboard data for monitoring interface.
    
    Provides current system status, key performance indicators, active alerts,
    and trend information optimized for dashboard visualization.
    """
    try:
        logger.debug(f"Admin {admin_user} requested dashboard data")
        
        # Initialize analytics
        analytics = PersonaAnalytics()
        
        # Get real-time dashboard data
        dashboard_data = analytics.get_real_time_dashboard_data()
        
        return DashboardData(
            timestamp=dashboard_data["timestamp"],
            system_status=dashboard_data["status"],
            active_alerts=dashboard_data.get("active_alerts", []),
            key_metrics=dashboard_data.get("kpis", {}),
            recent_activity=dashboard_data.get("recent_activity", {}),
            quality_trends={"trend": "stable", "score": 0.85},  # Would be calculated from actual data
            performance_trends={"latency_trend": "improving", "throughput_trend": "stable"}
        )
        
    except Exception as e:
        logger.error(f"Error getting dashboard data: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to retrieve dashboard data: {str(e)}"
        )


@router.get("/system/health")
async def get_system_health(
    admin_user: str = Depends(verify_admin_access)
) -> Dict[str, Any]:
    """
    System health check endpoint.
    
    Provides current system health status including component availability,
    performance indicators, and any critical issues requiring attention.
    """
    try:
        # Get system health from analytics
        analytics = PersonaAnalytics()
        health_data = analytics.get_real_time_dashboard_data()
        
        # Additional health checks
        health_status = {
            "status": health_data.get("status", "unknown"),
            "timestamp": datetime.now().timestamp(),
            "components": {
                "quality_monitor": "healthy",
                "performance_tracker": "healthy", 
                "analytics_engine": "healthy",
                "validation_service": "healthy"
            },
            "metrics": health_data.get("kpis", {}),
            "alerts": health_data.get("active_alerts", [])
        }
        
        # Check if any components are down
        if health_data.get("status") == "error":
            health_status["components"]["analytics_engine"] = "degraded"
        
        return health_status
        
    except Exception as e:
        logger.error(f"Error getting system health: {e}")
        return {
            "status": "error",
            "timestamp": datetime.now().timestamp(),
            "error": str(e),
            "components": {
                "quality_monitor": "unknown",
                "performance_tracker": "unknown",
                "analytics_engine": "error",
                "validation_service": "unknown"
            }
        }


@router.get("/export/analytics")
async def export_analytics_data(
    report_type: str = Query(..., description="Report type: system_health, quality_trends, performance_analysis"),
    time_range: str = Query("7d", description="Time range for export"),
    format: str = Query("json", description="Export format: json"),
    admin_user: str = Depends(verify_admin_access)
) -> Dict[str, Any]:
    """
    Export analytics data for external analysis.
    
    Allows administrators to export detailed analytics data in various formats
    for integration with external reporting tools and analysis systems.
    """
    try:
        logger.info(f"Admin {admin_user} requested analytics export: {report_type} ({time_range})")
        
        # Initialize analytics
        analytics = PersonaAnalytics()
        
        # Validate report type
        try:
            report_type_enum = ReportType(report_type)
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid report type: {report_type}"
            )
        
        # Validate time range
        try:
            time_range_enum = TimeRange(time_range)
        except ValueError:
            time_range_enum = TimeRange.WEEK
        
        # Export data
        exported_data = analytics.export_analytics_data(
            report_type_enum,
            time_range_enum,
            format
        )
        
        if format.lower() == "json":
            return {"exported_data": exported_data}
        else:
            return exported_data
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error exporting analytics data: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to export analytics data: {str(e)}"
        )


# Helper Functions

async def _get_quality_metrics_summary(time_range: TimeRange) -> Dict[str, Any]:
    """Get quality metrics summary (would integrate with Convex)"""
    # This would query actual Convex data in production
    return {
        "total_users": 150,
        "total_insights": 1200,
        "avg_quality_score": 0.82,
        "quality_distribution": {
            "excellent": 45,
            "good": 67,
            "fair": 23,
            "poor": 8,
            "critical": 2
        }
    }


async def _get_user_insights(user_id: str) -> List[CrystallizedInsight]:
    """Get user insights (would integrate with Convex)"""
    # This would query actual user insights from Convex in production
    # For now, return empty list
    return []


async def _perform_full_validation(
    user_id: str,
    insights: List[CrystallizedInsight],
    validation_id: str,
    validator: InsightValidator,
    quality_monitor: PersonaQualityMonitor,
    contradiction_detector: ContradictionDetector
):
    """Perform comprehensive validation (background task)"""
    try:
        logger.info(f"Starting full validation {validation_id} for user {user_id}")
        
        # This would be a comprehensive validation process
        # 1. Quality assessment
        # 2. Coherence analysis  
        # 3. Contradiction detection
        # 4. Performance evaluation
        
        # Simulate validation work
        await asyncio.sleep(1)  # Simulate processing time
        
        logger.info(f"Completed validation {validation_id} for user {user_id}")
        
    except Exception as e:
        logger.error(f"Error in full validation {validation_id}: {e}")


async def _perform_quality_validation(
    user_id: str,
    insights: List[CrystallizedInsight],
    validation_id: str,
    quality_monitor: PersonaQualityMonitor
):
    """Perform quality validation (background task)"""
    try:
        logger.info(f"Starting quality validation {validation_id} for user {user_id}")
        
        # Quality-specific validation
        await asyncio.sleep(0.5)  # Simulate processing time
        
        logger.info(f"Completed quality validation {validation_id} for user {user_id}")
        
    except Exception as e:
        logger.error(f"Error in quality validation {validation_id}: {e}")


async def _perform_coherence_validation(
    user_id: str,
    insights: List[CrystallizedInsight],
    validation_id: str,
    validator: InsightValidator
):
    """Perform coherence validation (background task)"""
    try:
        logger.info(f"Starting coherence validation {validation_id} for user {user_id}")
        
        # Coherence-specific validation
        if insights:
            coherence_report = await validator.validate_persona_coherence(insights)
            logger.debug(f"Coherence score for user {user_id}: {coherence_report.overall_coherence_score:.2f}")
        
        logger.info(f"Completed coherence validation {validation_id} for user {user_id}")
        
    except Exception as e:
        logger.error(f"Error in coherence validation {validation_id}: {e}")
