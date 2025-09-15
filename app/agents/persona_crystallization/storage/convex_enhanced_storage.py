"""
Convex Storage Interface for Enhanced Persona Traces.

This module provides functions to store enhanced persona traces in Convex,
following established patterns from the convex_toolkit API modules.
"""

import logging
from typing import List, Dict, Any
from app.models.persona_crystallization import PersonaTrace, CrystallizedInsight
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


async def store_enhanced_crystallized_insights(
    user_id: str,
    insights: List[CrystallizedInsight]
) -> Dict[str, Any]:
    """Store crystallized insights with enhanced metadata."""
    try:
        enhanced_insights = []
        for insight in insights:
            # Add enhanced metadata to insights
            enhanced_insight_data = insight.dict()
            enhanced_insight_data["enhancement_metadata"] = {
                "storage_version": "enhanced_1.0",
                "processing_timestamp": insight.last_updated.timestamp(),
                "enhanced_confidence": getattr(insight, 'confidence', 0.0)
            }
            enhanced_insights.append(enhanced_insight_data)
        
        result = await call_convex_api(
            path="api/persona/store_enhanced_crystallized_insights",
            method="POST",
            args={
                "user_id": user_id,
                "insights": enhanced_insights
            }
        )
        if result.get("success"):
            return result
        raise Exception(result.get("error", "Unknown enhanced insights storage error"))
    except Exception as e:
        logger.error(f"Error storing enhanced crystallized insights: {str(e)}")
        # Fall back to regular storage if enhanced storage fails
        logger.info("Falling back to standard insights storage")
        from app.convex_toolkit.api.persona_crystallization_convex import store_crystallized_insights
        return await store_crystallized_insights(user_id, insights)
