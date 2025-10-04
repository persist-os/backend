"""
Convex Intelligence API - Python interface to Convex crystal_intelligence system.

Provides functions to interact with the crystal crystal_intelligence system from Python:
- Trigger crystal_intelligence analysis
- Query crystal_intelligence state
- Update crystal_intelligence data

Follows the established pattern from crystal_convex.py using call_convex_api.
"""

import logging
from typing import Optional, Dict, Any, List
from .base import call_convex_api

logger = logging.getLogger(__name__)


async def get_user_intelligence_config(
    user_id: str
) -> Dict[str, Any]:
    """
    Get user's crystal_intelligence configuration.
    
    Returns default config if user hasn't customized settings.
    
    Args:
        user_id: User ID to get config for
        
    Returns:
        Formatted API response with config data
    """
    path = "api/intelligence/config"
    response = await call_convex_api(
        path,
        method="POST",
        args={"userId": user_id},
        timeout=10
    )
    return response


async def update_crystal_intelligence(
    user_id: str,
    crystal_id: str,
    intelligence_data: Dict[str, Any],
    analysis_depth: str = "standard"
) -> Dict[str, Any]:
    """
    Update crystal_intelligence state for a crystal.
    
    Called by the analyzer after computing crystal_intelligence.
    
    Args:
        user_id: User ID
        crystal_id: Crystal ID
        intelligence_data: Intelligence data to store
        analysis_depth: Depth of analysis performed
        
    Returns:
        Formatted API response
    """
    path = "api/intelligence/update"
    response = await call_convex_api(
        path,
        method="POST",
        args={
            "userId": user_id,
            "crystalId": crystal_id,
            "intelligence": intelligence_data,  # Match Convex parameter name
            "analysis_depth": analysis_depth
        },
        timeout=15
    )
    
    if response.get("success"):
        logger.debug(
            f"[INTELLIGENCE API] Updated crystal_intelligence for crystal {crystal_id}"
        )
    
    return response


async def update_intelligence_config(
    user_id: str,
    updates: Dict[str, Any]
) -> Dict[str, Any]:
    """
    Update user's intelligence configuration.
    
    Used to track last analysis time, snapshots, and other intelligence state.
    
    Args:
        user_id: User ID
        updates: Fields to update (e.g., {"last_analysis_triggered_at": timestamp})
        
    Returns:
        Formatted API response
    """
    path = "api/intelligence/config/update"
    response = await call_convex_api(
        path,
        method="POST",
        args={
            "userId": user_id,
            "updates": updates
        },
        timeout=10
    )
    
    if response.get("success"):
        logger.debug(
            f"[INTELLIGENCE API] Updated intelligence config for user {user_id}"
        )
    
    return response
