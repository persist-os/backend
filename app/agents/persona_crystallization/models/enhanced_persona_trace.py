"""
Enhanced Persona Trace data model for Task 3B-1.

This module provides the Python dataclass equivalent of the enhanced schema from Task 1A,
including all 8 new psychological fields for advanced persona crystallization.
"""

from dataclasses import dataclass
from typing import Optional, Dict, Any
from ....models.persona_crystallization import PersonaTrace


@dataclass
class EnhancedPersonaTrace(PersonaTrace):
    """Enhanced psychological trace with 8 additional psychological analysis fields."""
    
    # 8 new psychological fields from Task 1A
    decision_context: float = 0.0  # Decision-making context intensity (0.0-1.0)
    emotional_intensity: float = 0.0  # Emotional weight of psychological insight (0.0-1.0)
    consistency_indicator: float = 0.0  # Consistency with user's established patterns (0.0-1.0)
    evolution_marker: float = 0.0  # Likelihood of change over time (0.0-1.0)
    interaction_style: float = 0.0  # Communication/interaction preference strength (0.0-1.0)
    value_alignment: float = 0.0  # Alignment with core values (0.0-1.0)
    cognitive_pattern: float = 0.0  # Cognitive processing pattern strength (0.0-1.0)
    behavioral_trigger: float = 0.0  # Likelihood to trigger specific behaviors (0.0-1.0)
    
    # Token dam metadata for processing context
    processing_context: Optional[Dict[str, Any]] = None
