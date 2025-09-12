"""
Convex API wrapper for fingerprint operations.

This module handles all Convex operations for project fingerprint data,
including creation, retrieval, and updates.
"""

from .base import call_convex_api
from typing import Optional, Dict, Any
import logging

logger = logging.getLogger(__name__)

async def create_fingerprint_convex(
    project_id: str,
    user_id: str,
    name: str,
    description: Optional[str] = None
) -> dict:
    """
    Create a new fingerprint in Convex.
    
    Args:
        project_id: The project ID to associate with the fingerprint
        user_id: The user ID who owns the fingerprint
        name: The name of the fingerprint
        description: Optional description of the fingerprint
        
    Returns:
        dict: API response containing the created fingerprint data
    """
    path = "api/fingerprints"
    payload = {
        "projectId": project_id,
        "userId": user_id,
        "name": name,
        "description": description,
        "status": "discovering"
    }
    
    logger.info(f"Creating fingerprint for project {project_id}")
    return await call_convex_api(path, method="POST", args=payload)

async def get_fingerprint_convex(fingerprint_id: str, user_id: str) -> Optional[dict]:
    """
    Get fingerprint data from Convex.
    
    Args:
        fingerprint_id: The fingerprint ID to retrieve
        user_id: The user ID for ownership validation
        
    Returns:
        dict: The fingerprint data or None if not found
    """
    path = f"api/fingerprints/{fingerprint_id}"
    payload = {"userId": user_id}
    
    logger.info(f"Retrieving fingerprint {fingerprint_id}")
    response = await call_convex_api(path, method="GET", args=payload)
    
    if response and response.get("success", True):
        return response.get("data")
    return None

async def update_fingerprint_convex(
    fingerprint_id: str,
    user_id: str,
    **field_updates
) -> dict:
    """
    Update fingerprint fields in Convex.
    
    Args:
        fingerprint_id: The fingerprint ID to update
        user_id: The user ID for ownership validation
        **field_updates: Field updates to apply
        
    Returns:
        dict: API response
    """
    path = f"api/fingerprints/{fingerprint_id}"
    payload = {
        "userId": user_id,
        **field_updates
    }
    
    logger.info(f"Updating fingerprint {fingerprint_id} with fields: {list(field_updates.keys())}")
    return await call_convex_api(path, method="PATCH", args=payload)

async def get_project_fingerprint_convex(project_id: str, user_id: str) -> Optional[dict]:
    """
    Get fingerprint for a specific project.
    
    Args:
        project_id: The project ID to get fingerprint for
        user_id: The user ID for ownership validation
        
    Returns:
        dict: The fingerprint data or None if not found
    """
    path = f"api/projects/{project_id}/fingerprint"
    payload = {"userId": user_id}
    
    logger.info(f"Retrieving fingerprint for project {project_id}")
    response = await call_convex_api(path, method="GET", args=payload)
    
    if response and response.get("success", True):
        return response.get("data")
    return None
