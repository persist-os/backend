"""
Convex Storage Interface for Enhanced Persona Traces.

This module provides functions to store enhanced persona traces in Convex,
following established patterns from the convex_toolkit API modules.
"""

import logging
from typing import List
from app.models.persona_crystallization import PersonaTrace
from app.convex_toolkit.api.base import call_convex_api

logger = logging.getLogger(__name__)

# Type alias for enhanced traces (assuming same as PersonaTrace for now)
EnhancedPersonaTrace = PersonaTrace


async def store_enhanced_trace(trace: EnhancedPersonaTrace) -> str:
    """Store a single enhanced trace in Convex."""
    try:
        result = await call_convex_api(
            path="api/persona/store_enhanced_trace",
            method="POST",
            args=trace.dict()
        )
        if result.get("success") and result.get("data"):
            return result["data"]["id"]
        raise Exception(result.get("error", "Unknown storage error"))
    except Exception as e:
        logger.error(f"Error storing enhanced trace: {str(e)}")
        raise


async def batch_store_enhanced_traces(traces: List[EnhancedPersonaTrace]) -> List[str]:
    """Store multiple enhanced traces in Convex."""
    try:
        result = await call_convex_api(
            path="api/persona/batch_store_enhanced_traces", 
            method="POST",
            args={"traces": [trace.dict() for trace in traces]}
        )
        if result.get("success") and result.get("data"):
            return result["data"]["ids"]
        raise Exception(result.get("error", "Unknown batch storage error"))
    except Exception as e:
        logger.error(f"Error batch storing enhanced traces: {str(e)}")
        raise
