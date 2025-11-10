"""
Crystal Intelligence System

Provides intelligent analysis and lifecycle management for crystals including:
- Usage tracking and observation
- Relationship detection via vector similarity
- Health scoring and review prioritization
- Contradiction analysis
- Automated archival suggestions

This system runs entirely in the background and never blocks user-facing operations.

Note: Most functionality has been moved to the unified intelligence system.
"""

# Only import the essential crystal helpers that are still needed
from .crystal_helpers import (
    extract_crystal_keywords,
    merge_crystal_evidence,
    crystal_to_dict,
    create_crystal_from_dict
)

# Minimal observe_crystals decorator for compatibility
def observe_crystals(context: str = "api"):
    """
    Minimal observe_crystals decorator for compatibility.
    
    This is a placeholder decorator that maintains compatibility with existing
    code while the unified intelligence system is being fully integrated.
    
    Args:
        context: Context for the observation (e.g., "api", "background")
        
    Returns:
        Decorator function
    """
    def decorator(func):
        def wrapper(*args, **kwargs):
            # For now, just call the original function without any observation
            return func(*args, **kwargs)
        return wrapper
    return decorator

__all__ = [
    'extract_crystal_keywords',
    'merge_crystal_evidence', 
    'crystal_to_dict',
    'create_crystal_from_dict',
    'observe_crystals',
]
