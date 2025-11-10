"""
Context Usage Convex API - Perfect Alignment with Backend Models

Provides toolkit functions for context usage logs following the established pattern:
- Uses base.py call_convex_api
- Uses convex_response_handler for consistent response handling
- Perfect alignment with backend models and convex types
"""

import logging
from typing import List, Optional, Dict, Any
from .base import call_convex_api
from app.convex_toolkit.models.base import ConvexResponse
from app.convex_toolkit.convex_response_handler import unwrap_convex_response
from app.models.context_usage_models import (
    GetUsageLogsRequest,
    OutputType
)

logger = logging.getLogger(__name__)

# === CONTEXT USAGE FUNCTIONS ===

async def get_context_usage_logs(
    user_id: str,
    start_time: Optional[int] = None,
    end_time: Optional[int] = None,
    limit: Optional[int] = None,
    output_type: Optional[OutputType] = None
) -> ConvexResponse[List[Dict[str, Any]]]:
    """
    Get context usage logs with time window filtering.
    
    Used by fitness calculator for natural selection evolution.
    Perfect alignment with backend models and convex types.
    
    Args:
        user_id: User identifier
        start_time: Start timestamp in milliseconds (optional)
        end_time: End timestamp in milliseconds (optional)
        limit: Maximum number of logs to return (optional)
        output_type: Filter by output type (optional)
        
    Returns:
        ConvexResponse[List[Dict[str, Any]]]: List of context usage logs
    """
    try:
        # Create request using Pydantic model for validation
        request = GetUsageLogsRequest(
            userId=user_id,
            startTime=start_time,
            endTime=end_time,
            limit=limit,
            outputType=output_type
        )
        
        # Convert to camelCase for Convex API
        args = {
            "userId": request.userId,
            "startTime": request.startTime,
            "endTime": request.endTime,
            "limit": request.limit,
            "outputType": request.outputType.value if request.outputType else None
        }
        
        # Call Convex API using established pattern
        raw_response = await call_convex_api(
            path="api/context-usage/get-usage-logs",
            method="POST",
            args=args
        )
        
        # Use centralized response handler
        return unwrap_convex_response(raw_response, context="get_context_usage_logs")
        
    except Exception as e:
        logger.error(f"❌ [CONTEXT_USAGE_CONVEX] get_context_usage_logs failed: {e}", exc_info=True)
        return ConvexResponse.error_response(f"get_context_usage_logs failed: {str(e)}")
