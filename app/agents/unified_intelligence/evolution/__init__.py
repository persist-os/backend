"""
🧬 Evolution Package - Natural Selection System

This package contains the natural selection evolution system that replaces
manual evolution with Convergence SDK-powered genetic algorithms.

Components:
- fitness_calculator.py: Calculate fitness using existing context usage logs
- natural_selection_engine.py: Use Convergence SDK for evolution
- evolution_triggers.py: Trigger evolution based on activity thresholds
"""

from .fitness_calculator import FitnessCalculator
from .natural_selection_engine import NaturalSelectionEngine
from .evolution_triggers import EvolutionTrigger

__all__ = ["FitnessCalculator", "NaturalSelectionEngine", "EvolutionTrigger"]
