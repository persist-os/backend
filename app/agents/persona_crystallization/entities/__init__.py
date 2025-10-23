"""
Intelligence Entity System - Unified abstractions for Crystals and Stardust

This module provides the core abstractions that power both the Crystal system
(personality insights) and the Stardust system (project potentials).

Key Components:
- IntelligenceEntity: Base class for all intelligence entities
- ConsolidationEngine: Hybrid keyword + LLM consolidation
- LifecycleManager: LLM-based stage evolution
- EntityStorage: Unified storage interface
- EntityProcessor: Unified processing pipeline

Philosophy:
Both crystals and stardust follow the same fundamental pattern:
Detection → Accumulation → Consolidation → Evolution → Graduation
"""

from .base import IntelligenceEntity
from .consolidation import ConsolidationEngine, HybridConsolidationStrategy
from .lifecycle import LifecycleManager
from .storage import EntityStorage, CrystalStorage, StardustStorage
from .processor import EntityProcessor
from .crystal_entity import CrystalEntity
from .stardust_entity import StardustEntity
from app.models.entity_models import LifecycleStage

__all__ = [
    "IntelligenceEntity",
    "LifecycleStage",
    "ConsolidationEngine",
    "HybridConsolidationStrategy",
    "LifecycleManager",
    "EntityStorage",
    "CrystalStorage",
    "StardustStorage",
    "EntityProcessor",
    "CrystalEntity",
    "StardustEntity",
]

