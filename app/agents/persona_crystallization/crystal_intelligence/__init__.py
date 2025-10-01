"""
Crystal Intelligence System

Provides intelligent analysis and lifecycle management for crystals including:
- Usage tracking and observation
- Relationship detection via vector similarity
- Health scoring and review prioritization
- Contradiction analysis
- Automated archival suggestions

This system runs entirely in the background and never blocks user-facing operations.
"""

from .observatory import (
    CrystalObservatory,
    observe_crystals,
    observe_retrieval
)

__all__ = [
    'CrystalObservatory',
    'observe_crystals',
    'observe_retrieval',
]
