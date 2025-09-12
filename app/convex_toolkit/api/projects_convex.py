"""
Convex API wrapper for project operations.

This module handles all Convex operations for project data,
including creation, retrieval, and updates.
"""

from .base import call_convex_api
from typing import Optional, Dict, Any
import logging

logger = logging.getLogger(__name__)

async def create_project_convex(
    user_id: str,
    name: str,
    description: Optional[str] = None
) -> dict:
    """
    Create a new project in Convex.
    
    Args:
        user_id: The user ID who owns the project
        name: The name of the project
        description: Optional description of the project
        
    Returns:
        dict: API response containing the created project data
    """
    path = "api/projects"
    payload = {
        "userId": user_id,
        "name": name,
        "description": description
    }
    
    logger.info(f"Creating project for user {user_id}")
    return await call_convex_api(path, method="POST", args=payload)

async def get_project_convex(
    project_id: str,
    user_id: Optional[str] = None
) -> dict:
    """
    Get a project by ID from Convex.
    
    Args:
        project_id: The project ID to retrieve
        user_id: Optional user ID for ownership validation
        
    Returns:
        dict: API response containing the project data
    """
    path = f"api/projects/{project_id}"
    params = {}
    if user_id:
        params["userId"] = user_id
    
    logger.info(f"Getting project {project_id}")
    return await call_convex_api(path, method="GET", params=params)

async def get_projects_by_user_convex(
    user_id: str
) -> dict:
    """
    Get all projects for a user from Convex.
    
    Args:
        user_id: The user ID to get projects for
        
    Returns:
        dict: API response containing the projects data
    """
    path = f"api/users/{user_id}/projects"
    
    logger.info(f"Getting projects for user {user_id}")
    return await call_convex_api(path, method="GET")
