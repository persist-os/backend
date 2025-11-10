"""
Shared factory result types and data structures.

All entity factories return FactoryResult for consistent error handling.
"""

from dataclasses import dataclass
from typing import List, Optional, Dict, Any


@dataclass
class FactoryResult:
    """
    Bulletproof result container for all factory operations.
    
    Attributes:
        success: Whether the operation succeeded
        created_ids: List of created entity IDs (Convex IDs)
        error: Error message if operation failed
        metadata: Optional metadata about the operation (e.g., consolidation info)
    """
    success: bool
    created_ids: List[str]
    error: Optional[str] = None
    metadata: Optional[Dict[str, Any]] = None

