"""
Fingerprint Evolution Signals Convex API - Python wrapper for signal tracking.

Minimal implementation - reuses existing MAB infrastructure.
"""

import logging
from typing import Dict, Any, Optional
from app.convex_toolkit.api.base import call_convex_api
from app.convex_toolkit.convex_response_handler import unwrap_convex_response

logger = logging.getLogger(__name__)


async def initialize_signals(
    fingerprint_id: str,
    project_id: str,
    user_id: str
) -> Dict[str, Any]:
    """
    Initialize signal tracking for a fingerprint.
    
    Args:
        fingerprint_id: Fingerprint ID
        project_id: Project ID
        user_id: User ID
    
    Returns:
        {"success": bool, "data": Any, "message": str}
    """
    raw_response = await call_convex_api(
        path="api/fingerprintSignals/initialize",
        method="POST",
        args={
            "fingerprintId": fingerprint_id,
            "projectId": project_id,
            "userId": user_id
        },
        timeout=10
    )
    
    response = unwrap_convex_response(raw_response, context="initialize_signals")
    
    return {
        "success": response.success,
        "data": response.data,
        "message": response.message or response.error
    }


async def increment_signal(
    project_id: str,
    signal_type: str,
    count: int = 1
) -> Dict[str, Any]:
    """
    Increment signal counter and recompute scores.
    
    Args:
        project_id: Project ID
        signal_type: One of: note_added, note_modified, crystal_added, 
                     shard_added, widget_updated, widget_executed, manual_edit
        count: Number to increment (default: 1)
    
    Returns:
        {"success": bool, "data": Any, "message": str}
    """
    raw_response = await call_convex_api(
        path="api/fingerprintSignals/increment",
        method="POST",
        args={
            "projectId": project_id,
            "signalType": signal_type,
            "count": count
        },
        timeout=10
    )
    
    response = unwrap_convex_response(raw_response, context="increment_signal")
    
    return {
        "success": response.success,
        "data": response.data,
        "message": response.message or response.error
    }


async def reset_signals(fingerprint_id: str) -> Dict[str, Any]:
    """
    Reset signal counters after evolution completes.
    
    Args:
        fingerprint_id: Fingerprint ID
    
    Returns:
        {"success": bool, "data": Any, "message": str}
    """
    raw_response = await call_convex_api(
        path="api/fingerprintSignals/reset",
        method="POST",
        args={"fingerprintId": fingerprint_id},
        timeout=10
    )
    
    response = unwrap_convex_response(raw_response, context="reset_signals")
    
    return {
        "success": response.success,
        "data": response.data,
        "message": response.message or response.error
    }


async def get_signals_by_fingerprint(fingerprint_id: str) -> Optional[Dict[str, Any]]:
    """
    Get signals for a fingerprint.
    
    Args:
        fingerprint_id: Fingerprint ID
    
    Returns:
        Signals document or None if not found
    """
    raw_response = await call_convex_api(
        path="api/fingerprintSignals/getByFingerprint",
        method="POST",
        args={"fingerprintId": fingerprint_id},
        timeout=10
    )
    
    response = unwrap_convex_response(raw_response, context="get_signals_by_fingerprint")
    
    if response.success:
        return response.data
    
    logger.warning(f"Failed to get signals for fingerprint {fingerprint_id}: {response.error or response.message}")
    return None


async def get_signals_by_project(project_id: str) -> Optional[Dict[str, Any]]:
    """
    Get signals for a project.
    
    Args:
        project_id: Project ID
    
    Returns:
        Signals document or None if not found
    """
    raw_response = await call_convex_api(
        path="api/fingerprintSignals/getByProject",
        method="POST",
        args={"projectId": project_id},
        timeout=10
    )
    
    response = unwrap_convex_response(raw_response, context="get_signals_by_project")
    
    if response.success:
        return response.data
    
    return None


async def get_high_signal_fingerprints(
    user_id: str,
    threshold: float = 0.5
) -> list:
    """
    Get all fingerprints with high evolution signals (for MAB processing).
    
    Args:
        user_id: User ID
        threshold: Minimum signal score (0-1)
    
    Returns:
        List of signals documents with high scores
    """
    raw_response = await call_convex_api(
        path="api/fingerprintSignals/getHighSignals",
        method="POST",
        args={
            "userId": user_id,
            "threshold": threshold
        },
        timeout=10
    )
    
    response = unwrap_convex_response(raw_response, context="get_high_signal_fingerprints")
    
    if response.success:
        data = response.data
        if isinstance(data, list):
            return data
        return []
    
    return []


async def get_all_signals_by_user(user_id: str) -> list:
    """
    Get all signals for a user (for monitoring).
    
    Args:
        user_id: User ID
    
    Returns:
        List of signals documents
    """
    raw_response = await call_convex_api(
        path="api/fingerprintSignals/getAllByUser",
        method="POST",
        args={"userId": user_id},
        timeout=10
    )
    
    response = unwrap_convex_response(raw_response, context="get_all_signals_by_user")
    
    if response.success:
        data = response.data
        if isinstance(data, list):
            return data
        return []
    
    return []

