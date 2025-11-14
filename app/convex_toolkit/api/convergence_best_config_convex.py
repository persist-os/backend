"""
Convex toolkit for convergence_best_configs queries.

Follows Pattern 2 (Backend-to-Convex Bridge) and Pattern 10 (ConvexResponse handling).
Mirrors HTTP endpoint: GET /api/convergence/best-configs/:system_name
"""
from typing import Dict, Any, Optional
import logging

from app.convex_toolkit.api.base import call_convex_api
from app.convex_toolkit.convex_response_handler import unwrap_convex_response
from app.convex_toolkit.models.base import ConvexResponse

logger = logging.getLogger(__name__)


async def get_best_config(system_name: str) -> ConvexResponse[Dict[str, Any]]:
    """
    Get best config for a system from convergence_best_configs.
    
    Follows Pattern 2 (Backend-to-Convex Bridge):
    - Mirrors HTTP path exactly: api/convergence/best-configs/{system_name}
    - Uses GET method
    - Path parameter included in path string
    
    Follows Pattern 10 (ConvexResponse handling):
    - Returns ConvexResponse (not Dict)
    - Uses .success, .data, .error attributes
    - Uses unwrap_convex_response() to handle response
    
    Args:
        system_name: System name (e.g., "reddit")
    
    Returns:
        ConvexResponse with config data dict containing:
        - system_name: str
        - config_params: dict (model, temperature, max_completion_tokens, etc.)
        - score: float
        - optimization_run_id: str
        - created_at: int
        - updated_at: int
    
    Example:
        >>> response = await get_best_config("reddit")
        >>> if response.success and response.data:
        ...     config_params = response.data.get("config_params", {})
        ...     model = config_params.get("model")
    """
    try:
        # Path parameter included in path string (GET method)
        # HTTP endpoint: GET /api/convergence/best-configs/:system_name
        response = await call_convex_api(
            path=f"api/convergence/best-configs/{system_name}",
            method="GET",
            args={}  # No query params for path parameter endpoint
        )
        
        # Use Pattern 10: unwrap_convex_response() to handle response
        return unwrap_convex_response(response, context="get_best_config")
        
    except Exception as e:
        logger.error(
            f"[CONVERGENCE_BEST_CONFIG_CONVEX] get_best_config failed for {system_name}: {e}",
            exc_info=True
        )
        return ConvexResponse.error_response(f"get_best_config failed: {str(e)}")

