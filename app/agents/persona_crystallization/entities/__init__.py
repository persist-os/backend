"""
Intelligence Entity System - Unified abstractions for Crystals and Stardust

This module provides the core abstractions that power both the Crystal system
(personality insights) and the Stardust system (project potentials).

Key Components:
- IntelligenceEntity: Base class for all intelligence entities

Note: Consolidation, storage, and processing have been moved to the unified 
intelligence system using Convergence SDK-powered natural selection evolution.
"""

from .base import IntelligenceEntity
from app.models.entity_models import LifecycleStage

__all__ = [
    "IntelligenceEntity",
    "LifecycleStage",
]

