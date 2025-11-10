"""
Entity Factories Package - Bulletproof entity creation from AI models.

This package provides factories for creating different entity types from AI-generated
data with ZERO parameter errors through strict type checking and explicit field mapping.

Factories:
    - ShardFactory: Creates crystal shards
    - CognitiveFieldFactory: Creates cognitive fields (layered, minimal, full)
    - StardustFactory: Creates stardust with consolidation
    - DualSpeciesFactory: Creates both shards and stardust

Usage:
    from app.agents.unified_intelligence.entity_factories import (
        ShardFactory, CognitiveFieldFactory, StardustFactory, DualSpeciesFactory,
        FactoryResult
    )
"""

from .factory_result import FactoryResult
from .shard_factory import ShardFactory
from .cognitive_field_factory import CognitiveFieldFactory
from .stardust_factory import StardustFactory
from .dual_species_factory import DualSpeciesFactory

__all__ = [
    "FactoryResult",
    "ShardFactory",
    "CognitiveFieldFactory",
    "StardustFactory",
    "DualSpeciesFactory",
]

