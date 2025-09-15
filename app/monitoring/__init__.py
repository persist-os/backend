"""
Quality Assurance & Performance Monitoring Package

This package provides comprehensive monitoring, validation, and optimization 
infrastructure for the Autonomous Persona Crystallization System (APCS).

Key Components:
- PersonaQualityMonitor: Quality metrics and validation
- PersonaPerformanceTracker: Performance monitoring and analytics
- ContradictionDetector: Contradiction detection and resolution
- InsightValidator: Insight quality validation
- PersonaAnalytics: Analytics and reporting
"""

from .persona_quality_monitor import PersonaQualityMonitor
from .persona_performance_tracker import PersonaPerformanceTracker
from .persona_analytics import PersonaAnalytics

__all__ = [
    "PersonaQualityMonitor",
    "PersonaPerformanceTracker", 
    "PersonaAnalytics"
]
